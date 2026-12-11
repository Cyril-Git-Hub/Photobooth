"""Consentement tactile et enregistrement facultatif d'un message vidéo d’événement."""
from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime
from pathlib import Path

import cv2
from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import (QButtonGroup, QGridLayout, QHBoxLayout, QLabel, QMessageBox,
                             QRadioButton, QSizePolicy, QVBoxLayout, QWidget)

from ...core.video_guestbook import (VideoGuestbookRecorder, commit_recording, delete_recording, event_folder,
                                     recording_for_guest, video_crop_rect)
from ...core.qt_image import bgr_to_qimage
from ..scale import px
from ..widgets.big_button import BigButton
from ..widgets.countdown_overlay import countdown_text
from .base import BaseScreen

log = logging.getLogger(__name__)


class GuestbookScreen(BaseScreen):
    allow_inactivity_reset = False

    def __init__(self, nav) -> None:
        super().__init__(nav)
        self._title = QLabel("Livre d'or")
        self._title.setObjectName("heading")
        self._title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hero_image = QLabel()
        self._hero_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hero_image.setMaximumHeight(px(420))
        self._hero_image.setMinimumHeight(px(220))
        self._hero_pixmap = QPixmap()
        self._invitation_title = QLabel("🎬 À VOUS DE JOUER !")
        self._invitation_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._invitation_title.setObjectName("heading")
        self._invitation_title.setStyleSheet(f"font-size: {px(46)}px; font-weight: 700;")
        self._invitation = QLabel(
            "Lola fête ses 18 ans… laissez votre réplique !\n"
            "Prenez la caméra, faites passer un message, racontez une anecdote ou souhaitez-lui le meilleur. "
            "Le clap est lancé pour 15 secondes !"
        )
        self._invitation.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._invitation.setWordWrap(True)
        self._invitation.setObjectName("note")
        self._message = QLabel()
        self._message.setObjectName("note")
        self._message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._message.setWordWrap(True)
        self._preview = QLabel()
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview.setMinimumSize(px(640), px(360))
        self._preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self._preview.setScaledContents(False)
        self._preview_pixmap = QPixmap()
        self._preview.hide()
        self._video_widget = QVideoWidget()
        self._video_widget.setMinimumSize(px(640), px(360))
        self._video_widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self._video_widget.hide()
        self._audio_output = QAudioOutput(self)
        self._player = QMediaPlayer(self)
        self._player.setAudioOutput(self._audio_output)
        self._player.setVideoOutput(self._video_widget)
        self._player.mediaStatusChanged.connect(self._loop_video_preview)
        self._player.errorOccurred.connect(self._video_preview_failed)
        self._countdown_label = QLabel(self._preview)
        self._countdown_color = "#ffd166"
        self._countdown_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._countdown_label.setStyleSheet(
            f"background: transparent; font-size: {px(88)}px; font-weight: 700; color: #ffd166;"
        )
        self._countdown_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._countdown_label.hide()
        self._video_orientation = "portrait"
        self._format_selector = QWidget(self)
        formats = QHBoxLayout(self._format_selector)
        formats.setContentsMargins(0, 0, 0, 0)
        formats.addStretch()
        formats.addWidget(QLabel("Format de la vidéo :"))
        self._portrait_choice = QRadioButton("Portrait")
        self._landscape_choice = QRadioButton("Paysage (groupe)")
        self._format_buttons = QButtonGroup(self)
        self._format_buttons.addButton(self._portrait_choice)
        self._format_buttons.addButton(self._landscape_choice)
        self._portrait_choice.setChecked(True)
        for choice in (self._portrait_choice, self._landscape_choice):
            choice.setMinimumHeight(px(55))
            choice.setStyleSheet(f"QRadioButton {{ font-size: {px(22)}px; padding: {px(8)}px; }} "
                                 f"QRadioButton::indicator {{ width: {px(26)}px; height: {px(26)}px; }}")
            formats.addWidget(choice)
        formats.addStretch()
        self._portrait_choice.toggled.connect(lambda checked: self._set_video_orientation("portrait") if checked else None)
        self._landscape_choice.toggled.connect(lambda checked: self._set_video_orientation("landscape") if checked else None)
        self._format_selector.hide()
        self._timer_label = QLabel()
        self._timer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._actions = QGridLayout()
        self._actions.setSpacing(px(20))
        self._actions.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._back = BigButton("Retour", "secondary")
        self._back.clicked.connect(lambda: self.nav.go_to("format_select"))
        self._start = BigButton("Continuer", "notListed")
        self._start.clicked.connect(self._accept)
        self._record = BigButton("Action !", "notListed")
        self._record.clicked.connect(self._begin_recording)
        self._stop = BigButton("Terminer l'enregistrement", "secondary")
        self._stop.clicked.connect(self._stop_recording)
        self._done = BigButton("Terminer", "secondary")
        self._done.clicked.connect(self._finish)
        self._cancel = BigButton("Annuler", "secondary")
        self._cancel.clicked.connect(self._cancel_action)
        self._validate_video = BigButton("Valider et enregistrer", "notListed")
        self._validate_video.clicked.connect(self._save_pending_video)
        self._retry_video = BigButton("Refaire la vidéo", "secondary")
        self._retry_video.clicked.connect(self._retry_recording)
        self._view_existing = BigButton("Voir ma vidéo", "notListed")
        self._view_existing.clicked.connect(self._view_saved_video)
        self._replace_existing = BigButton("Refaire ma vidéo", "secondary")
        self._replace_existing.clicked.connect(self._confirm_replace)
        self._delete_existing = BigButton("Supprimer ma vidéo", "secondary")
        self._delete_existing.clicked.connect(self._confirm_delete)
        self._back_saved_video = BigButton("Retour aux options", "secondary")
        self._back_saved_video.clicked.connect(self._return_from_saved_video)

        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._refresh_remaining)
        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._countdown_tick)
        self._countdown_remaining = 0
        self._recorder: VideoGuestbookRecorder | None = None
        self._webcam_departed = False
        self._pending_video: Path | None = None
        self._pending_folder: Path | None = None
        self._final_video: Path | None = None
        self._recording_started_at = 0.0
        self._smartphone_video_pending = False
        self._smartphone_video_active = False
        self._smartphone_video_cancelled = False
        self._event_id = ""
        self._camera_error_message = ""
        self._showing_video_review = False
        self._show_saved_video_actions = False
        self._return_to_saved_actions = False
        self._existing_video: Path | None = None
        self.nav.camera.preview_ready.connect(self._on_preview)
        self.nav.camera.failed.connect(self._on_camera_failed)
        self.nav.camera.recovered.connect(self._on_camera_recovered)
        self.nav.camera.video_started.connect(self._on_smartphone_video_started)
        self.nav.camera.video_finished.connect(self._on_smartphone_video_finished)
        self.nav.camera.video_failed.connect(self._on_smartphone_video_failed)
        self._build_layout()
        self.apply_theme(nav.theme)

    def apply_theme(self, theme) -> None:
        if theme is None:
            return
        self._title.setText(theme.guestbook_title)
        self._invitation_title.setText(theme.guestbook_invitation_title)
        self._invitation.setText(theme.guestbook_invitation)
        accent = theme.colors.get("accent", "#ffd166")
        self._countdown_color = accent
        self._countdown_label.setStyleSheet(
            f"background: transparent; font-size: {px(88)}px; font-weight: 700; color: {accent};"
        )

    def _build_layout(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(px(36), px(24), px(36), px(24))
        layout.setSpacing(px(10))
        layout.addWidget(self._invitation_title)
        layout.addWidget(self._hero_image)
        layout.addWidget(self._title)
        layout.addWidget(self._invitation)
        layout.addWidget(self._message)
        layout.addWidget(self._preview, 1)
        layout.addWidget(self._video_widget, 1)
        layout.addWidget(self._timer_label)
        layout.addWidget(self._format_selector)
        layout.addLayout(self._actions)

    def on_enter(self) -> None:
        self._portrait_choice.setChecked(True)
        self._video_orientation = "portrait"
        self._format_selector.hide()
        self._show_saved_video_actions = False
        self.nav.capture_display.set_live_preview(False)
        self._event_id = self.session.event_id
        self._preview.clear()
        self._preview_pixmap = QPixmap()
        self._preview.hide()
        self._countdown_timer.stop()
        self._countdown_label.clear()
        self._countdown_label.hide()
        self._hero_image.show()
        self._invitation_title.show()
        self._title.show()
        self._invitation.show()
        self._load_hero_image()
        QTimer.singleShot(0, self._scale_hero_image)
        self._timer_label.clear()
        self._stop_video_preview()
        self._message.clear()
        self._message.hide()
        self._existing_video = recording_for_guest(self.config, self._event_id, self.session.display_name)
        if self._existing_video is not None:
            self._invitation.hide()
            self._message.setText("Tu as déjà enregistré une vidéo pour cet événement. Tu peux la revoir, la supprimer ou la refaire.")
            self._message.show()
            self._show_actions(self._view_existing, self._replace_existing, self._delete_existing)
        else:
            self._show_actions(self._start)

    def _load_hero_image(self) -> None:
        theme_folder = getattr(self.nav.theme, "folder", self.config.dossier_theme)
        visual_folder = theme_folder / "visuels"
        candidates = (
            visual_folder / "livre_or.png", visual_folder / "livre_or.jpg",
            visual_folder / "livre_or.jpeg", visual_folder / "guestbook.png",
        )
        path = next((candidate for candidate in candidates if candidate.is_file()), None)
        if path is None:
            log.warning("Image d'accueil du livre d'or introuvable dans %s", visual_folder)
            self._hero_pixmap = QPixmap()
            self._hero_image.hide()
            return
        self._hero_pixmap = QPixmap(str(path)) if path is not None else QPixmap()
        if self._hero_pixmap.isNull():
            log.warning("Image d'accueil du livre d'or illisible : %s", path)
        self._hero_image.setVisible(not self._hero_pixmap.isNull())
        self._scale_hero_image()

    def _scale_hero_image(self) -> None:
        if self._hero_pixmap.isNull() or self._hero_image.size().isEmpty():
            return
        self._hero_image.setPixmap(self._hero_pixmap.scaled(
            self._hero_image.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._scale_hero_image()
        self._countdown_label.setGeometry(self._preview.rect())
        self._scale_preview_image()

    def on_leave(self) -> None:
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("idle")
        self.nav.capture_display.clear_countdown()
        self.nav.capture_display.set_live_preview(False)
        self._timer.stop()
        self._countdown_timer.stop()
        self.nav.camera.set_preview_enabled(False)
        self._stop_video_preview()
        if self._recorder is not None:
            self._webcam_departed = True
            if self._recorder.isRunning():
                self._recorder.cancel_recording()
        if (self.nav.camera.uses_smartphone and self._pending_video is not None
                and not self._showing_video_review):
            self._smartphone_video_cancelled = True
            if self._smartphone_video_active:
                self._stop_smartphone_video()

    def _accept(self) -> None:
        if self._recorder is not None and self._recorder.isRunning():
            self._message.setText("La vidéo précédente se termine. Attends quelques instants avant de recommencer.")
            self._message.show()
            self._show_actions(self._back)
            return
        if (self.nav.camera.uses_smartphone and self._pending_video is not None
                and not self._showing_video_review):
            self._message.setText("La vidéo précédente se termine. Attends quelques instants avant de recommencer.")
            self._message.show()
            self._show_actions(self._back)
            return
        active_event = self.nav.events.active_event()
        if not self._event_id or active_event is None or active_event.id != self._event_id:
            self._message.setText("Aucun événement actif : le message vidéo ne peut pas être classé.")
            self._message.show()
            self._show_actions(self._back)
            return
        try:
            folder = event_folder(self.config, self._event_id)
            folder.mkdir(parents=True, exist_ok=True)
        except (OSError, ValueError) as exc:
            log.exception("Préparation du dossier du livre d'or impossible")
            self._message.setText(f"Le livre d'or n'est pas disponible : {exc}")
            self._message.show()
            self._show_actions(self._back)
            return
        camera = self.nav.camera
        self._camera_error_message = ""
        self._showing_video_review = False
        self._hero_image.hide()
        self._invitation_title.hide()
        self._invitation.hide()
        getattr(camera, "show_phone_cue", lambda _cue: None)("look")
        camera.set_preview_processor(None)
        camera.set_preview_enabled(True)
        self.nav.capture_display.set_live_preview(True)
        if not camera.is_active():
            camera.start_camera()
        self._message.setText("Place-toi devant la caméra, puis touche « Action ! ».")
        self._message.show()
        self._preview.show()
        self._format_selector.setEnabled(True)
        self._format_selector.show()
        self._countdown_label.setGeometry(self._preview.rect())
        self._show_actions(self._record)

    def _set_video_orientation(self, orientation: str) -> None:
        self._video_orientation = orientation

    def _on_preview(self, image: QImage) -> None:
        if self.nav.current_name != "guestbook":
            return
        try:
            if self._showing_video_review:
                return
            x, y, width, height = video_crop_rect(image.width(), image.height(), self._video_orientation)
            self._preview_pixmap = QPixmap.fromImage(image.copy(x, y, width, height))
            self._scale_preview_image()
        finally:
            self.nav.camera.preview_consumed()

    def _on_camera_failed(self, message: str) -> None:
        if self.nav.current_name != "guestbook":
            return
        # Native recording/transfer has its own error signals. Losing the
        # framing stream must not replace its controls or a local video review.
        if (self._showing_video_review or self._show_saved_video_actions
                or (self.nav.camera.uses_smartphone and self._pending_video is not None)):
            log.warning("Aperçu livre d'or interrompu, parcours vidéo conservé : %s", message)
            return
        self._camera_error_message = message
        log.error("Caméra indisponible pour le livre d'or : %s", message)
        self._countdown_timer.stop()
        self._countdown_label.clear()
        self._countdown_label.hide()
        self.nav.capture_display.set_live_preview(False)
        if self._recorder is not None and self._recorder.isRunning():
            self._recorder.cancel_recording()
            self._timer.stop()
            self._show_actions(self._back)
        self._message.setText(message)
        self._message.show()
        if self._recorder is None or not self._recorder.isRunning():
            self._show_actions(self._back)

    def _on_camera_recovered(self) -> None:
        if (self.nav.current_name != "guestbook" or not self._camera_error_message
                or self._smartphone_video_pending or self._smartphone_video_active
                or self._pending_video is not None or self._showing_video_review):
            return
        self._camera_error_message = ""
        self._message.setText("Connexion caméra rétablie.")
        self._message.show()
        if self._existing_video is None:
            self.nav.capture_display.set_live_preview(True)
            self._show_actions(self._record)
        elif self._show_saved_video_actions:
            self._show_actions(self._view_existing, self._replace_existing,
                               self._delete_existing, self._done)
        else:
            self._show_actions(self._view_existing, self._replace_existing,
                               self._delete_existing)

    def _begin_recording(self) -> None:
        self._format_selector.setEnabled(False)
        self._format_selector.hide()
        self._countdown_remaining = 3
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("3")
        self._set_countdown_text(self._countdown_remaining)
        self.nav.capture_display.set_countdown(countdown_text(self._countdown_remaining))
        self._countdown_label.setGeometry(self._preview.rect())
        self._countdown_label.show()
        self._countdown_label.raise_()
        self._show_actions(self._cancel)
        self._countdown_timer.start()

    def _countdown_tick(self) -> None:
        self._countdown_remaining -= 1
        if self._countdown_remaining <= 0:
            self._countdown_timer.stop()
            self._countdown_label.clear()
            self._countdown_label.hide()
            self.nav.capture_display.clear_countdown()
            self._start_recording()
            return
        self._set_countdown_text(self._countdown_remaining)
        self.nav.capture_display.set_countdown(countdown_text(self._countdown_remaining))
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)(
            "capture" if self._countdown_remaining == 1 else str(self._countdown_remaining))

    def _set_countdown_text(self, remaining: int) -> None:
        text = countdown_text(remaining)
        self._countdown_label.setStyleSheet(
            f"background: transparent; font-size: {px(48 if remaining == 1 else 88)}px; "
            f"font-weight: 700; color: {self._countdown_color};"
        )
        self._countdown_label.setText(text)

    def _start_recording(self) -> None:
        folder = event_folder(self.config, self._event_id)
        filename = datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{uuid.uuid4().hex[:8]}.mp4"
        self._final_video = folder / filename
        pending_folder = folder / "_en_attente"
        try:
            pending_folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            log.exception("Création du dossier temporaire du livre d'or impossible")
            self._message.setText(f"Impossible de préparer la vidéo : {exc}")
            self._format_selector.setEnabled(True)
            self._format_selector.show()
            self._message.show()
            self._show_actions(self._record)
            return
        self._pending_folder = pending_folder
        pending_video = pending_folder / filename
        if self.nav.camera.uses_smartphone:
            self._pending_video = pending_video
            self._smartphone_video_pending = True
            self._smartphone_video_cancelled = False
            self._message.setText("Démarrage de l'enregistrement sur le smartphone…")
            self._message.show()
            self._show_actions(self._cancel)
            self.nav.camera.request_native_video_start(self._video_orientation)
            return
        self._recorder = VideoGuestbookRecorder(self._grab_recording_frame, pending_video, self)
        self._webcam_departed = False
        recorder = self._recorder
        recorder.remaining.connect(lambda seconds, current=recorder: self._on_webcam_remaining(current, seconds))
        recorder.completed.connect(lambda path, current=recorder: self._on_webcam_completed(current, path))
        recorder.cancelled.connect(lambda current=recorder: self._on_webcam_cancelled(current))
        recorder.failed.connect(lambda message, current=recorder: self._on_webcam_failed(current, message))
        self._recording_started_at = time.monotonic()
        self._message.setText("Enregistrement en cours. Touche le bouton pour arrêter, ou attends la fin des 15 secondes.")
        self._show_actions(self._stop, self._cancel)
        self._timer.start()
        self._recorder.start()

    def _on_webcam_remaining(self, recorder, seconds: int) -> None:
        if recorder is self._recorder and not self._webcam_departed and self.nav.current_name == "guestbook":
            self._set_remaining(seconds)

    def _on_webcam_completed(self, recorder, path: str) -> None:
        if recorder is not self._recorder:
            Path(path).unlink(missing_ok=True)
            return
        self._recorder = None
        if self._webcam_departed or self.nav.current_name != "guestbook":
            Path(path).unlink(missing_ok=True)
            self._recording_cancelled()
            return
        self._recording_completed(path)

    def _on_webcam_cancelled(self, recorder) -> None:
        if recorder is self._recorder:
            self._recorder = None
            self._recording_cancelled()

    def _on_webcam_failed(self, recorder, message: str) -> None:
        if recorder is self._recorder:
            self._recorder = None
            if not self._webcam_departed and self.nav.current_name == "guestbook":
                self._recording_failed(message)
            else:
                self._recording_cancelled()

    def _scale_preview_image(self) -> None:
        if self._preview_pixmap.isNull() or self._preview.size().isEmpty():
            return
        self._preview.setPixmap(self._preview_pixmap.scaled(
            self._preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))

    def _stop_recording(self) -> None:
        if self.nav.camera.uses_smartphone and self._smartphone_video_active and self._stop.isEnabled():
            self._stop_smartphone_video()
            return
        if self._recorder is not None and self._recorder.isRunning() and self._stop.isEnabled():
            log.info("Arrêt manuel de l'enregistrement du livre d'or demandé")
            self._recorder.stop_recording()
            self._timer.stop()
            self._timer_label.clear()
            self._stop.setEnabled(False)
            self._stop.hide()
            self._cancel.hide()
            self._message.setText("Finalisation du message…")

    def _on_smartphone_video_started(self) -> None:
        if not self._smartphone_video_pending:
            return
        self._smartphone_video_pending = False
        self._smartphone_video_active = True
        self._recording_started_at = time.monotonic()
        if self._smartphone_video_cancelled:
            self._stop_smartphone_video()
            return
        self._message.setText(
            "Enregistrement en cours sur le smartphone. Touche le bouton pour arrêter, "
            "ou attends la fin des 15 secondes."
        )
        self._show_actions(self._stop, self._cancel)
        self._timer.start()

    def _stop_smartphone_video(self) -> None:
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)(
            "idle" if self._smartphone_video_cancelled else "processing")
        self._smartphone_video_active = False
        self._timer.stop()
        self._timer_label.clear()
        self._stop.setEnabled(False)
        if self._smartphone_video_cancelled:
            self._show_actions(self._back)
        else:
            self._show_actions()
        self._message.setText(
            "Annulation de l'enregistrement…" if self._smartphone_video_cancelled
            else "Finalisation et transfert de la vidéo…"
        )
        if self._pending_video is None:
            self._recording_failed("Fichier temporaire vidéo absent.")
            return
        self.nav.camera.request_native_video_stop(self._pending_video)

    def _on_smartphone_video_finished(self, path: str) -> None:
        if self._smartphone_video_cancelled:
            Path(path).unlink(missing_ok=True)
            self._recording_cancelled()
        else:
            self._recording_completed(path)

    def _on_smartphone_video_failed(self, message: str) -> None:
        self._smartphone_video_pending = False
        self._smartphone_video_active = False
        if self._smartphone_video_cancelled:
            self._recording_cancelled()
        else:
            self._recording_failed(message)

    def _grab_recording_frame(self):
        frame = self.nav.camera.grab_frame()
        if frame is None:
            return None
        if self.config.miroir:
            frame = cv2.flip(frame, 1)
        x, y, width, height = video_crop_rect(frame.shape[1], frame.shape[0], self._video_orientation)
        return frame[y:y + height, x:x + width].copy()

    def _refresh_remaining(self) -> None:
        remaining = max(0, 15 - int(time.monotonic() - self._recording_started_at))
        self._set_remaining(remaining)

    def _set_remaining(self, seconds: int) -> None:
        self._timer_label.setText(f"Temps restant : {seconds} s")
        if seconds <= 0:
            self._stop_recording()

    def _recording_completed(self, path: str) -> None:
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("idle")
        self._smartphone_video_pending = False
        self._smartphone_video_active = False
        self._timer.stop()
        self._showing_video_review = True
        self._format_selector.hide()
        self._pending_video = Path(path)
        log.info("Vidéo du livre d'or en attente de validation : %s", path)
        self.nav.capture_display.set_live_preview(False)
        self.nav.camera.set_preview_enabled(False)
        self._hero_image.hide()
        self._invitation_title.hide()
        self._title.hide()
        self._invitation.hide()
        self._preview_pixmap = QPixmap()
        self._preview.show()
        self._timer_label.clear()
        self._countdown_label.clear()
        self._countdown_label.hide()
        self._message.setText("Regarde la vidéo, puis choisis si tu veux l'enregistrer ou la refaire.")
        self._message.show()
        self._start_video_preview(self._pending_video)
        self._show_actions(self._validate_video, self._retry_video, self._cancel)

    def _start_video_preview(self, path: Path) -> None:
        self._stop_video_preview()
        if not path.is_file():
            log.warning("Aperçu de la vidéo impossible : %s", path)
            self._message.setText("Aperçu indisponible. Tu peux quand même valider ou refaire la vidéo.")
            return
        self._preview.hide()
        self._video_widget.show()
        self._player.setSource(QUrl.fromLocalFile(str(path.resolve())))
        self._player.play()

    def _stop_video_preview(self) -> None:
        self._player.stop()
        self._player.setSource(QUrl())
        self._video_widget.hide()

    def _loop_video_preview(self, status) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self._player.setPosition(0)
            self._player.play()

    def _video_preview_failed(self, error, message: str) -> None:
        if error == QMediaPlayer.Error.NoError:
            return
        log.warning("Lecture du livre d'or impossible : %s", message)
        self._message.setText("La lecture de la vidéo est indisponible. Vérifie le format de la vidéo.")

    def _save_pending_video(self) -> None:
        if self._pending_video is None or self._final_video is None or not self._pending_video.is_file():
            self._message.setText("La vidéo en attente est introuvable. Tu peux refaire l'enregistrement.")
            self._message.show()
            self._show_actions(self._retry_video, self._cancel)
            return
        self._stop_video_preview()
        try:
            commit_recording(self._pending_video, self._final_video, self.session.display_name)
        except OSError as exc:
            log.exception("Enregistrement validé du livre d'or impossible")
            self._message.setText(f"La vidéo n'a pas pu être enregistrée : {exc}")
            self._message.show()
            return
        if self._existing_video is not None and self._existing_video != self._final_video:
            try:
                delete_recording(self._existing_video)
            except OSError:
                log.exception("Ancienne vidéo conservée après remplacement : %s", self._existing_video)
        self._existing_video = self._final_video
        log.info("Vidéo du livre d'or enregistrée : %s", self._final_video)
        try:
            self._pending_video.parent.rmdir()
        except OSError:
            pass
        self._pending_video = None
        self._pending_folder = None
        self._final_video = None
        self._preview.hide()
        self._message.setText("Merci ! Ta vidéo est enregistrée. Tu peux la revoir, la supprimer ou la refaire.")
        self._show_saved_video_actions = True
        self._show_actions(self._view_existing, self._replace_existing, self._delete_existing, self._done)

    def _view_saved_video(self) -> None:
        if self._existing_video is None or not self._existing_video.is_file():
            self._existing_video = recording_for_guest(self.config, self._event_id, self.session.display_name)
        if self._existing_video is None:
            self._message.setText("Aucune vidéo enregistrée pour cet invité.")
            self._show_actions(self._start)
            return
        self._return_to_saved_actions = self._show_saved_video_actions
        self._show_saved_video_actions = False
        self._showing_video_review = True
        self._hero_image.hide()
        self._invitation_title.hide()
        self._title.hide()
        self._invitation.hide()
        self._preview.show()
        self._start_video_preview(self._existing_video)
        self._message.setText("Voici ta vidéo. Elle reste enregistrée tant que tu ne la supprimes pas ou ne la remplaces pas.")
        self._show_actions(self._back_saved_video)

    def _return_from_saved_video(self) -> None:
        self._stop_video_preview()
        self._showing_video_review = False
        self._preview.hide()
        self._hero_image.show()
        self._invitation_title.show()
        self._title.show()
        self._invitation.setVisible(self._existing_video is None)
        self._show_saved_video_actions = self._return_to_saved_actions
        self._message.setText("Tu as déjà enregistré une vidéo pour cet événement. Tu peux la revoir, la supprimer ou la refaire.")
        self._show_actions(self._view_existing, self._replace_existing, self._delete_existing,
                           self._done if self._return_to_saved_actions else self._back)

    def _confirm_delete(self) -> None:
        if self._existing_video is None:
            return
        dialog = QMessageBox(QMessageBox.Icon.Warning, "Supprimer la vidéo ?",
                             "Cette action supprimera définitivement ta vidéo du livre d'or. Elle ne pourra pas être récupérée.",
                             QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes, self)
        dialog.button(QMessageBox.StandardButton.Cancel).setText("Non")
        dialog.button(QMessageBox.StandardButton.Yes).setText("Oui")
        if dialog.exec() != QMessageBox.StandardButton.Yes:
            return
        self._show_saved_video_actions = False
        self._stop_video_preview()
        delete_recording(self._existing_video)
        self._existing_video = None
        self._preview.hide()
        self._message.setText("Ta vidéo a été supprimée. Tu peux en enregistrer une nouvelle.")
        self._show_actions(self._start, self._done)

    def _confirm_replace(self) -> None:
        dialog = QMessageBox(QMessageBox.Icon.Warning, "Refaire la vidéo ?",
                             "Ta vidéo actuelle sera remplacée uniquement si tu valides la nouvelle. Si tu annules, l'ancienne sera conservée.",
                             QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes, self)
        dialog.button(QMessageBox.StandardButton.Cancel).setText("Non")
        dialog.button(QMessageBox.StandardButton.Yes).setText("Oui")
        if dialog.exec() == QMessageBox.StandardButton.Yes:
            self._show_saved_video_actions = False
            self._stop_video_preview()
            self._discard_pending_video()
            self._accept()

    def _retry_recording(self) -> None:
        self._discard_pending_video()
        self._camera_error_message = ""
        self._showing_video_review = False
        self._hero_image.hide()
        self._invitation_title.hide()
        self._title.hide()
        self._invitation.hide()
        self.nav.camera.set_preview_processor(None)
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("look")
        self.nav.camera.set_preview_enabled(True)
        self.nav.capture_display.set_live_preview(True)
        if not self.nav.camera.is_active():
            self.nav.camera.start_camera()
        self._preview.show()
        self._format_selector.setEnabled(True)
        self._format_selector.show()
        self._message.setText("Place-toi devant la caméra, puis touche « Action ! ».")
        self._show_actions(self._record)

    def _cancel_action(self) -> None:
        if self._countdown_timer.isActive():
            self._countdown_timer.stop()
            self._countdown_label.clear()
            self._countdown_label.hide()
            self.nav.capture_display.clear_countdown()
            self._format_selector.setEnabled(True)
            self._format_selector.show()
            self._message.setText("Place-toi devant la caméra, puis touche « Action ! ».")
            getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("look")
            self._show_actions(self._record)
            return
        if self.nav.camera.uses_smartphone and (
            self._smartphone_video_pending or self._smartphone_video_active
        ):
            self._smartphone_video_cancelled = True
            self._timer.stop()
            self._show_actions(self._back)
            self._message.setText("Annulation de l'enregistrement smartphone…")
            if self._smartphone_video_active:
                self._stop_smartphone_video()
            return
        if self._recorder is not None and self._recorder.isRunning():
            log.info("Annulation de l'enregistrement du livre d'or demandée")
            self._recorder.cancel_recording()
            self._timer.stop()
            self._timer_label.clear()
            self._stop.hide()
            self._cancel.hide()
            self._message.setText("Annulation de l'enregistrement…")
            self._show_actions(self._back)
            return
        self._discard_pending_video()
        self.nav.go_home()

    def _recording_cancelled(self) -> None:
        self._smartphone_video_pending = False
        self._smartphone_video_active = False
        self._smartphone_video_cancelled = False
        self._timer.stop()
        self._timer_label.clear()
        if self._pending_folder is not None:
            try:
                self._pending_folder.rmdir()
            except OSError:
                pass
            self._pending_folder = None
        self._format_selector.setEnabled(True)
        if self.nav.current_name == "guestbook" and not self._preview.isHidden():
            self._format_selector.show()
        self._message.setText(self._camera_error_message or "Vidéo annulée. Tu peux recommencer.")
        self._message.show()
        self._final_video = None
        self._pending_video = None
        if self.nav.current_name != "guestbook":
            return
        if self._preview.isHidden():
            self._show_actions(self._start)
        else:
            if not self._camera_error_message:
                getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("look")
            self._show_actions(self._back if self._camera_error_message else self._record)

    def _discard_pending_video(self) -> None:
        self._stop_video_preview()
        self._smartphone_video_pending = False
        self._smartphone_video_active = False
        self._smartphone_video_cancelled = False
        if self._pending_video is not None:
            self._pending_video.unlink(missing_ok=True)
        if self._pending_folder is not None:
            try:
                self._pending_folder.rmdir()
            except OSError:
                pass
        self._pending_video = None
        self._pending_folder = None
        self._final_video = None

    def _recording_failed(self, message: str) -> None:
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("idle")
        self._format_selector.hide()
        self._smartphone_video_pending = False
        self._smartphone_video_active = False
        self._smartphone_video_cancelled = False
        self._timer.stop()
        if self._pending_video is not None:
            self._pending_video.unlink(missing_ok=True)
        if self._pending_folder is not None:
            try:
                self._pending_folder.rmdir()
            except OSError:
                pass
        self._pending_folder = None
        self._pending_video = None
        self._final_video = None
        log.error("Échec du livre d'or vidéo : %s", message)
        self.nav.capture_display.set_live_preview(False)
        self._message.setText(f"Le message n'a pas pu être enregistré. {message}")
        self._message.show()
        self._timer_label.clear()
        self._countdown_label.clear()
        self._countdown_label.hide()
        self._show_actions(self._back)

    def _show_actions(self, *buttons) -> None:
        all_buttons = (self._start, self._record, self._stop, self._done, self._back,
                       self._cancel, self._validate_video, self._retry_video,
                       self._view_existing, self._replace_existing, self._delete_existing,
                       self._back_saved_video)
        for button in all_buttons:
            button.hide()
            self._actions.removeWidget(button)
        decision_buttons = (self._cancel, self._validate_video, self._retry_video,
                            self._back_saved_video)
        if (buttons and self._stop not in buttons and self._back not in buttons and self._done not in buttons
                and not any(button in decision_buttons for button in buttons)):
            buttons = (self._back, *buttons)
        columns = 2 if self._show_saved_video_actions else max(1, len(buttons))
        for index, button in enumerate(buttons):
            button.setEnabled(True)
            self._actions.addWidget(button, index // columns, index % columns)
            button.show()

    def _finish(self) -> None:
        self.nav.go_home()

    def stop_and_wait(self) -> None:
        if self._recorder is not None and self._recorder.isRunning():
            self._recorder.stop_recording()
            if not self._recorder.wait(15_000):
                log.warning("L'enregistrement du livre d'or est encore en cours à la fermeture")
