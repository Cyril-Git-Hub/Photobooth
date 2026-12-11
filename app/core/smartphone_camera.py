"""HTTP client for the experimental Android CameraX camera source."""
from __future__ import annotations

import urllib.request
import os
import http.client
import logging
import time
import urllib.error
import uuid
import json
import math
import hashlib
import threading
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

log = logging.getLogger(__name__)

MAX_PHOTO_BYTES = 128 * 1024 * 1024
MAX_PREVIEW_FRAME_BYTES = 16 * 1024 * 1024


class SmartphoneProtocolError(RuntimeError):
    """The configured endpoint is reachable but is not a compatible camera."""


class SmartphoneCameraClient:
    def __init__(self, viewer_url: str) -> None:
        value = viewer_url.strip()
        try:
            parts = urlsplit(value)
            valid_address = (bool(parts.hostname) and parts.username is None and parts.password is None
                             and (parts.port is None or 1 <= parts.port <= 65535)
                             and not any(character.isspace() for character in value))
        except ValueError:
            raise ValueError("L'adresse du téléphone ou son port est invalide.") from None
        token = dict(parse_qsl(parts.query)).get("token", "")
        if parts.scheme not in {"http", "https"} or not valid_address or not token:
            raise ValueError("L’URL Android doit être copiée depuis la sonde et contenir son jeton ?token=…")
        self._scheme = parts.scheme
        self._netloc = parts.netloc
        self._token = token
        self._session_id: str | None = None
        self._video_session: str | None = None
        self._supports_photo_sequences: bool | None = None
        self._photo_sequence_sessions: dict[str, str] = {}
        self._photo_receipts: dict[str, tuple[str, str]] = {}
        self._receipt_lock = threading.Lock()

    def _url(self, path: str) -> str:
        return urlunsplit((self._scheme, self._netloc, path, urlencode({"token": self._token}), ""))

    def show_cue(self, cue: str) -> None:
        """Best-effort visual cue; it never controls the camera."""
        if cue not in {"idle", "look", "capture", "processing", *(str(n) for n in range(1, 10))}:
            raise ValueError("Repère visuel invalide")
        url = self._url("/cue") + "&" + urlencode({"value": cue})
        request = urllib.request.Request(url, data=b"", method="POST")
        with urllib.request.urlopen(request, timeout=0.4) as response:
            response.read(16)

    @staticmethod
    def _open_media_response(request, timeout):
        try:
            return urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as exc:
            exc.close()
            if exc.code == 403:
                raise PermissionError("Accès au téléphone refusé. Actualise son URL dans Administration → Caméra.") from None
            if exc.code == 504:
                raise TimeoutError("Le téléphone n'a pas finalisé le média dans le délai prévu.") from None
            if exc.code == 409:
                raise RuntimeError("L'application Android a redémarré pendant la prise. "
                                   "Recommence une nouvelle photo ou vidéo.") from None
            raise RuntimeError(f"La commande caméra a échoué (HTTP {exc.code}). "
                               "Vérifie l'état affiché dans l'application Android.") from None

    @staticmethod
    def _media_length(response) -> int:
        """The Android server declares the exact original file size."""
        try:
            length = int(response.headers.get("Content-Length", ""))
        except (ValueError, TypeError) as exc:
            raise ValueError("Taille du fichier Android absente ou invalide.") from exc
        if length <= 0:
            raise ValueError("Le fichier Android annoncé est vide.")
        return length

    def check_connection(self) -> bool:
        """Check authenticated reachability; readiness only describes the preview."""
        return self.connection_status()["ready"]

    def connection_status(self) -> dict:
        """Read the authenticated status, including optional device observations."""
        return self._read_status()

    def _ensure_session(self) -> str:
        if self._session_id is None:
            self._read_status()
        if self._session_id is None:
            raise RuntimeError("Mets à jour l'application Android : son identifiant de session est indisponible.")
        return self._session_id

    def _read_status(self) -> dict:
        request = urllib.request.Request(self._url("/status"),
                                         headers={"User-Agent": "PhotoboothCamera/0.1"})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                if not response.headers.get("Content-Type", "").lower().startswith("application/json"):
                    raise ValueError("L'adresse ne répond pas comme une caméra Photobooth.")
                payload = response.read(65537)
                if len(payload) > 65536:
                    raise ValueError("Réponse du téléphone trop volumineuse.")
                status = json.loads(payload)
                if not isinstance(status, dict) or type(status.get("ready")) is not bool:
                    raise ValueError("État caméra renvoyé par le téléphone invalide.")
                session = status.get("sessionId")
                if isinstance(session, str) and session and len(session) <= 64:
                    self._session_id = session
                self._supports_photo_sequences = status.get("photoSequenceControl") is True
                return status
        except urllib.error.HTTPError as exc:
            exc.close()
            if exc.code == 403:
                raise ValueError("Jeton refusé. Recopie l'adresse affichée sur le téléphone.") from None
            raise ValueError(f"Le téléphone a renvoyé une erreur HTTP {exc.code}.") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            raise ConnectionError("Téléphone injoignable. Vérifie le Wi-Fi et démarre son aperçu réseau.") from None
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError("Réponse du téléphone illisible.") from None

    def preview_frames(self, is_running) -> Iterator[bytes]:
        request = urllib.request.Request(
            self._url("/preview.mjpg"),
            headers={"User-Agent": "PhotoboothCamera/0.1"},
        )
        # A short read timeout also lets CameraWorker stop promptly when the
        # user leaves the capture screen or changes camera source.
        try:
            response = urllib.request.urlopen(request, timeout=2)
        except urllib.error.HTTPError as exc:
            exc.close()
            if exc.code == 403:
                raise PermissionError("Accès au téléphone refusé. Recopie son URL actuelle "
                                      "dans Administration → Caméra, puis redémarre le photobooth.") from None
            if exc.code in (404, 405):
                raise SmartphoneProtocolError("Aperçu introuvable. Vérifie l'URL et la version de l'application Android.") from None
            raise
        with response:
            session = response.headers.get("X-Camera-Session", "")
            if session and len(session) <= 64:
                self._session_id = session
            content_type = response.headers.get("Content-Type", "")
            boundary_text = content_type.partition("boundary=")[2].strip().strip('"')
            if (not content_type.lower().startswith("multipart/x-mixed-replace")
                    or not boundary_text or len(boundary_text) > 70
                    or "\r" in boundary_text or "\n" in boundary_text):
                raise SmartphoneProtocolError("L'adresse configurée ne fournit pas un aperçu caméra compatible.")
            try:
                boundary = b"--" + boundary_text.encode("ascii")
            except UnicodeEncodeError:
                raise SmartphoneProtocolError("Le séparateur du flux caméra est invalide.") from None
            while is_running():
                line = response.readline()
                if not line:
                    raise ConnectionError("Le flux vidéo du smartphone s’est fermé")
                if line.strip() != boundary:
                    continue
                headers: dict[str, str] = {}
                while True:
                    line = response.readline()
                    if not line or line in (b"\r\n", b"\n"):
                        break
                    name, separator, value = line.decode("ascii", errors="replace").partition(":")
                    if separator:
                        headers[name.strip().lower()] = value.strip()
                length = int(headers.get("content-length", "0"))
                if length <= 0:
                    continue
                if length > MAX_PREVIEW_FRAME_BYTES:
                    raise SmartphoneProtocolError("Image d'aperçu smartphone trop volumineuse.")
                jpeg = response.read(length)
                if len(jpeg) != length:
                    raise ConnectionError("Image MJPEG Android incomplète")
                response.read(2)
                yield jpeg

    def capture_photo(self) -> bytes:
        return self._capture_photo_data(self._ensure_session())

    def capture_sequence_photo(self, sequence_id: str, last: bool = False) -> bytes:
        if len(sequence_id) != 32 or any(c not in "0123456789abcdef" for c in sequence_id):
            raise ValueError("Identifiant de séquence invalide")
        if self._supports_photo_sequences is None:
            self._read_status()
        if not self._supports_photo_sequences:
            return self.capture_photo()  # Older APK: ordinary photos, no locking promise.
        session_id = self._photo_sequence_sessions.setdefault(sequence_id, self._ensure_session())
        while len(self._photo_sequence_sessions) > 32:
            self._photo_sequence_sessions.pop(next(iter(self._photo_sequence_sessions)))
        return self._capture_photo_data(session_id, sequence_id, last)

    def end_photo_sequence(self, sequence_id: str) -> None:
        if len(sequence_id) != 32 or any(c not in "0123456789abcdef" for c in sequence_id):
            raise ValueError("Identifiant de séquence invalide")
        if self._supports_photo_sequences is None:
            self._read_status()
        if not self._supports_photo_sequences:
            return
        session_id = self._photo_sequence_sessions.pop(sequence_id, None) or self._ensure_session()
        request = urllib.request.Request(
            self._url("/photo-sequence/end") + "&" + urlencode({"sequence_id": sequence_id}),
            data=b"", method="POST", headers={"X-Camera-Session": session_id})
        with self._open_media_response(request, timeout=2) as response:
            response.read(64)

    def _capture_photo_data(self, session_id: str, sequence_id: str | None = None, last: bool = False) -> bytes:
        request_id = uuid.uuid4().hex
        for attempt in range(3):
            try:
                if sequence_id is None:
                    return self._capture_photo_once(request_id, session_id)
                return self._capture_photo_once(request_id, session_id, sequence_id, last)
            except urllib.error.HTTPError:
                raise
            except (urllib.error.URLError, ConnectionError, TimeoutError,
                    http.client.IncompleteRead) as exc:
                if attempt == 2:
                    raise
                log.warning("Transfert photo interrompu, nouvelle tentative %d/3 : %s",
                            attempt + 2, exc)
                time.sleep(1 + attempt)
        raise RuntimeError("Transfert photo impossible")

    def _capture_photo_once(self, request_id: str, session_id: str,
                            sequence_id: str | None = None, last: bool = False) -> bytes:
        sequence_query = "&" + urlencode({"sequence_id": sequence_id, "sequence_last": int(last)}) if sequence_id else ""
        request = urllib.request.Request(
            self._url("/capture") + "&request_id=" + request_id + sequence_query,
            data=b"",
            headers={"Content-Type": "application/octet-stream", "User-Agent": "PhotoboothCamera/0.1",
                     "X-Camera-Session": session_id},
            method="POST",
        )
        with self._open_media_response(request, timeout=30) as response:
            content_type = response.headers.get("Content-Type", "")
            if not content_type.lower().startswith("image/jpeg"):
                detail = response.read(1024).decode("utf-8", errors="replace")
                raise RuntimeError(detail or f"Le smartphone a renvoyé {content_type}")
            expected_length = self._media_length(response)
            if expected_length > MAX_PHOTO_BYTES:
                raise ValueError("La photo annoncée par le smartphone est trop volumineuse.")
            jpeg = response.read(expected_length + 1)
            recovery_id = response.headers.get("X-Recovery-Id")
            if len(jpeg) != expected_length:
                raise ConnectionError("Transfert photo interrompu : JPEG incomplet.")
        if not jpeg.startswith(b"\xff\xd8") or not jpeg.endswith(b"\xff\xd9"):
            raise ValueError("Le smartphone n’a pas renvoyé un JPEG complet")
        if self._valid_recovery_id(recovery_id):
            with self._receipt_lock:
                if len(self._photo_receipts) >= 128:
                    self._photo_receipts.pop(next(iter(self._photo_receipts)))
                self._photo_receipts[hashlib.sha256(jpeg).hexdigest()] = (recovery_id, session_id)
        return jpeg

    @staticmethod
    def _valid_recovery_id(value) -> bool:
        return isinstance(value, str) and len(value) == 32 and all(c in "0123456789abcdef" for c in value)

    def _acknowledge_media(self, media_id: str, session_id: str) -> bool:
        request = urllib.request.Request(self._url("/recovery/ack") + "&" + urlencode({"id": media_id}),
                                         data=b"", method="POST", headers={"X-Camera-Session": session_id})
        try:
            with self._open_media_response(request, timeout=5) as response:
                result = json.loads(response.read(1024))
                return isinstance(result, dict) and result.get("received") is True
        except Exception:
            # A missing receipt leaves a recoverable duplicate, never invalidates a local save.
            log.warning("Réception du média non confirmée au téléphone ; copie de secours conservée.")
            return False

    def acknowledge_photos(self, originals: list[bytes]) -> None:
        """Called only after storage.save_original_jpegs succeeds, outside the UI thread."""
        for jpeg in originals:
            digest = hashlib.sha256(jpeg).hexdigest()
            with self._receipt_lock:
                receipt = self._photo_receipts.get(digest)
            if receipt and self._acknowledge_media(*receipt):
                with self._receipt_lock:
                    self._photo_receipts.pop(digest, None)

    def recovery_media(self) -> list[dict]:
        status = self.connection_status()
        if status.get("recoverySupported") is not True:
            raise RuntimeError("Installe la nouvelle application Android pour récupérer les médias en attente.")
        session_id = self._ensure_session()
        request = urllib.request.Request(self._url("/recovery"), headers={"X-Camera-Session": session_id})
        with self._open_media_response(request, timeout=10) as response:
            if not response.headers.get("Content-Type", "").lower().startswith("application/json"):
                raise ValueError("Liste de récupération invalide.")
            payload = response.read(65537)
        data = json.loads(payload) if len(payload) <= 65536 else None
        if not isinstance(data, dict) or not isinstance(data.get("items"), list) or len(data["items"]) > 128:
            raise ValueError("Liste de récupération invalide.")
        ids = set()
        for item in data["items"]:
            if (not isinstance(item, dict) or not self._valid_recovery_id(item.get("id"))
                    or item["id"] in ids or item.get("kind") not in ("photo", "video")
                    or type(item.get("bytes")) is not int or not 0 < item["bytes"] <= 2 * 1024**3
                    or type(item.get("createdAt")) is not int or not 0 <= item["createdAt"] <= 32503680000000):
                raise ValueError("Média de récupération invalide.")
            ids.add(item["id"])
        return data["items"]

    def recover_media(self, item: dict, directory: Path) -> tuple[Path, bool]:
        """Download an original, publish without overwriting, then confirm durable receipt."""
        media_id = item["id"]
        if not self._valid_recovery_id(media_id) or item["kind"] not in ("photo", "video"):
            raise ValueError("Média de récupération invalide.")
        session_id = self._ensure_session()
        extension = ".jpg" if item["kind"] == "photo" else ".mp4"
        directory.mkdir(parents=True, exist_ok=True)
        destination = directory / (media_id + extension)
        temporary = directory / (media_id + "." + uuid.uuid4().hex + ".tmp")
        request = urllib.request.Request(self._url("/recovery/file") + "&" + urlencode({"id": media_id}),
                                         headers={"X-Camera-Session": session_id})
        try:
            with self._open_media_response(request, timeout=50) as response:
                kind = "image/jpeg" if extension == ".jpg" else "video/mp4"
                length = self._media_length(response)
                if (not response.headers.get("Content-Type", "").lower().startswith(kind)
                        or length != item["bytes"] or length > 2 * 1024**3):
                    raise ValueError("Le fichier ne correspond pas au média annoncé.")
                with temporary.open("xb") as output:
                    remaining = length
                    while remaining:
                        chunk = response.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise ConnectionError("Récupération interrompue ; l'original reste sur le téléphone.")
                        output.write(chunk)
                        remaining -= len(chunk)
                    output.flush()
                    os.fsync(output.fileno())
            with temporary.open("rb") as source:
                first = source.read(12)
                source.seek(-2, os.SEEK_END)
                last = source.read(2)
            if ((extension == ".jpg" and (not first.startswith(b"\xff\xd8") or last != b"\xff\xd9"))
                    or (extension == ".mp4" and (len(first) < 12 or first[4:8] != b"ftyp"))):
                raise ValueError("Original reçu incomplet ou invalide.")
            try:
                os.link(temporary, destination)  # Atomic, fails if the destination already exists.
            except FileExistsError:
                with destination.open("rb") as existing, temporary.open("rb") as incoming:
                    if hashlib.file_digest(existing, "sha256").digest() != hashlib.file_digest(incoming, "sha256").digest():
                        raise ValueError("Un fichier différent existe déjà sur le PC ; aucun remplacement effectué.") from None
            return destination, self._acknowledge_media(media_id, session_id)
        finally:
            temporary.unlink(missing_ok=True)

    def start_video(self, orientation: str | None = None) -> None:
        if orientation is not None:
            if orientation not in ("portrait", "landscape"):
                raise ValueError("Format vidéo inconnu.")
            status = self.connection_status()
            orientations = status.get("videoOrientations")
            if not isinstance(orientations, list) or orientation not in orientations:
                raise RuntimeError("Mets à jour l'application Android pour choisir le format vidéo.")
        session_id = self._ensure_session()
        url = self._url("/video/start")
        if orientation is not None:
            url += "&" + urlencode({"orientation": orientation})
        request = urllib.request.Request(
            url, data=b"", method="POST",
            headers={"User-Agent": "PhotoboothCamera/0.1", "X-Camera-Session": session_id},
        )
        with self._open_media_response(request, timeout=40) as response:
            content_type = response.headers.get("Content-Type", "")
            if not content_type.lower().startswith("application/json"):
                detail = response.read(1024).decode("utf-8", errors="replace")
                raise RuntimeError(detail or f"Démarrage vidéo Android inattendu : {content_type}")
            payload = response.read(65537)
            try:
                status = json.loads(payload) if len(payload) <= 65536 else None
            except (ValueError, UnicodeDecodeError):
                status = None
            if not isinstance(status, dict) or status.get("recording") is not True:
                raise RuntimeError("Le téléphone n'a pas confirmé le démarrage de l'enregistrement.")
            self._video_session = session_id

    def camera_settings(self, setting: str | None = None, value=None) -> dict:
        """Read capabilities or apply one setting, without automatic replay."""
        session_id = self._ensure_session()
        path = "/camera/focus" if setting == "focus" else "/camera/settings"
        url = self._url(path)
        if setting not in (None, "zoom", "exposure", "focus", "profile"):
            raise ValueError("Réglage caméra inconnu.")
        if setting == "zoom" and (not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0):
            raise ValueError("Zoom invalide.")
        if setting == "exposure" and type(value) is not int:
            raise ValueError("Indice d'exposition invalide.")
        if setting in ("zoom", "exposure"):
            url += "&" + urlencode({"setting": setting, "value": value})
        if setting == "profile":
            from .routine_profiles import validate_camera
            url += "&" + urlencode({"setting": setting, "value": json.dumps(validate_camera(value), separators=(",", ":"))})
        request = urllib.request.Request(url, data=b"" if setting else None,
                                         method="POST" if setting else "GET",
                                         headers={"X-Camera-Session": session_id,
                                                  "User-Agent": "PhotoboothCamera/0.1"})
        with self._open_media_response(request, timeout=15) as response:
            if not response.headers.get("Content-Type", "").lower().startswith("application/json"):
                raise RuntimeError("Mets à jour l'application Android pour utiliser les réglages caméra.")
            payload = response.read(65537)
        try:
            settings = json.loads(payload) if len(payload) <= 65536 else None
        except (ValueError, UnicodeDecodeError):
            settings = None
        numeric = ("zoomMin", "zoomMax", "zoom", "exposureMin", "exposureMax", "exposure", "exposureStep")
        if (not isinstance(settings, dict)
                or any(type(settings.get(key)) not in (int, float) or not math.isfinite(settings[key]) for key in numeric)
                or any(type(settings.get(key)) is not bool for key in ("exposureSupported", "focusSupported"))
                or not 0 < settings["zoomMin"] <= settings["zoom"] <= settings["zoomMax"]
                or not settings["exposureMin"] <= settings["exposure"] <= settings["exposureMax"]
                or settings["exposureMax"] - settings["exposureMin"] > 512
                or settings["exposureStep"] < 0
                or any(type(settings[key]) is not int for key in ("exposureMin", "exposureMax", "exposure"))):
            raise RuntimeError("Les réglages renvoyés par le téléphone sont invalides.")
        if setting == "profile":
            result = settings.get("profileResult")
            if (not isinstance(result, dict) or set(result) != {"applied", "notices"}
                    or not isinstance(result["applied"], list) or not isinstance(result["notices"], list)
                    or any(key not in {"zoom", "exposure", "antiBanding", "flash", "sequenceConsistency"}
                           for key in result["applied"])
                    or any(not isinstance(message, str) for message in result["notices"])):
                raise RuntimeError("Le téléphone n'a pas confirmé le bilan du rappel caméra. Relis ses réglages avant de réessayer.")
        return settings

    def stop_video(self, destination: Path) -> Path:
        """Retry delivery of the same finalized Android recording after network errors."""
        session_id = self._video_session or self._ensure_session()
        for attempt in range(3):
            try:
                return self._stop_video_once(destination, session_id)
            except urllib.error.HTTPError:
                # Camera/permission/session errors require intervention, not replay.
                raise
            except (urllib.error.URLError, ConnectionError, TimeoutError,
                    http.client.IncompleteRead) as exc:
                if attempt == 2:
                    raise
                log.warning("Transfert vidéo interrompu, nouvelle tentative %d/3 : %s",
                            attempt + 2, exc)
                time.sleep(1 + attempt)
        raise RuntimeError("Transfert vidéo impossible")

    def _stop_video_once(self, destination: Path, session_id: str) -> Path:
        """Arrête l'enregistrement Android et transfère le MP4 vers un fichier temporaire local."""
        request = urllib.request.Request(
            self._url("/video/stop"), data=b"", method="POST",
            headers={"User-Agent": "PhotoboothCamera/0.1", "X-Camera-Session": session_id},
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        try:
            with self._open_media_response(request, timeout=50) as response:
                content_type = response.headers.get("Content-Type", "")
                if not content_type.lower().startswith("video/mp4"):
                    detail = response.read(1024).decode("utf-8", errors="replace")
                    raise RuntimeError(detail or f"Vidéo Android inattendue : {content_type}")
                expected_length = self._media_length(response)
                recovery_id = response.headers.get("X-Recovery-Id")
                received_length = 0
                with temporary.open("wb") as output:
                    first = response.read(min(12, expected_length))
                    output.write(first)
                    received_length += len(first)
                    while received_length < expected_length:
                        chunk = response.read(min(1024 * 1024, expected_length - received_length))
                        if not chunk:
                            break
                        output.write(chunk)
                        received_length += len(chunk)
                    if received_length != expected_length:
                        raise ConnectionError("Transfert vidéo interrompu : MP4 incomplet.")
                    output.flush()
                    os.fsync(output.fileno())
            if len(first) < 12 or first[4:8] != b"ftyp" or temporary.stat().st_size < 1024:
                raise ValueError("Le MP4 reçu du smartphone est incomplet ou invalide")
            os.replace(temporary, destination)
            if self._valid_recovery_id(recovery_id):
                self._acknowledge_media(recovery_id, session_id)
            return destination
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
