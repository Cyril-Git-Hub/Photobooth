"""Enregistrement vidéo avec son, limité dans le temps et rangé par événement."""
from __future__ import annotations

import logging
import hashlib
import json
import shutil
import sqlite3
import threading
import time
import uuid
from datetime import datetime
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np
from PyQt6.QtCore import QThread, pyqtSignal

from ..config import Config

log = logging.getLogger(__name__)

MAX_DURATION_SECONDS = 15
MIN_FREE_SPACE_BYTES = 200 * 1024 * 1024
VIDEO_FPS = 20
VIDEO_FALLBACK_BITRATE = 16_000_000
AUDIO_RATE = 48_000
AUDIO_CHANNELS = 1


def video_crop_rect(width: int, height: int, orientation: str) -> tuple[int, int, int, int]:
    """Centered 9:16 or 16:9 crop, with even dimensions for video encoding."""
    if orientation not in ("portrait", "landscape") or width < 2 or height < 2:
        raise ValueError("Format ou dimensions vidéo invalides.")
    ratio = 9 / 16 if orientation == "portrait" else 16 / 9
    crop_width, crop_height = width, height
    if width / height > ratio:
        crop_width = min(width, int(height * ratio))
    else:
        crop_height = min(height, int(width / ratio))
    crop_width -= crop_width % 2
    crop_height -= crop_height % 2
    if crop_width < 2 or crop_height < 2:
        raise ValueError("Image trop petite pour le format vidéo.")
    return (width - crop_width) // 2, (height - crop_height) // 2, crop_width, crop_height


def event_folder(config: Config, event_id: str) -> Path:
    """Dossier daté par événement, avec migration transparente de l'ancien dossier UUID."""
    if not event_id or any(char not in "0123456789abcdef" for char in event_id.casefold()):
        raise ValueError("Identifiant d’événement invalide")
    root = config.base_dir / "livre-or"
    legacy = root / event_id
    database = config.dossier_donnees / "soirees.sqlite3"
    try:
        if not database.is_file():
            return legacy
        with sqlite3.connect(str(database), timeout=3) as connection:
            row = connection.execute("SELECT started_at FROM events WHERE id = ?", (event_id,)).fetchone()
        if row is None:
            return legacy
        started = datetime.fromtimestamp(float(row[0]))
    except (OSError, sqlite3.Error, TypeError, ValueError):
        log.exception("Impossible de déterminer la date de l’événement %s", event_id)
        return legacy

    folder = root / f"soiree_{started:%Y-%m-%d}_{event_id[:8]}"
    if legacy.is_dir() and not folder.exists():
        try:
            legacy.rename(folder)
            log.info("Dossier vidéo d’événement renommé : %s -> %s", legacy.name, folder.name)
        except OSError:
            log.exception("Migration du dossier vidéo d’événement impossible : %s", legacy)
            return legacy
    return folder


def list_recordings(config: Config, event_id: str) -> list[Path]:
    folder = event_folder(config, event_id)
    if not folder.is_dir():
        return []
    return sorted(folder.glob("*.mp4"), key=lambda path: path.stat().st_mtime)


