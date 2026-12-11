"""Capture webcam dans un thread séparé : l'écran tactile ne se fige jamais.

- Le thread lit la caméra en continu et garde la dernière image pleine résolution
  (`grab_frame()`), utilisée pour la photo finale.
- Pour l'écran, il émet une version réduite (`preview_ready`), au plus une à la fois :
  tant que l'interface n'a pas fini de traiter la précédente (`preview_consumed()`),
  les suivantes sont ignorées, ce qui évite d'accumuler du retard.
"""
from __future__ import annotations

import logging
import threading
import time

import cv2
import numpy as np
from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QImage

from ..config import Config
from . import webcam
from .qt_image import bgr_to_qimage
from .smartphone_camera import SmartphoneCameraClient, SmartphoneProtocolError

log = logging.getLogger(__name__)

MAX_MISSED_READS = 30  # ~1 seconde sans image : on considère la caméra perdue

MSG_NOT_FOUND = ("Caméra introuvable.\nVérifie qu'elle est branchée, qu'aucun autre logiciel "
                 "ne l'utilise (Teams, Zoom…) et que l'accès à la caméra est autorisé "
                 "dans les paramètres de confidentialité de Windows.")
MSG_LOST = "La caméra ne répond plus.\nVérifie le branchement."
MSG_ERROR = "Erreur inattendue avec la caméra."