def guest_key(name: str) -> str:
    """Stable, non-reversible identifier for a guest's guestbook recording."""
    normalized = " ".join(name.casefold().split()) or "invite-anonyme"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def recording_for_guest(config: Config, event_id: str, name: str) -> Path | None:
    key = guest_key(name)
    # En cas d'échec de suppression de l'ancienne vidéo, la dernière validation
    # reste celle qui est proposée à l'invité.
    for video in reversed(list_recordings(config, event_id)):
        try:
            data = json.loads(video.with_suffix(".json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("guest_key") == key:
            return video
    return None


def save_recording_owner(video: Path, name: str) -> None:
    sidecar = video.with_suffix(".json")
    temporary = sidecar.with_suffix(".json.tmp")
    try:
        temporary.write_text(json.dumps({"guest_key": guest_key(name)}, ensure_ascii=False), encoding="utf-8")
        temporary.replace(sidecar)
    finally:
        temporary.unlink(missing_ok=True)


def commit_recording(pending: Path, destination: Path, name: str) -> None:
    """Publie une vidéo validée en préservant la prise si l'écriture échoue."""
    sidecar = destination.with_suffix(".json")
    if destination.exists() or sidecar.exists():
        raise FileExistsError("Le nom de la vidéo est déjà utilisé.")
    save_recording_owner(destination, name)
    try:
        pending.replace(destination)
    except OSError:
        sidecar.unlink(missing_ok=True)
        raise


def delete_recording(video: Path) -> None:
    video.unlink(missing_ok=True)
    video.with_suffix(".json").unlink(missing_ok=True)


def delete_recordings(config: Config, event_id: str) -> int:
    """Supprime les vidéos et fichiers temporaires appartenant à l’événement choisi."""
    folder = event_folder(config, event_id)
    if not folder.is_dir():
        return 0
    removed = 0
    for path in folder.iterdir():
        if path.is_file() and path.suffix.casefold() in {".mp4", ".avi", ".wav", ".tmp", ".json"}:
            path.unlink()
            removed += 1
    pending = folder / "_en_attente"
    if pending.is_dir():
        for path in pending.iterdir():
            if path.is_file():
                path.unlink()
                removed += 1
        try:
            pending.rmdir()
        except OSError:
            pass
    try:
        folder.rmdir()
    except OSError:
        pass
    return removed


class VideoGuestbookRecorder(QThread):
    """Écrit des images issues de la caméra partagée et un micro, puis les réunit en MP4."""

    remaining = pyqtSignal(int)
    completed = pyqtSignal(str)
    cancelled = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, frame_source, destination: Path, parent=None) -> None:
        super().__init__(parent)
        self._frame_source = frame_source
        self._destination = destination
        self._stop_requested = threading.Event()
        self._cancel_requested = threading.Event()

    def stop_recording(self) -> None:
        self._stop_requested.set()

    def cancel_recording(self) -> None:
        self._cancel_requested.set()
        self._stop_requested.set()

    def run(self) -> None:
        try:
            import sounddevice as sd
        except Exception as exc:
            self.failed.emit(self._friendly_error(exc))
            return

        folder = self._destination.parent
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(folder).free < MIN_FREE_SPACE_BYTES:
                self.failed.emit("Espace disque insuffisant pour enregistrer le message vidéo.")
                return
        except OSError as exc:
            log.exception("Accès au stockage du livre d'or impossible")
            self.failed.emit(f"Impossible d'accéder au dossier du livre d'or : {exc}")
            return

        token = uuid.uuid4().hex
        raw_video = folder / f".{token}.avi"
        audio_chunks: list[np.ndarray] = []
        audio_lock = threading.Lock()
        writer = None
        stream = None
        frame_count = 0
        started = time.monotonic()
        last_remaining = None

        def on_audio(indata, _frames, _time_info, status) -> None:
            if status:
                log.warning("État du microphone pendant l'enregistrement : %s", status)
            with audio_lock:
                audio_chunks.append(indata.copy())

        try:
            stream = sd.InputStream(samplerate=AUDIO_RATE, channels=AUDIO_CHANNELS,
                                    dtype="int16", callback=on_audio)
            stream.start()
            started = time.monotonic()
            next_frame = started
            deadline = started + MAX_DURATION_SECONDS
            while not self._stop_requested.is_set() and time.monotonic() < deadline:
                frame = self._frame_source()
                if frame is not None:
                    if writer is None:
                        height, width = frame.shape[:2]
                        writer = cv2.VideoWriter(
                            str(raw_video), cv2.VideoWriter_fourcc(*"MJPG"), VIDEO_FPS, (width, height))
                        if not writer.isOpened():
                            raise RuntimeError("Impossible d'initialiser l'enregistrement vidéo.")
                    writer.write(frame)
                    frame_count += 1
                remaining = max(0, int(deadline - time.monotonic() + 0.999))
                if remaining != last_remaining:
                    self.remaining.emit(remaining)
                    last_remaining = remaining
                next_frame += 1 / VIDEO_FPS
                self._stop_requested.wait(max(0.0, next_frame - time.monotonic()))
            if not self._cancel_requested.is_set() and (writer is None or frame_count == 0):
                raise RuntimeError("La caméra n'a pas fourni assez d'images pour enregistrer la vidéo.")
        except Exception as exc:
            log.exception("Enregistrement du livre d'or vidéo impossible")
            try:
                raw_video.unlink(missing_ok=True)
            except OSError:
                log.warning("Fichier vidéo temporaire à nettoyer plus tard : %s", raw_video)
            self.failed.emit(self._friendly_error(exc))
            return
        finally:
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    log.exception("Arrêt du microphone impossible")
            if writer is not None:
                writer.release()

        if self._cancel_requested.is_set():
            raw_video.unlink(missing_ok=True)
            self._destination.unlink(missing_ok=True)
            self.cancelled.emit()
            return

        try:
            with audio_lock:
                samples = np.concatenate(audio_chunks, axis=0) if audio_chunks else np.empty((0, 1), dtype=np.int16)
            # Un arrêt manuel rapide doit quand même produire une vidéo valide ; on complète
            # l'audio avec du silence si l'échantillon est trop court pour l'encodeur AAC.
            minimum_samples = AUDIO_RATE // 2
            if len(samples) < minimum_samples:
                samples = np.pad(samples, ((0, minimum_samples - len(samples)), (0, 0)))
            self._mux_mp4(raw_video, samples)
            raw_video.unlink(missing_ok=True)
            self.completed.emit(str(self._destination))
        except Exception as exc:
            log.exception("Finalisation du livre d'or vidéo impossible")
            self._destination.unlink(missing_ok=True)
            raw_video.unlink(missing_ok=True)
            self.failed.emit(self._friendly_error(exc))

    def _mux_mp4(self, raw_video: Path, samples: np.ndarray) -> None:
        import av

        with av.open(str(raw_video), "r") as source, av.open(str(self._destination), "w") as output:
            source_video = source.streams.video[0]
            try:
                av.codec.Codec("libx264", "w")
                codec_name = "libx264"
            except Exception:
                codec_name = "mpeg4"
            video_stream = output.add_stream(codec_name, rate=VIDEO_FPS)
            video_stream.width = source_video.width
            video_stream.height = source_video.height
            video_stream.pix_fmt = "yuv420p"
            if codec_name == "libx264":
                video_stream.options = {"preset": "ultrafast", "crf": "18"}
                log.info("Finalisation du livre d'or : %dx%d en H.264 ultrafast, qualité CRF 18",
                         video_stream.width, video_stream.height)
            else:
                video_stream.codec_context.bit_rate = VIDEO_FALLBACK_BITRATE
                video_stream.codec_context.max_bit_rate = VIDEO_FALLBACK_BITRATE
                log.info("Finalisation du livre d'or : %dx%d en MPEG-4 à %d kbit/s (H.264 indisponible)",
                         video_stream.width, video_stream.height, VIDEO_FALLBACK_BITRATE // 1000)
            audio_stream = output.add_stream("aac", rate=AUDIO_RATE)
            audio_stream.layout = "mono"
            for index, frame in enumerate(source.decode(video=0)):
                frame = frame.reformat(width=video_stream.width, height=video_stream.height, format="yuv420p")
                frame.pts = index
                frame.time_base = Fraction(1, VIDEO_FPS)
                for packet in video_stream.encode(frame):
                    output.mux(packet)
            for packet in video_stream.encode(None):
                output.mux(packet)

            sample_offset = 0
            for offset in range(0, len(samples), 1024):
                chunk = samples[offset:offset + 1024, 0]
                if len(chunk) < 1024:
                    chunk = np.pad(chunk, (0, 1024 - len(chunk)))
                audio_frame = av.AudioFrame.from_ndarray(chunk.reshape(1, -1), format="s16", layout="mono")
                audio_frame.sample_rate = AUDIO_RATE
                audio_frame.pts = sample_offset
                audio_frame.time_base = Fraction(1, AUDIO_RATE)
                sample_offset += min(1024, len(samples) - offset)
                for packet in audio_stream.encode(audio_frame):
                    output.mux(packet)
            for packet in audio_stream.encode(None):
                output.mux(packet)

    @staticmethod
    def _friendly_error(exc: Exception) -> str:
        if isinstance(exc, (OSError, RuntimeError)):
            return str(exc)
        return "Microphone indisponible ou format vidéo incompatible. Vérifie les périphériques et réessaie."