class CameraWorker(QThread):
    preview_ready = pyqtSignal(QImage)
    failed = pyqtSignal(str)
    recovered = pyqtSignal()
    photo_captured = pyqtSignal(str, object, object)
    photo_failed = pyqtSignal(str, str)
    video_started = pyqtSignal()
    video_finished = pyqtSignal(str)
    video_failed = pyqtSignal(str)
    settings_ready = pyqtSignal(str, object)
    settings_failed = pyqtSignal(str, str)

    def __init__(self, config: Config, parent=None) -> None:
        super().__init__(parent)
        self._config = config
        # Camera selection is applied at application launch. Other settings can
        # reload the shared Config object while a camera session is active.
        self._camera_source = config.camera_source
        self._smartphone_url = config.smartphone_preview_url
        self._lock = threading.Lock()
        self._latest: np.ndarray | None = None
        self._running = False
        self._preview_enabled = threading.Event()
        self._preview_pending = threading.Event()
        self._preview_processor = None        # fonction image BGR -> image BGR (incrustation du décor)
        self._processor_failed = False
        self._photo_lock = threading.Lock()
        self._photo_pending = None
        self._photo_current = None
        self._photo_worker_running = False
        self._photo_sequences = {}
        self._zoom_queue_lock = threading.Lock()
        self._zoom_pending = None
        self._zoom_worker_running = False
        self._cue_lock = threading.Lock()
        self._cue_pending = None
        self._cue_worker_running = False
        self._smartphone_client: SmartphoneCameraClient | None = None

    @property
    def source(self) -> str:
        return self._camera_source

    @property
    def uses_smartphone(self) -> bool:
        return self._camera_source == "smartphone"

    def request_native_photo(self, request_id: str) -> None:
        """Demande un JPEG natif au téléphone sans bloquer le fil de l’interface."""
        if not self.uses_smartphone:
            return
        with self._photo_lock:
            if self._photo_pending != request_id:
                self._photo_sequences.pop(self._photo_pending, None)
            self._photo_current = request_id
            self._photo_pending = request_id
            if self._photo_worker_running:
                return
            self._photo_worker_running = True
        threading.Thread(target=self._capture_native_photos, name="smartphone-photo-capture", daemon=True).start()

    def cancel_native_photo(self, request_id: str) -> None:
        """Discard an abandoned result and prevent an abandoned queued request."""
        with self._photo_lock:
            if self._photo_current == request_id:
                self._photo_current = None
            if self._photo_pending == request_id:
                self._photo_pending = None
            self._photo_sequences.pop(request_id, None)

    def request_sequence_photo(self, request_id: str, sequence_id: str, last: bool) -> None:
        if not self.uses_smartphone:
            return
        with self._photo_lock:
            self._photo_sequences[request_id] = (sequence_id, last)
        self.request_native_photo(request_id)

    def end_native_photo_sequence(self, sequence_id: str) -> None:
        if not self.uses_smartphone:
            return
        client = self._smartphone_client
        def release():
            try:
                (client or SmartphoneCameraClient(self._smartphone_url)).end_photo_sequence(sequence_id)
            except Exception:
                log.debug("Libération de séquence non confirmée ; expiration Android conservée", exc_info=True)
        threading.Thread(target=release, name="smartphone-sequence-release", daemon=True).start()

    def _capture_native_photos(self) -> None:
        while True:
            with self._photo_lock:
                request_id = self._photo_pending
                self._photo_pending = None
                sequence = self._photo_sequences.pop(request_id, None)
                if request_id is None:
                    self._photo_worker_running = False
                    return
            try:
                client = self._smartphone_client or SmartphoneCameraClient(
                    self._smartphone_url)
                self._smartphone_client = client
                jpeg = client.capture_sequence_photo(*sequence) if sequence else client.capture_photo()
                frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
                if frame is None:
                    raise ValueError("Le JPEG reçu du smartphone est illisible.")
                with self._photo_lock:
                    current = self._photo_current == request_id
                if current:
                    self.photo_captured.emit(request_id, frame, jpeg)
            except Exception as exc:
                log.exception("Capture native du smartphone impossible")
                with self._photo_lock:
                    current = self._photo_current == request_id
                if current:
                    self.photo_failed.emit(request_id, str(exc))

    def acknowledge_native_photos(self, originals: list[bytes]) -> None:
        client = self._smartphone_client
        if not client or not originals:
            return
        threading.Thread(target=client.acknowledge_photos, args=(list(originals),),
                         name="smartphone-photo-receipts", daemon=True).start()

    def show_phone_cue(self, cue: str) -> None:
        """Send the newest visual cue without delaying capture or queuing old cues."""
        if not self.uses_smartphone:
            return
        with self._cue_lock:
            self._cue_pending = (cue, time.monotonic())
            if self._cue_worker_running:
                return
            self._cue_worker_running = True
        threading.Thread(target=self._send_phone_cues, name="smartphone-cues", daemon=True).start()

    def _send_phone_cues(self) -> None:
        while True:
            with self._cue_lock:
                pending = self._cue_pending
                self._cue_pending = None
                if pending is None:
                    self._cue_worker_running = False
                    return
            cue, created = pending
            if time.monotonic() - created > 0.6:
                continue
            try:
                SmartphoneCameraClient(self._smartphone_url).show_cue(cue)
            except Exception:
                log.debug("Repère visuel Android indisponible", exc_info=True)

    def request_zoom(self, request_id: str, zoom: float | None = None) -> None:
        """Read or change native zoom without blocking the touchscreen."""
        # A late command from the previous screen must finish before the next
        # screen reads/reset its zoom. Keep at most one waiting request, not one
        # network thread for every quick leave/re-enter cycle.
        with self._zoom_queue_lock:
            self._zoom_pending = (request_id, zoom)
            if self._zoom_worker_running:
                return
            self._zoom_worker_running = True
        threading.Thread(target=self._run_zoom_requests, name="smartphone-live-zoom", daemon=True).start()

    def _run_zoom_requests(self) -> None:
        while True:
            with self._zoom_queue_lock:
                pending = self._zoom_pending
                self._zoom_pending = None
                if pending is None:
                    self._zoom_worker_running = False
                    return
            request_id, zoom = pending
            try:
                if not self.uses_smartphone:
                    raise ValueError("Le zoom distant nécessite une caméra smartphone.")
                client = SmartphoneCameraClient(self._smartphone_url)
                settings = client.camera_settings("zoom", zoom) if zoom is not None else client.camera_settings()
                self.settings_ready.emit(request_id, settings)
            except Exception as exc:
                log.warning("Réglage du zoom smartphone impossible : %s", exc)
                self.settings_failed.emit(request_id, str(exc))

    def request_native_video_start(self, orientation: str = "portrait") -> None:
        def start() -> None:
            try:
                client = self._smartphone_client or SmartphoneCameraClient(
                    self._smartphone_url)
                self._smartphone_client = client
                client.start_video(orientation)
                self.video_started.emit()
            except Exception as exc:
                log.exception("Démarrage vidéo natif du smartphone impossible")
                self.video_failed.emit(str(exc))

        threading.Thread(target=start, name="smartphone-video-start", daemon=True).start()

    def request_native_video_stop(self, destination) -> None:
        def stop() -> None:
            try:
                client = self._smartphone_client or SmartphoneCameraClient(
                    self._smartphone_url)
                self._smartphone_client = client
                path = client.stop_video(destination)
                self.video_finished.emit(str(path))
            except Exception as exc:
                log.exception("Arrêt/transfert vidéo natif du smartphone impossible")
                self.video_failed.emit(str(exc))

        threading.Thread(target=stop, name="smartphone-video-stop", daemon=True).start()

    # ---------- appelé depuis l'interface ----------

    def set_preview_processor(self, processor) -> None:
        """Traitement appliqué à chaque image d'aperçu, dans le thread caméra (None = aperçu brut)."""
        self._processor_failed = False
        self._preview_processor = processor

    def start_camera(self) -> None:
        """Démarre la capture (sans effet si elle tourne déjà)."""
        if self.isRunning():
            if self._running:
                return
            if not self.wait(2000):
                log.warning("Redémarrage caméra différé : le thread précédent se termine")
                return
        with self._lock:
            self._latest = None
        self._preview_pending.clear()
        self._running = True
        self.start()

    def stop_camera(self) -> None:
        self._running = False
        if self.isRunning() and not self.wait(3000):
            log.warning("Le thread caméra ne s'est pas arrêté dans les temps")

    def is_active(self) -> bool:
        return self._running and self.isRunning()

    def has_frame(self) -> bool:
        with self._lock:
            return self._latest is not None

    def grab_frame(self) -> np.ndarray | None:
        """Copie de la dernière image pleine résolution (BGR), ou None si aucune."""
        with self._lock:
            return None if self._latest is None else self._latest.copy()

    def set_preview_enabled(self, enabled: bool) -> None:
        if enabled:
            self._preview_pending.clear()
            self._preview_enabled.set()
        else:
            self._preview_enabled.clear()

    def preview_consumed(self) -> None:
        """À appeler quand l'interface a fini d'afficher la dernière image d'aperçu."""
        self._preview_pending.clear()

    # ---------- thread ----------

    def run(self) -> None:
        if self.uses_smartphone:
            self._run_smartphone()
            return
        cap = None
        try:
            cap = webcam.open_capture(self._config.camera_index,
                                      self._config.resolution_largeur,
                                      self._config.resolution_hauteur)
            if cap is None:
                log.error("Aucune caméra utilisable (index %d)", self._config.camera_index)
                self._running = False
                self.failed.emit(MSG_NOT_FOUND)
                return

            missed = 0
            while self._running:
                ok, frame = cap.read()
                if not ok:
                    missed += 1
                    if missed >= MAX_MISSED_READS:
                        log.error("Caméra perdue (plus d'image)")
                        self._running = False
                        self.failed.emit(MSG_LOST)
                        return
                    self.msleep(30)
                    continue
                missed = 0
                with self._lock:
                    self._latest = frame
                if self._preview_enabled.is_set() and not self._preview_pending.is_set():
                    self._preview_pending.set()
                    self.preview_ready.emit(self._make_preview(frame))
        except Exception:
            log.exception("Erreur dans le thread caméra")
            self._running = False
            self.failed.emit(MSG_ERROR)
        finally:
            if cap is not None:
                cap.release()
            with self._lock:
                self._latest = None
            log.info("Caméra arrêtée")

    def _run_smartphone(self) -> None:
        missed_connections = 0
        failure_reported = False
        reconnect_delay_ms = 500
        preview_changed = threading.Event()
        preview_stopping = threading.Event()

        def render_latest_preview() -> None:
            while not preview_stopping.is_set():
                preview_changed.wait(0.2)
                preview_changed.clear()
                if preview_stopping.is_set():
                    break
                if not self._preview_enabled.is_set() or self._preview_pending.is_set():
                    continue
                with self._lock:
                    frame = self._latest
                if frame is not None:
                    self._preview_pending.set()
                    try:
                        image = self._make_preview(frame)
                        if self._preview_enabled.is_set() and not preview_stopping.is_set():
                            self.preview_ready.emit(image)
                        else:
                            self._preview_pending.clear()
                    except Exception:
                        self._preview_pending.clear()
                        log.exception("Traitement de l'aperçu smartphone impossible")

        preview_thread = threading.Thread(target=render_latest_preview, name="smartphone-preview-render", daemon=True)
        preview_thread.start()
        try:
            self._smartphone_client = SmartphoneCameraClient(self._smartphone_url)
            while self._running:
                try:
                    received_frame = False
                    for jpeg in self._smartphone_client.preview_frames(lambda: self._running):
                        frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
                        if frame is None:
                            log.warning("Image d’aperçu Android illisible, ignorée")
                            continue
                        received_frame = True
                        missed_connections = 0
                        reconnect_delay_ms = 500
                        with self._lock:
                            self._latest = frame
                        if failure_reported:
                            failure_reported = False
                            log.info("Flux d’aperçu smartphone rétabli")
                            self.recovered.emit()
                        if self._preview_enabled.is_set():
                            preview_changed.set()
                    if self._running and not received_frame:
                        raise ConnectionError("Aucune image reçue du smartphone")
                except (PermissionError, SmartphoneProtocolError) as exc:
                    self._running = False
                    self.failed.emit(str(exc))
                    break
                except Exception as exc:
                    if not self._running:
                        break
                    missed_connections += 1
                    log.warning("Connexion aperçu smartphone interrompue (%d) : %s",
                                missed_connections, exc)
                    with self._lock:
                        self._latest = None
                    if missed_connections >= 3 and not failure_reported:
                        failure_reported = True
                        self.failed.emit(
                            "Connexion au smartphone interrompue. Vérifie le Wi-Fi ; "
                            "la reconnexion est en cours.\n"
                            f"Détail : {exc}")
                    for _ in range(reconnect_delay_ms // 100):
                        if not self._running:
                            break
                        self.msleep(100)
                    reconnect_delay_ms = min(reconnect_delay_ms * 2, 5000)
        except Exception as exc:
            self._running = False
            self.failed.emit(f"Configuration caméra smartphone invalide : {exc}")
        finally:
            preview_stopping.set()
            preview_changed.set()
            preview_thread.join()
            with self._lock:
                self._latest = None
            log.info("Flux smartphone arrêté")

    def _make_preview(self, frame: np.ndarray) -> QImage:
        small = webcam.shrink(frame, self._config.apercu_largeur)
        if self._config.miroir:
            small = cv2.flip(small, 1)   # avant le décor : seule la personne est inversée, pas le décor
        processor = self._preview_processor
        if processor is not None:
            try:
                small = processor(small)
            except Exception:
                if not self._processor_failed:   # une seule trace dans les logs, pas une par image
                    log.exception("Traitement de l'aperçu en échec : aperçu brut")
                    self._processor_failed = True
        return bgr_to_qimage(small)
