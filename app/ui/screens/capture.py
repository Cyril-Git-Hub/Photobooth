"""Écran de prise de vue : aperçu webcam avec décor, décompte, flash, enregistrement.

Photo unique : un décompte, une photo. Photomaton : une série de poses (décompte avant chacune, aperçu
rapide de la pose prise), assemblées en bande verticale à la fin.
"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from enum import Enum, auto
from pathlib import Path

from datetime import datetime

import cv2
import numpy as np
from PyQt6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, QTimer, pyqtSignal
from PyQt6.QtGui import QImage, QIcon, QMovie, QPixmap
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QScrollArea, QScroller, QStackedLayout, QStyle, QToolButton,
    QVBoxLayout, QWidget,
)

from ...core import (
    accessories, backgrounds, body_cutouts, frames, gif_builder, storage, strip_builder, virtual_masks,
)
from ...core.challenge_stamp import stamp_challenge_reference, stamp_challenge_title
from ...core.fight_background import customize_fight_background
from ...core.wanted_poster import stamp_wanted_poster
from ...core.compositor import SceneRenderer, crop_to_landscape, crop_to_portrait
from ...core.qt_image import bgr_to_qimage
from ...core.segmentation import RVM_MODEL_FILENAME, RvmMattingSegmenter, SegmentationError
from ...core.webcam import shrink
from ...paths import resource_path
from ..widgets.big_button import BigButton
from ..widgets.dance_pose import stamp_dance_pose
from ..widgets.preview_widget import PreviewWidget
from ..widgets.countdown_overlay import countdown_text
from .base import BaseScreen
from ..widgets.smartphone_zoom import SmartphoneZoom
from ..scale import px

log = logging.getLogger(__name__)

SAVE_ERROR = "Impossible d'enregistrer la photo.\nVérifie le dossier des photos et l'espace disque."
NO_FRAME_ERROR = "La caméra n'a pas fourni d'image."
BACKGROUND_ERROR = "Impossible de charger le décor choisi.\nReviens en arrière et choisis-en un autre, ou prends la photo sans décor."
PROCESS_ERROR = "Le détourage a échoué.\nRéessaie, ou reviens en arrière et prends la photo sans décor."
FRAME_ERROR = "Impossible de charger ce cadre.\nChoisis-en un autre ou reviens à l'écran précédent."
FLASH_PAUSE_MS = 700        # on laisse le flash se voir avant de passer à l'aperçu du résultat
POSE_REVIEW_MS = 1600       # photomaton : durée d'affichage de la pose qui vient d'être prise


PHOTO_DEVELOPMENT_TIMEOUT_MS = 5000
PHOTO_DEVELOPMENT_MINIMUM_MS = 3000


class _PhotoRenderSignals(QObject):
    finished = pyqtSignal(int, object, object)


class _NativePhotoSignals(QObject):
    finished = pyqtSignal(int, object, object)


class _NativePhotoTask(QRunnable):
    """Prépare la photo haute résolution sans bloquer l'interface tactile."""

    def __init__(self, job_id, frame, mirror, orientation, renderer, overlay, signals, cancelled):
        super().__init__()
        self.job_id, self.frame, self.mirror = job_id, frame, mirror
        self.orientation, self.renderer, self.signals = orientation, renderer, signals
        self.overlay = overlay
        self.cancelled = cancelled

    def run(self):
        try:
            if self.cancelled.is_set():
                return
            frame = self.frame
            if self.orientation != "portrait":
                frame = crop_to_landscape(frame)
            if self.mirror:
                frame = cv2.flip(frame, 1)
            source = crop_to_portrait(frame) if self.orientation == "portrait" else frame
            result = self.renderer.render_photo(frame) if self.renderer is not None else source
            if self.cancelled.is_set():
                return
            if self.overlay is not None:
                result = frames.apply_frame(result, self.overlay)
            if not self.cancelled.is_set():
                self.signals.finished.emit(self.job_id, (result, frame, source), None)
        except Exception as exc:
            if self.cancelled.is_set():
                return
            log.exception("Traitement de la photo smartphone impossible")
            self.signals.finished.emit(self.job_id, None, str(exc))


class _PhotoRenderTask(QRunnable):
    """Détoure toutes les images capturées hors du fil de l'interface."""

    def __init__(self, job_id: int, renderer: SceneRenderer, frames: list[np.ndarray],
                 signals: _PhotoRenderSignals,
                 matting_model_path: Path, downsample_ratio: float, cancelled: threading.Event) -> None:
        super().__init__()
        self._job_id = job_id
        self._renderer = renderer
        self._frames = tuple(frames)
        self._signals = signals
        self._matting_model_path = matting_model_path
        self._downsample_ratio = downsample_ratio
        self._cancelled = cancelled

    def run(self) -> None:
        started = time.perf_counter()
        try:
            if self._cancelled.is_set():
                return
            log.info("Post-traitement RVM de %d image(s) caméra figée(s) en %dx%d (ratio %.2f)",
                     len(self._frames), self._frames[0].shape[1], self._frames[0].shape[0],
                     self._downsample_ratio)
            matting = RvmMattingSegmenter(
                self._matting_model_path, self._downsample_ratio)
            try:
                results = []
                for frame in self._frames:
                    if self._cancelled.is_set():
                        return
                    alpha = matting.segment(frame)
                    if self._cancelled.is_set():
                        return
                    log.info("Alpha RVM : %.1f%% de pixels conservés",
                             float(np.mean(alpha > 0.5)) * 100)
                    results.append(self._renderer.render_photo(frame, alpha))
            finally:
                matting.close()
            if self._cancelled.is_set():
                return
            self._signals.finished.emit(self._job_id, results, None)
            log.info("Post-traitement RVM terminé en %.0f ms",
                     (time.perf_counter() - started) * 1000)
        except Exception as exc:
            if self._cancelled.is_set():
                return
            log.exception("Détourage final en échec")
            self._signals.finished.emit(self._job_id, None, str(exc))


class State(Enum):
    STARTING = auto()   # la caméra démarre
    READY = auto()      # aperçu en direct, bouton « Prendre la photo »
    COUNTING = auto()   # décompte en cours
    POSE_REVIEW = auto()  # photomaton : la pose prise s'affiche un instant avant la suivante
    SAVING = auto()     # flash + détourage + enregistrement
    ERROR = auto()      # message d'erreur + bouton « Réessayer »


class CaptureScreen(BaseScreen):
    def __init__(self, nav) -> None:
        super().__init__(nav)
        self._state = State.STARTING
        self._camera_connection_error = False
        self._active = False
        self._remaining = 0
        self._total = 1                                 # nombre de poses de la séquence en cours
        self._poses: list[np.ndarray] = []              # poses déjà prises (images finales, décor inclus)
        self._original_jpegs: list[bytes] = []           # JPEG natifs Android, conservés en plus du rendu
        self._error_text = ""
        self._renderer: SceneRenderer | None = None
        self._last_source_frame: np.ndarray | None = None
        self._last_development_source: np.ndarray | None = None
        self._development_sources: list[np.ndarray] = []
        self._development_effect_sources: list[np.ndarray] = []
        self._photo_render_job_id = 0
        self._photo_render_cancel = threading.Event()
        self._photo_development_started_at = 0.0
        self._photo_render_signals = _PhotoRenderSignals(self)
        self._photo_render_signals.finished.connect(self._on_photo_rendered)
        self._native_photo_job_id = 0
        self._native_photo_cancel = threading.Event()
        self._native_photo_request_id = None
        self._capture_generation = 0
        self._phone_sequence_id = None
        self._native_photo_signals = _NativePhotoSignals(self)
        self._native_photo_signals.finished.connect(self._on_native_photo_processed)
        self._background_cache: tuple | None = None   # (chemin, image) : évite de relire le décor à chaque reprise
        self._frame_overlay: np.ndarray | None = None
        self._frame_gallery_open = False
        self._mask_gallery_open = False
        self._frame_buttons: dict[Path, QToolButton] = {}
        self._mask_assets: dict[Path, virtual_masks.MaskAsset] = {}
        self._mask_buttons: dict[Path | None, QToolButton] = {}
        self._mask_processor: virtual_masks.FaceMaskRenderer | None = None
        self._mask_error = ""
        self._accessory_processor: accessories.AccessoryRenderer | None = None
        self._body_cutout_processor: body_cutouts.BodyCutoutRenderer | None = None
        self._body_mask_debug_mode = 0
        self._dance_auto_started = False
        self._controls_before_busy = None

        self._preview = PreviewWidget()
        self._development_animation = QLabel()
        self._development_animation.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._development_animation.setObjectName("photoDevelopmentAnimation")
        self._development_movie: QMovie | None = None
        self._development_view = QWidget()
        self._development_view_stack = QStackedLayout(self._development_view)
        self._development_view_stack.setContentsMargins(0, 0, 0, 0)
        self._development_view_stack.addWidget(self._preview)
        self._development_view_stack.addWidget(self._development_animation)
        self._frame_panel = QWidget()
        frame_layout = QVBoxLayout(self._frame_panel)
        frame_layout.setContentsMargins(0, 0, 0, 0)
        frame_layout.setSpacing(0)
        self._frame_host = QWidget()
        self._frame_row = QHBoxLayout(self._frame_host)
        self._frame_row.setContentsMargins(px(4), px(2), px(4), px(2))
        self._frame_row.setSpacing(px(6))
        self._frame_scroll = QScrollArea()
        self._frame_scroll.setWidgetResizable(True)
        self._frame_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._frame_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._frame_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._frame_scroll.setFixedHeight(px(70))
        self._frame_scroll.setWidget(self._frame_host)
        QScroller.grabGesture(self._frame_scroll.viewport(), QScroller.ScrollerGestureType.LeftMouseButtonGesture)
        QScroller.grabGesture(self._frame_scroll.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        frame_layout.addWidget(self._frame_scroll)
        self._frame_panel.setVisible(False)

        self._mask_panel = QWidget()
        mask_layout = QVBoxLayout(self._mask_panel)
        mask_layout.setContentsMargins(0, 0, 0, 0)
        mask_layout.setSpacing(0)
        self._mask_host = QWidget()
        self._mask_row = QHBoxLayout(self._mask_host)
        self._mask_row.setContentsMargins(px(4), px(2), px(4), px(2))
        self._mask_row.setSpacing(px(6))
        self._mask_scroll = QScrollArea()
        self._mask_scroll.setWidgetResizable(True)
        self._mask_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._mask_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._mask_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Une bande compacte laisse davantage de hauteur à l'aperçu caméra.
        # La rangée reste défilante horizontalement, au doigt ou avec la barre.
        self._mask_scroll.setFixedHeight(px(70))
        self._mask_scroll.setWidget(self._mask_host)
        QScroller.grabGesture(self._mask_scroll.viewport(), QScroller.ScrollerGestureType.LeftMouseButtonGesture)
        QScroller.grabGesture(self._mask_scroll.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        mask_layout.addWidget(self._mask_scroll)
        self._mask_panel.setVisible(False)

        self._status = QLabel("")
        self._status.setObjectName("note")
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._back = BigButton("Retour", "secondary")
        self._back.clicked.connect(self._go_back)
        self._frame_option = QToolButton()
        self._frame_option.setObjectName("captureChoiceButton")
        self._frame_option.setText("Cadre")
        self._frame_option.setToolTip("Afficher les cadres à ajouter à la photo")
        self._frame_option.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self._frame_option.setCheckable(True)
        self._frame_option.setFixedSize(px(120), px(60))
        self._frame_option.clicked.connect(self._toggle_frame_gallery)
        self._mask_option = QToolButton()
        self._mask_option.setObjectName("captureChoiceButton")
        self._mask_option.setText("Masque")
        self._mask_option.setToolTip("Afficher les masques à ajouter à la photo")
        self._mask_option.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self._mask_option.setCheckable(True)
        self._mask_option.setFixedSize(px(120), px(60))
        self._mask_option.clicked.connect(self._toggle_mask_gallery)
        self._body_mask_option = QToolButton()
        self._body_mask_option.setObjectName("captureChoiceButton")
        self._body_mask_option.setText("Diagnostic : aucun")
        self._body_mask_option.setToolTip(
            "Cliquer pour alterner entre le masque final et les catégories détectées")
        self._body_mask_option.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self._body_mask_option.setFixedSize(px(190), px(60))
        self._body_mask_option.setVisible(False)
        self._body_mask_option.clicked.connect(self._cycle_body_mask_debug)
        self._action = BigButton("Prendre la photo", "notListed")
        self._action.clicked.connect(lambda: self._on_action())
        self._zoom_controls = SmartphoneZoom(nav.camera)
        self._zoom_controls.busy_changed.connect(self._on_zoom_busy)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(px(30), px(30), px(30), px(30))
        layout.setSpacing(px(16))
        layout.addWidget(self._development_view, 1)
        layout.addWidget(self._zoom_controls)
        layout.addWidget(self._frame_panel)
        layout.addWidget(self._mask_panel)
        layout.addWidget(self._status)
        row = QHBoxLayout()
        row.setSpacing(px(30))
        row.addStretch(1)
        row.addWidget(self._back)
        row.addWidget(self._frame_option)
        row.addWidget(self._mask_option)
        row.addWidget(self._body_mask_option)
        row.addWidget(self._action)
        row.addStretch(1)
        layout.addLayout(row)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)

        nav.camera.preview_ready.connect(self._on_preview)
        nav.camera.failed.connect(self._on_camera_failed)
        nav.camera.recovered.connect(self._on_camera_recovered)
        nav.camera.photo_captured.connect(self._on_native_photo_captured)
        nav.camera.photo_failed.connect(self._on_native_photo_failed)

    @property
    def allow_inactivity_reset(self) -> bool:
        # pas de retour automatique à l'accueil au milieu d'une prise
        return self._state not in (State.COUNTING, State.POSE_REVIEW, State.SAVING)

    # ---------- cycle de vie ----------

    def on_enter(self) -> None:
        self._active = True
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("look")
        self._zoom_controls.begin()
        self._begin()

    def on_leave(self) -> None:
        CaptureScreen._end_phone_sequence(self)
        self._active = False
        self._photo_render_cancel.set()
        self._native_photo_cancel.set()
        self._capture_generation += 1
        self._photo_render_job_id += 1
        if self._native_photo_request_id:
            getattr(self.nav.camera, "cancel_native_photo", lambda _id: None)(self._native_photo_request_id)
        self._native_photo_request_id = None
        self._native_photo_job_id += 1
        self._restore_capture_controls()
        self._back.show()
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("idle")
        self._zoom_controls.end()
        self._frame_gallery_open = self._mask_gallery_open = False
        self._frame_panel.hide()
        self._mask_panel.hide()
        for option in (self._frame_option, self._mask_option):
            blocked = option.blockSignals(True)
            option.setChecked(False)
            option.blockSignals(blocked)
        self.nav.capture_display.clear_countdown()
        self._timer.stop()
        self._poses = []
        self._original_jpegs = []
        self._frame_overlay = None
        self._body_mask_debug_mode = 0
        self._body_mask_option.setText("Diagnostic : aucun")
        self._preview.overlay.clear()
        self._preview.set_dance_pose(None)
        if self._development_movie is not None:
            self._development_movie.stop()
        self._development_view_stack.setCurrentWidget(self._preview)
        camera = self.nav.camera
        camera.set_preview_processor(None)
        camera.set_preview_enabled(False)
        self._renderer = None
        self._mask_processor = None
        self._close_body_cutout_processor()
        if self._accessory_processor is not None:
            self._accessory_processor.close()
            self._accessory_processor = None

    def _begin(self) -> None:
        """Prépare le décor puis démarre (ou reprend) l'aperçu. Appelé à l'arrivée et par « Réessayer »."""
        self._poses = []
        self._original_jpegs = []
        self._dance_auto_started = False
        reference = (QImage.fromData(self.session.challenge_reference_png, "PNG")
                     if self.session.challenge_reference_png else None)
        self._preview.set_colors(self.nav.theme.colors if self.nav.theme else None)
        self._preview.set_reference_image(reference, self.nav.theme.colors if self.nav.theme else None)
        self._preview.set_dance_pose(None)
        if not self._prepare_scene():
            return
        camera = self.nav.camera
        camera.set_preview_enabled(True)
        camera.start_camera()
        self._set_state(State.READY if camera.has_frame() else State.STARTING)

    def _prepare_scene(self) -> bool:
        camera = self.nav.camera
        camera.set_preview_processor(None)
        self._renderer = None
        self._frame_overlay = None
        self._mask_processor = None
        self._mask_error = ""
        self._close_body_cutout_processor()
        self._body_mask_debug_mode = 0
        self._body_mask_option.setText("Diagnostic : aucun")
        self._body_mask_option.setVisible(bool(self.session.challenge_body_cutouts))
        if self._accessory_processor is not None:
            self._accessory_processor.close()
            self._accessory_processor = None
        is_dance = self.session.challenge_type == "dance"
        is_wanted = self.session.challenge_type == "wanted"
        is_fighter = self.session.challenge_type == "street_fighter"
        is_before_after = bool(self.session.before_after_stage)
        self._frame_option.setVisible(
            self.session.photo_format == "single" and not is_dance
            and not is_wanted and not is_fighter and not is_before_after)
        self._mask_option.setVisible(not is_dance and not is_wanted and not is_fighter and not is_before_after)
        if is_dance:
            self.session.clear_virtual_masks()
            self._mask_panel.hide()
        else:
            self._prepare_mask_gallery()
            if is_wanted or is_fighter or is_before_after:
                self._mask_option.hide()
                self._mask_panel.hide()
        if self.session.frame_mode:
            self._frame_panel.setVisible(self._frame_gallery_open)
            if not self._prepare_frame():
                return False
        elif self._frame_gallery_open:
            self._frame_panel.setVisible(True)
            if not self._prepare_frame():
                return False
        else:
            self._frame_panel.setVisible(False)
        path = self.session.background_path
        if path is None:                       # « Sans décor » : photo normale
            if self.session.challenge_body_cutouts:
                self._fail("Ce défi nécessite un décor pour remplacer les parties masquées.")
                return False
            self._update_preview_processor()
            return True
        background = self._load_background(path)
        if background is None:
            message = (f"Le décor de ce défi est introuvable :\n{path}\n"
                       "Ajoute l’image dans le dossier du thème, puis réessaie."
                       if self.session.challenge_body_cutouts else BACKGROUND_ERROR)
            self._fail(message)
            return False
        if is_fighter:
            opponent = self.session.challenge_opponent_path
            if opponent is None:
                self._fail("Aucun héros n'a été sélectionné pour ce défi.")
                return False
            try:
                background = customize_fight_background(
                    background, self.session.display_name, opponent)
            except Exception:
                log.exception("Impossible de préparer le fond du combat")
                self._fail("Impossible de préparer le fond du combat. Vérifie le fichier du héros.")
                return False
        try:
            segmenter = self.nav.get_segmenter()
        except SegmentationError as exc:
            log.error("Détourage indisponible : %s", exc.args[0])
            self._fail(exc.args[0])
            return False
        mask_modifier = None
        if self.session.challenge_body_cutouts:
            try:
                self._body_cutout_processor = body_cutouts.BodyCutoutRenderer(
                    self.config.dossier_modeles / body_cutouts.BODY_PARTS_MODEL_FILENAME,
                    self.session.challenge_body_cutouts,
                    self.config.dossier_modeles / body_cutouts.POSE_MODEL_FILENAME)
            except body_cutouts.BodyCutoutError as exc:
                self._fail(str(exc))
                return False
            mask_modifier = self._body_cutout_processor.apply_to_mask
        preview_mask_modifier = (
            self._body_cutout_processor.apply_to_mask_preview
            if self._body_cutout_processor is not None else None
        )
        self._renderer = SceneRenderer(
            segmenter, background, mask_modifier, preview_mask_modifier,
            orientation=self.session.photo_orientation,
            subject_offset_x=-0.18 if is_fighter else 0.0)
        self._update_preview_processor()
        return True

    def _prepare_mask_gallery(self) -> None:
        """Construit la rangée de masques fournis et ceux ajoutés dans masques/."""
        while self._mask_row.count():
            widget = self._mask_row.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        self._mask_buttons.clear()
        theme_masks = self.config.dossier_theme / "masques"
        assets = virtual_masks.scan_masks([theme_masks])
        if assets:
            log.info("%d masque(s) charge(s) depuis le theme %s", len(assets), theme_masks)
        else:
            defaults = resource_path("assets/masques")
            assets = virtual_masks.scan_masks([defaults, self.config.dossier_masques])
            log.info("%d masque(s) charge(s) depuis les ressources par defaut", len(assets))
        self._mask_assets = {asset.path: asset for asset in assets}
        self._mask_option.setVisible(bool(assets))
        self._mask_panel.setVisible(bool(assets) and self._mask_gallery_open)
        if not assets:
            self.session.clear_virtual_masks()
            return

        none = QToolButton()
        none.setObjectName("virtualMaskButton")
        none.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogCancelButton))
        none.setIconSize(QSize(px(30), px(30)))
        none.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        none.setToolTip("Aucun masque")
        none.setAccessibleName("Aucun masque")
        none.setCheckable(True)
        none.setFixedSize(px(52), px(52))
        none.clicked.connect(lambda _checked=False: self._select_masks([]))
        self._mask_row.addWidget(none)
        self._mask_buttons[None] = none
        icon_size = QSize(px(40), px(40))
        for asset in assets:
            rgba = cv2.cvtColor(asset.image, cv2.COLOR_BGRA2RGBA)
            height, width = rgba.shape[:2]
            image = QImage(rgba.data, width, height, width * 4, QImage.Format.Format_RGBA8888).copy()
            thumbnail = image.scaled(icon_size, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
            button = QToolButton()
            button.setObjectName("virtualMaskButton")
            button.setIcon(QIcon(QPixmap.fromImage(thumbnail)))
            button.setIconSize(icon_size)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            button.setToolTip(asset.name)
            button.setAccessibleName(asset.name)
            button.setCheckable(True)
            button.setFixedSize(px(52), px(52))
            button.clicked.connect(lambda checked=False, p=asset.path: self._toggle_mask(p, checked))
            self._mask_row.addWidget(button)
            self._mask_buttons[asset.path] = button
        selected = list(self.session.virtual_mask_paths)
        if not selected and self.session.virtual_mask_path is not None:
            selected = [self.session.virtual_mask_path]
        if not selected and self.session.challenge_mask:
            wanted = self.session.challenge_mask.casefold()
            match = next((asset.path for asset in assets
                          if asset.path.stem.casefold() == wanted), None)
            selected = [match] if match is not None else []
        self._select_masks([path for path in selected if path in self._mask_assets])

    def _toggle_mask(self, path: Path, checked: bool) -> None:
        selected = list(self.session.virtual_mask_paths)
        if checked:
            anchor = self._mask_assets[path].anchor
            selected = [existing for existing in selected
                        if existing not in self._mask_assets
                        or self._mask_assets[existing].anchor != anchor]
            selected.append(path)
        else:
            selected = [existing for existing in selected if existing != path]
        self._select_masks(selected)

    def _select_masks(self, paths: list[Path]) -> None:
        paths = list(dict.fromkeys(path for path in paths if path in self._mask_assets))
        # Un seul masque par emplacement ; en cas de doublon, garder le dernier choisi.
        unique_by_anchor: dict[str, Path] = {}
        for path in paths:
            unique_by_anchor[self._mask_assets[path].anchor] = path
        paths = list(unique_by_anchor.values())
        self.session.virtual_mask_paths = paths
        self.session.virtual_mask_path = paths[0] if paths else None
        self._mask_processor = None
        self._mask_error = ""
        assets = [self._mask_assets[path] for path in paths]
        if assets:
            try:
                self._mask_processor = virtual_masks.FaceMaskRenderer(assets)
            except Exception as exc:
                log.warning("Détection des visages indisponible : %s", exc)
                self._mask_error = "Détection visage indisponible : masque désactivé."
                self.session.clear_virtual_masks()
                paths = []
        for button_path, button in self._mask_buttons.items():
            button.setChecked((button_path is None and not paths) or button_path in paths)
        self._update_preview_processor()
        if self._state is State.READY:
            self._update_mask_status()

    def _toggle_mask_gallery(self, checked: bool) -> None:
        self._mask_gallery_open = checked
        self._mask_panel.setVisible(checked and bool(self._mask_assets))

    def _toggle_frame_gallery(self, checked: bool) -> None:
        self._frame_gallery_open = checked
        self._frame_panel.setVisible(checked)
        if checked:
            self._prepare_frame()

    def _update_preview_processor(self) -> None:
        """Compose décor/cadre et masque dans cet ordre, pour l'aperçu webcam."""
        is_wanted = self.session.challenge_type == "wanted"
        scene_processor = self._renderer.render_preview if self._renderer and (
            self.config.apercu_incruste or self.session.challenge_body_cutouts
            or self.session.challenge_type == "street_fighter") else None
        frame_overlay = self._frame_overlay if self.session.frame_mode else None
        mask_processor = self._mask_processor
        if (not is_wanted and scene_processor is None and frame_overlay is None and mask_processor is None
                and self.session.photo_orientation != "portrait" and not self.nav.camera.uses_smartphone):
            self.nav.camera.set_preview_processor(None)
            return

        def process(frame: np.ndarray) -> np.ndarray:
            if self.nav.camera.uses_smartphone and self.session.photo_orientation != "portrait":
                frame = crop_to_landscape(frame)
            if is_wanted:
                return stamp_wanted_poster(
                    frame, self.session.wanted_accusation, self.session.wanted_bounty)
            if self._body_mask_debug_mode == 2 and self._body_cutout_processor is not None:
                image = self._body_cutout_processor.render_parsing_debug_preview(frame)
                return crop_to_portrait(image) if self.session.photo_orientation == "portrait" else image
            if self._body_mask_debug_mode == 1 and self._renderer is not None:
                return self._renderer.render_mask_debug_preview(frame)
            rendered = scene_processor(frame) if scene_processor is not None else frame
            source = crop_to_portrait(frame) if self.session.photo_orientation == "portrait" else frame
            if scene_processor is None:
                rendered = source
            if frame_overlay is not None:
                rendered = frames.apply_frame(rendered, frame_overlay)
            if mask_processor is not None:
                rendered = mask_processor.process_preview(source, rendered)
            return rendered

        self.nav.camera.set_preview_processor(process)

    def _cycle_body_mask_debug(self, _checked: bool = False) -> None:
        self._body_mask_debug_mode = (self._body_mask_debug_mode + 1) % 3
        labels = ("Diagnostic : aucun", "Diagnostic : masque", "Diagnostic : catégories")
        self._body_mask_option.setText(labels[self._body_mask_debug_mode])
        self._update_preview_processor()

    def _close_body_cutout_processor(self) -> None:
        if self._body_cutout_processor is not None:
            self._body_cutout_processor.close()
            self._body_cutout_processor = None

    def _update_mask_status(self) -> None:
        if self._state is not State.READY:
            return
        if self._mask_error:
            self._status.setText(self._challenge_status(self._mask_error))
        elif self._mask_processor is not None:
            if self._mask_processor.disabled:
                message = "Masque désactivé : la détection était trop lente. La photo reste disponible."
            elif self._mask_processor.last_face_count == 0:
                message = "Place ton visage face à la caméra pour afficher le masque."
            else:
                message = f"{len(self.session.virtual_mask_paths)} masque(s) actif(s) · {self._mask_processor.last_face_count} visage(s) détecté(s)."
            self._status.setText(self._challenge_status(message))
        else:
            self._status.setText(self._ready_status_text())

    def _ready_status_text(self) -> str:
        if self.session.before_after_stage == "before":
            return "Fais ta photo de début d’événement et reviens en faire une autre en fin d’événement avant de partir."
        if self.session.before_after_stage == "after":
            return "Fais ta photo de fin d’événement avant de partir : elle sera gardée avec ta photo de début."
        planned = self._planned_poses()
        message = ("Place-toi et prends la photo !" if self.session.frame_mode else
                   f"Prépare-toi : {planned} images pour ton GIF animé !" if self.session.photo_format == "gif" else
                   "Place-toi dans le cadre, puis appuie sur le bouton !" if planned == 1 else
                   f"Place-toi dans le cadre : {planned} photos vont être prises à la suite !")
        return self._challenge_status(message)

    def _challenge_status(self, message: str) -> str:
        if self.session.challenge_instruction:
            return f"Défi : {self.session.challenge_instruction}\n{message}"
        return message

    def _prepare_frame(self) -> bool:
        """Construit la galerie des cadres sans en imposer un au premier affichage."""
        while self._frame_row.count():
            widget = self._frame_row.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        self._frame_buttons.clear()
        none = QToolButton()
        none.setObjectName("captureChoiceButton")
        none.setText("Sans cadre")
        none.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        none.setCheckable(True)
        none.setFixedHeight(px(52))
        none.clicked.connect(self._select_no_frame)
        self._no_frame_button = none
        self._frame_row.addWidget(none)
        icon_size = QSize(px(40), px(40))
        frame_folder = self.nav.theme.frames if self.nav.theme and self.nav.theme.frames.exists() else self.config.dossier_cadres
        available_frames = [(path, frames.load_frame(path)) for path in frames.scan_frames(frame_folder)]
        available_frames = [(path, overlay) for path, overlay in available_frames if overlay is not None]
        if not available_frames and frame_folder != self.config.dossier_cadres:
            frame_folder = self.config.dossier_cadres
            available_frames = [(path, frames.load_frame(path)) for path in frames.scan_frames(frame_folder)]
            available_frames = [(path, overlay) for path, overlay in available_frames if overlay is not None]
        for path, overlay in available_frames:
            rgba = cv2.cvtColor(overlay, cv2.COLOR_BGRA2RGBA)
            height, width = rgba.shape[:2]
            image = QImage(rgba.data, width, height, width * 4, QImage.Format.Format_RGBA8888).copy()
            thumbnail = image.scaled(icon_size, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
            button = QToolButton()
            button.setObjectName("captureChoiceButton")
            button.setIcon(QIcon(QPixmap.fromImage(thumbnail)))
            button.setIconSize(icon_size)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            button.setToolTip(path.stem)
            button.setAccessibleName(path.stem)
            button.setCheckable(True)
            button.setFixedSize(px(52), px(52))
            button.clicked.connect(lambda _checked=False, p=path: self._select_frame(p))
            self._frame_row.addWidget(button)
            self._frame_buttons[path] = button
        if not self._frame_buttons:
            none.setChecked(True)
            self.session.frame_mode = False
            self.session.frame_path = None
            self._frame_overlay = None
            self._status.setText("Aucun cadre disponible.")
            self._update_preview_processor()
            return True

        if self.session.frame_mode:
            selected = self.session.frame_path if self.session.frame_path in self._frame_buttons else next(iter(self._frame_buttons))
            return self._select_frame(selected)
        none.setChecked(True)
        return True

    def _select_no_frame(self) -> None:
        self.session.frame_mode = False
        self.session.frame_path = None
        self._frame_overlay = None
        self._no_frame_button.setChecked(True)
        for button in self._frame_buttons.values():
            button.setChecked(False)
        self._update_preview_processor()
        if self._state is State.ERROR:
            self._set_state(State.READY if self.nav.camera.has_frame() else State.STARTING)

    def _select_frame(self, path: Path) -> bool:
        overlay = frames.load_frame(path)
        if overlay is None:
            self._frame_overlay = None
            self._fail(FRAME_ERROR)
            return False
        self._frame_overlay = overlay
        self.session.frame_mode = True
        self.session.frame_path = path
        self._no_frame_button.setChecked(False)
        self._update_preview_processor()
        for button_path, button in self._frame_buttons.items():
            button.setChecked(button_path == path)
        if self._state is State.ERROR:
            self._set_state(State.ERROR)  # recalcule l'état du bouton « Réessayer » après un changement de cadre
        return True

    def _go_back(self) -> None:
        if self._state in (State.COUNTING, State.POSE_REVIEW, State.SAVING) and self.session.challenge_type != "dance":
            self._cancel_capture()
            return
        if self.session.before_after_stage:
            self.nav.go_to("format_select")
        elif self.session.challenge_id:
            self.nav.go_to("challenge")
        elif self.session.photo_format == "gif":
            self.nav.go_to("gif_options")
        elif self.session.frame_mode:
            self.nav.go_to("format_select")
        else:
            self.nav.go_back()

    def _cancel_capture(self) -> None:
        CaptureScreen._end_phone_sequence(self)
        self._photo_render_cancel.set()
        self._native_photo_cancel.set()
        self._capture_generation += 1
        self._native_photo_job_id += 1
        self._photo_render_job_id += 1
        if self._native_photo_request_id:
            getattr(self.nav.camera, "cancel_native_photo", lambda _id: None)(self._native_photo_request_id)
        self._native_photo_request_id = None
        self._timer.stop()
        self.nav.capture_display.clear_countdown()
        self._preview.overlay.clear()
        self._preview.set_dance_pose(None)
        if self._development_movie is not None:
            self._development_movie.stop()
        self._development_view_stack.setCurrentWidget(self._preview)
        self._poses = []
        self._original_jpegs = []
        self._development_sources = []
        self._development_effect_sources = []
        self._last_source_frame = None
        self._last_development_source = None
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("look")
        self.nav.camera.set_preview_enabled(True)
        self._set_state(State.READY if self.nav.camera.has_frame() else State.STARTING)

    def _load_background(self, path):
        if self._background_cache is not None and self._background_cache[0] == path:
            return self._background_cache[1]
        image = backgrounds.load_image(path)
        self._background_cache = (path, image) if image is not None else None
        return image

    # ---------- états ----------

    def _restore_capture_controls(self) -> None:
        if self._controls_before_busy is None:
            return
        for control, visible, retain in self._controls_before_busy:
            policy = control.sizePolicy()
            policy.setRetainSizeWhenHidden(retain)
            control.setSizePolicy(policy)
            control.setVisible(visible)
        self._controls_before_busy = None

    def _set_state(self, state: State) -> None:
        self._state = state
        busy = state in (State.COUNTING, State.POSE_REVIEW, State.SAVING)
        planned = self._planned_poses()
        can_cancel_dance = self.session.challenge_type == "dance"
        if busy and self._controls_before_busy is None:
            controls = [self._frame_option, self._mask_option, self._frame_panel,
                        self._mask_panel, self._body_mask_option, self._action, self._zoom_controls]
            self._controls_before_busy = []
            for control in controls:
                visible = not control.isHidden()
                policy = control.sizePolicy()
                retain = policy.retainSizeWhenHidden()
                self._controls_before_busy.append((control, visible, retain))
                if visible:
                    policy.setRetainSizeWhenHidden(True)
                    control.setSizePolicy(policy)
                    control.hide()
        elif not busy and self._controls_before_busy is not None:
            self._restore_capture_controls()
        self._back.setEnabled(True)
        self._back.setText("Annuler le défi" if can_cancel_dance else "Annuler la prise" if busy else "Retour")
        self._frame_option.setEnabled(not busy)
        self._mask_option.setEnabled(not busy)
        for button in self._frame_buttons.values():
            button.setEnabled(not busy)
        if hasattr(self, "_no_frame_button"):
            self._no_frame_button.setEnabled(not busy)
        for button in self._mask_buttons.values():
            button.setEnabled(not busy)
        frame_ready = not self.session.frame_mode or self._frame_overlay is not None
        self._action.setEnabled(state in (State.READY, State.ERROR) and frame_ready)
        if hasattr(self, "_zoom_controls"):
            self._zoom_controls.set_available(state is State.READY)
            if self._zoom_controls.busy:
                self._action.setEnabled(False)
        self._action.setVisible(not busy and (self.session.challenge_type != "dance" or state is State.ERROR))
        if self.session.challenge_type == "dance" or self.session.before_after_stage:
            self._frame_option.hide()
            self._mask_option.hide()
            self._frame_panel.hide()
            self._mask_panel.hide()
        action_text = "Lancer le GIF" if self.session.photo_format == "gif" else "Lancer le photomaton"
        self._action.setText("Réessayer" if state is State.ERROR
                             else "Prendre la photo" if planned == 1 else action_text)
        self._status.setText("")
        if state is State.STARTING:
            self._preview.set_message("Démarrage de la caméra…")
        elif state is State.READY:
            self._status.setText(self._ready_status_text())
            self._update_mask_status()
            if self.session.challenge_type == "dance" and not self._dance_auto_started:
                self._dance_auto_started = True
                QTimer.singleShot(0, self._start_sequence)
        elif state is State.COUNTING and self.session.before_after_stage:
            self._status.setText(self._ready_status_text())
        elif state is State.ERROR:
            self._preview.set_message(self._error_text)

    def _planned_poses(self) -> int:
        if self.session.photo_format == "gif":
            return (self.config.gif_poses_rafale if self.session.gif_capture_mode == "burst"
                    else self.config.gif_poses_espacees)
        return self.config.nb_poses if self.session.photo_format == "strip" and self.config.nb_poses >= 2 else 1

    def _fail(self, text: str) -> None:
        CaptureScreen._end_phone_sequence(self)
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("look")
        self._camera_connection_error = False
        self._timer.stop()
        self.nav.capture_display.clear_countdown()
        self._poses = []
        self._original_jpegs = []
        self._preview.overlay.clear()
        self._preview.set_dance_pose(None)
        self._error_text = text
        self._set_state(State.ERROR)

    # ---------- caméra ----------

    def _on_preview(self, image: QImage) -> None:
        if not self._active:
            return
        try:
            if self._state is State.POSE_REVIEW:   # la pose prise reste affichée
                return
            self._preview.set_image(image)
            if self._state is State.STARTING:
                self._set_state(State.READY)
            elif self._state is State.READY:
                self._update_mask_status()
        finally:
            self.nav.camera.preview_consumed()

    def _on_camera_failed(self, message: str) -> None:
        log.error("Caméra en échec : %s", message)
        if (self.nav.camera.uses_smartphone
                and self._state in (State.SAVING, State.POSE_REVIEW)):
            # Native photo delivery and local processing report their own errors.
            # An interrupted framing stream must not discard received poses.
            return
        if self._active:
            self._fail(message)
            self._camera_connection_error = True

    def _on_camera_recovered(self) -> None:
        if (self._active and self._state is State.ERROR
                and self._camera_connection_error):
            self._camera_connection_error = False
            self._error_text = ""
            self._set_state(State.READY)

    # ---------- actions ----------

    def _on_zoom_busy(self, busy: bool) -> None:
        if not self._active:
            return
        frame_ready = not self.session.frame_mode or self._frame_overlay is not None
        self._action.setEnabled(not busy and self._state in (State.READY, State.ERROR) and frame_ready)

    def _on_action(self) -> None:
        if self._zoom_controls.busy:
            return
        if self._state is State.READY:
            self._start_sequence()
        elif self._state is State.ERROR:
            self._begin()   # recharge le décor si besoin, relance la caméra si elle est perdue

    def _start_sequence(self) -> None:
        if not self._active or self._state is not State.READY:
            return
        if self._zoom_controls.busy:
            QTimer.singleShot(100, self._start_sequence)
            return
        self._capture_generation += 1
        self._total = self._planned_poses()
        CaptureScreen._end_phone_sequence(self)
        if (getattr(self.nav.camera, "uses_smartphone", False) is True and self._total > 1
                and self.session.photo_format in ("strip", "gif")):
            self._phone_sequence_id = uuid.uuid4().hex
        self._poses = []
        self._last_development_source = None
        self._development_sources = []
        self._development_effect_sources = []
        if not self.session.before_after_stage:
            active_event = self.nav.events.active_event()
            self.session.event_id = active_event.id if active_event is not None else ""
            self.session.event_started_at = active_event.started_at if active_event is not None else 0.0
        self._start_countdown(self.config.duree_decompte)

    def _start_countdown(self, seconds: int) -> None:
        self._remaining = max(1, seconds)
        self._set_state(State.COUNTING)
        self.nav.sounds.play("countdown")
        if self._total > 1:
            self._status.setText(f"Pose {len(self._poses) + 1}/{self._total}")
        pose_index = len(self._poses)
        if (self.session.challenge_type == "dance"
                and pose_index < len(self.session.dance_pose_ids)):
            self._preview.set_dance_pose(
                self.session.dance_pose_ids[pose_index], pose_index + 1, self._total)
            self.nav.capture_display.set_dance_pose(
                self.session.dance_pose_ids[pose_index], pose_index + 1, self._total)
        else:
            self._preview.set_dance_pose(None)
            self.nav.capture_display.set_dance_pose(None)
        text = countdown_text(self._remaining)
        self._preview.overlay.show_number(text)
        self.nav.capture_display.set_countdown(text)
        if self._remaining <= 9:
            getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("capture" if self._remaining == 1 else str(self._remaining))
        self._timer.start()

    def _tick(self) -> None:
        self._remaining -= 1
        if self._remaining > 0:
            self.nav.sounds.play("countdown")
            text = countdown_text(self._remaining)
            self._preview.overlay.show_number(text)
            self.nav.capture_display.set_countdown(text)
            if self._remaining <= 9:
                getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("capture" if self._remaining == 1 else str(self._remaining))
        else:
            self._timer.stop()
            self.nav.capture_display.clear_countdown()
            self._capture_pose()

    def _grab_final_frame(self, frame: np.ndarray | None = None) -> np.ndarray | None:
        """Image finale de la pose (miroir et décor appliqués) ; None si la prise a échoué (erreur déjà affichée)."""
        if frame is None:
            frame = self.nav.camera.grab_frame()
        if frame is None:
            self._fail(NO_FRAME_ERROR)
            return None
        if self.config.miroir:
            # même inversion que l'aperçu : la photo est exactement ce que l'invité a vu
            frame = cv2.flip(frame, 1)   # avant le décor : le décor n'est jamais inversé
        source_frame = crop_to_portrait(frame) if self.session.photo_orientation == "portrait" else frame
        self._last_development_source = frame.copy()
        if self._renderer is not None:
            try:
                frame = self._renderer.render_photo(frame)
            except Exception:
                log.exception("Échec du détourage de la photo")
                self._fail(PROCESS_ERROR)
                return None
        else:
            frame = source_frame
        self._last_source_frame = source_frame.copy()
        # Le cadre est superposé après le décor, comme dans l'aperçu en direct.
        # Il doit aussi être appliqué lorsque le détourage/décor est actif.
        if self.session.frame_mode and self._frame_overlay is not None:
            try:
                frame = frames.apply_frame(frame, self._frame_overlay)
            except Exception:
                log.exception("Échec de l'incrustation du cadre")
                self._fail(FRAME_ERROR)
                return None
        if self._mask_processor is not None:
            frame = self._mask_processor.apply_photo(self._last_source_frame, frame)
        if self.session.challenge_accessory is not None:
            try:
                if self._accessory_processor is None:
                    self._accessory_processor = accessories.AccessoryRenderer(
                        self.config.dossier_modeles / accessories.POSE_MODEL_FILENAME,
                        self.config.dossier_modeles / accessories.HAND_MODEL_FILENAME,
                        self.session.challenge_accessory,
                        image_is_mirrored=self.config.miroir,
                    )
                frame, _applied = self._accessory_processor.apply_photo(
                    self._last_source_frame, frame)
            except accessories.AccessoryError as exc:
                log.error("Accessoire de défi indisponible : %s", exc)
        return frame

    def _apply_captured_effects(
        self, frame: np.ndarray, source_frame: np.ndarray | None = None,
    ) -> np.ndarray | None:
        source = source_frame if source_frame is not None else self._last_source_frame
        if source is None:
            return None
        if self.session.frame_mode and self._frame_overlay is not None:
            try:
                frame = frames.apply_frame(frame, self._frame_overlay)
            except Exception:
                log.exception("Frame application failed after capture")
                self._fail(FRAME_ERROR)
                return None
        if self._mask_processor is not None:
            frame = self._mask_processor.apply_photo(source, frame)
        if self.session.challenge_accessory is not None:
            try:
                if self._accessory_processor is None:
                    self._accessory_processor = accessories.AccessoryRenderer(
                        self.config.dossier_modeles / accessories.POSE_MODEL_FILENAME,
                        self.config.dossier_modeles / accessories.HAND_MODEL_FILENAME,
                        self.session.challenge_accessory,
                        image_is_mirrored=self.config.miroir,
                    )
                frame, _applied = self._accessory_processor.apply_photo(
                    source, frame)
            except accessories.AccessoryError as exc:
                log.error("Accessoire de défi indisponible : %s", exc)
        return frame

    def _start_photo_development(self) -> None:
        CaptureScreen._end_phone_sequence(self)
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("processing")
        renderer = self._renderer
        self._photo_render_cancel.set()
        self._photo_render_cancel = threading.Event()
        self._photo_render_job_id += 1
        job_id = self._photo_render_job_id
        self._photo_development_started_at = time.monotonic()
        animation_path = self.config.dossier_theme / "visuels" / "Développement en cours.gif"
        if not animation_path.is_file():
            animation_path = (self.config.dossier_themes / "Lola18" / "visuels"
                              / "Développement en cours.gif")
        if animation_path.is_file():
            if self._development_movie is not None:
                self._development_movie.stop()
                self._development_movie.deleteLater()
            self._development_movie = QMovie(str(animation_path))
            if self._development_movie.isValid():
                self._development_animation.setMovie(self._development_movie)
                self._development_view_stack.setCurrentWidget(self._development_animation)
                self._development_movie.start()
                self._status.clear()
            else:
                self._development_movie.deleteLater()
                self._development_movie = None
                self._status.setText("D\u00e9veloppement de la photo en cours\u2026")
        else:
            self._status.setText("D\u00e9veloppement de la photo en cours\u2026")
        self.nav.camera.set_preview_enabled(False)
        matting_path = self.config.dossier_modeles / RVM_MODEL_FILENAME
        if renderer is None or not self._development_sources or not matting_path.is_file():
            if renderer is not None and self._development_sources and not matting_path.is_file():
                log.warning("Modèle RVM absent : images prises conservées sans post-traitement")
            QTimer.singleShot(
                PHOTO_DEVELOPMENT_MINIMUM_MS,
                lambda current=job_id: self._finish_without_photo_render(current),
            )
            return
        count = len(self._development_sources)
        ratio = 0.4 if count == 1 else (0.25 if count <= 8 else 0.1)
        QThreadPool.globalInstance().start(
            _PhotoRenderTask(job_id, renderer, self._development_sources,
                             self._photo_render_signals, matting_path, ratio, self._photo_render_cancel))
        QTimer.singleShot(
            PHOTO_DEVELOPMENT_TIMEOUT_MS,
            lambda current=job_id: self._photo_development_timeout(current),
        )

    def _finish_without_photo_render(self, job_id: int) -> None:
        if job_id != self._photo_render_job_id or not self._active or self._state is not State.SAVING:
            return
        if self._development_movie is not None:
            self._development_movie.stop()
        self._development_view_stack.setCurrentWidget(self._preview)
        self._development_sources.clear()
        self._development_effect_sources.clear()
        self._save_and_finish()

    def _on_photo_rendered(self, job_id: int, frames, error) -> None:
        if job_id != self._photo_render_job_id or not self._active or self._state is not State.SAVING:
            return
        self._photo_render_job_id += 1
        elapsed_ms = (time.monotonic() - self._photo_development_started_at) * 1000
        remaining_ms = PHOTO_DEVELOPMENT_MINIMUM_MS - elapsed_ms
        if remaining_ms > 0:
            QTimer.singleShot(
                round(remaining_ms),
                lambda results=frames, failure=error, generation=self._capture_generation:
                    self._finish_photo_render(results, failure) if generation == self._capture_generation else None,
            )
            return
        self._finish_photo_render(frames, error)

    def _finish_photo_render(self, frames, error) -> None:
        if not self._active or self._state is not State.SAVING:
            return
        if self._development_movie is not None:
            self._development_movie.stop()
        self._development_view_stack.setCurrentWidget(self._preview)
        if (error is not None or not isinstance(frames, list)
                or len(frames) != len(self._poses)
                or len(self._development_effect_sources) != len(self._poses)):
            log.error("D\u00e9tourage final ignor\u00e9 : %s", error)
            self._status.setText("Développement indisponible : photos de la prise conservées.")
            self._development_sources.clear()
            self._development_effect_sources.clear()
            self._save_and_finish()
            return
        developed = []
        for index, (frame, source) in enumerate(zip(frames, self._development_effect_sources)):
            effected = self._apply_captured_effects(frame, source)
            developed.append(effected if effected is not None else self._poses[index])
        self._poses = developed
        self._development_sources.clear()
        self._save_and_finish()

    def _photo_development_timeout(self, job_id: int) -> None:
        if job_id != self._photo_render_job_id or not self._active or self._state is not State.SAVING:
            return
        log.warning("D\u00e9tourage final au-del\u00e0 de %d ms : rendus de prise conserv\u00e9s",
                    PHOTO_DEVELOPMENT_TIMEOUT_MS)
        self._photo_render_cancel.set()
        self._photo_render_job_id += 1
        if self._development_movie is not None:
            self._development_movie.stop()
        self._development_view_stack.setCurrentWidget(self._preview)
        self._status.setText("Développement trop long : photos de la prise conservées.")
        self._development_sources.clear()
        self._development_effect_sources.clear()
        self._save_and_finish()

    def _continue_capture(self, frame: np.ndarray) -> None:
        self._poses.append(frame)
        if len(self._poses) < self._total:
            self.nav.camera.set_preview_enabled(True)
            if self.session.photo_format == "gif" and self.session.gif_capture_mode == "burst":
                self._status.setText(f"Image {len(self._poses)}/{self._total}\u2026")
                generation = self._capture_generation
                QTimer.singleShot(self.config.gif_intervalle_rafale_ms,
                                  lambda: self._capture_burst_frame() if generation == self._capture_generation else None)
            else:
                self._show_pose(frame)
        else:
            self._start_photo_development()

    def _capture_pose(self) -> None:
        self._set_state(State.SAVING)
        self.nav.camera.set_preview_enabled(False)
        self.nav.capture_display.clear_countdown()
        self.nav.sounds.play("shutter")
        self._preview.overlay.clear()
        self._preview.set_dance_pose(None)
        self._preview.overlay.flash()
        if self.nav.camera.uses_smartphone:
            self._native_photo_request_id = uuid.uuid4().hex
            sequence_id = getattr(self, "_phone_sequence_id", None)
            sequence_capture = getattr(self.nav.camera, "request_sequence_photo", None)
            if sequence_id and callable(sequence_capture):
                sequence_capture(self._native_photo_request_id, sequence_id, len(self._poses) + 1 >= self._total)
            else:
                self.nav.camera.request_native_photo(self._native_photo_request_id)
            return
        frame = self._grab_final_frame()
        if frame is None:
            return
        if (self._renderer is not None and self._last_development_source is not None
                and self._last_source_frame is not None):
            self._development_sources.append(self._last_development_source.copy())
            self._development_effect_sources.append(self._last_source_frame.copy())
        self._continue_capture(frame)

    def _on_native_photo_captured(self, request_id: str, frame: np.ndarray, jpeg: bytes) -> None:
        if request_id != self._native_photo_request_id or not self._active or self._state is not State.SAVING:
            return
        self._native_photo_request_id = None
        self._original_jpegs.append(jpeg)
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("processing")
        if self._mask_processor is None and self.session.challenge_accessory is None:
            self._native_photo_job_id += 1
            self._native_photo_cancel.set()
            self._native_photo_cancel = threading.Event()
            QThreadPool.globalInstance().start(_NativePhotoTask(
                self._native_photo_job_id, frame, self.config.miroir,
                self.session.photo_orientation, self._renderer,
                self._frame_overlay if self.session.frame_mode else None, self._native_photo_signals,
                self._native_photo_cancel))
            return
        if self.session.photo_orientation != "portrait":
            frame = crop_to_landscape(frame)
        frame = self._grab_final_frame(frame)
        if frame is None:
            return
        if (self._renderer is not None and self._last_development_source is not None
                and self._last_source_frame is not None):
            self._development_sources.append(self._last_development_source.copy())
            self._development_effect_sources.append(self._last_source_frame.copy())
        self._continue_capture(frame)

    def _on_native_photo_processed(self, job_id: int, result, error) -> None:
        if job_id != self._native_photo_job_id or not self._active or self._state is not State.SAVING:
            return
        if error is not None or result is None:
            self._fail(PROCESS_ERROR)
            return
        frame, development_source, source = result
        self._last_development_source = development_source
        self._last_source_frame = source
        if self._renderer is not None:
            self._development_sources.append(development_source)
            self._development_effect_sources.append(source)
        self._continue_capture(frame)

    def _on_native_photo_failed(self, request_id: str, message: str) -> None:
        if request_id == self._native_photo_request_id and self._active and self._state is State.SAVING:
            self._native_photo_request_id = None
            self._fail(f"La capture sur le smartphone a échoué.\n{message}")

    def _capture_burst_frame(self) -> None:
        if self._active and self._state is State.SAVING:
            self._capture_pose()

    def _show_pose(self, frame: np.ndarray) -> None:
        """Photomaton : la pose qui vient d'être prise reste affichée un instant, puis le décompte reprend."""
        getattr(self.nav.camera, "show_phone_cue", lambda _cue: None)("look")
        self._set_state(State.POSE_REVIEW)
        self._preview.set_image(bgr_to_qimage(shrink(frame, self.config.apercu_largeur)))
        self._status.setText(f"Pose {len(self._poses)}/{self._total} enregistrée ! Change de position…")
        generation = self._capture_generation
        QTimer.singleShot(POSE_REVIEW_MS, lambda: self._next_pose() if generation == self._capture_generation else None)

    def _next_pose(self) -> None:
        if self._active and self._state is State.POSE_REVIEW:
            self._start_countdown(self.config.pm_decompte_entre_poses)

    def _save_and_finish(self) -> None:
        guest = self.session.display_name
        challenge_title = self.session.challenge_title.strip()
        challenge_instruction = self.session.challenge_instruction.strip()
        challenge_reference = self.session.challenge_reference_png
        challenge_colors = self.nav.theme.colors if self.nav.theme else None
        if self.session.challenge_type == "wanted":
            stamp_result = lambda frame: stamp_wanted_poster(
                frame, self.session.wanted_accusation, self.session.wanted_bounty)
        elif self.session.challenge_type == "street_fighter":
            stamp_result = lambda frame: frame
        else:
            stamp_result = lambda frame: stamp_challenge_reference(
                stamp_challenge_title(frame, challenge_title, challenge_instruction, challenge_colors),
                challenge_reference, challenge_colors)
        event_started_at = (datetime.fromtimestamp(self.session.event_started_at)
                            if self.session.event_started_at else None)
        try:
            if self.session.photo_format == "gif":
                if self.session.challenge_type == "dance":
                    dance_frames = [
                        stamp_dance_pose(frame, pose_id, index + 1, len(self._poses))
                        for index, (frame, pose_id) in enumerate(
                            zip(self._poses, self.session.dance_pose_ids))
                    ]
                    gif_frames = [stamp_result(frame) for frame in dance_frames]
                else:
                    gif_frames = [stamp_result(frame) for frame in self._poses]
                path = gif_builder.save_gif(
                    self.config, gif_frames, guest,
                    effect="loop" if self.session.challenge_type == "dance" else self.session.gif_effect,
                    hold_last=False if self.session.challenge_type == "dance" else self.session.gif_hold_last,
                    frame_duration_ms=2000 if self.session.challenge_type == "dance" else None,
                    event_started_at=event_started_at,
                )
                self.session.photos.append(path)
                self.session.photo_source_frame = None
                self.session.photo_style = "original"
                self.session.photo_style_person_only = False
            elif self._total == 1:
                photo = stamp_result(self._poses[0])
                path = storage.save_photo(self.config, photo, guest, event_started_at=event_started_at)
                self.session.photos.append(path)
                self.session.photo_source_frame = (
                    self._development_effect_sources[0].copy()
                    if self._development_effect_sources else self._last_source_frame)
                self.session.photo_style = "original"
                self.session.photo_style_person_only = False
            else:
                style = strip_builder.StripStyle(
                    title=self.config.pm_titre, date_text=datetime.now().strftime("%d/%m/%Y"),
                    background=self.config.pm_couleur_fond, text_color=self.config.pm_couleur_texte)
                strip = strip_builder.build_strip(self._poses, style, self.session.photo_orientation)
                strip = stamp_result(strip)
                path, pose_paths = storage.save_strip(
                    self.config, strip, self._poses, guest, event_started_at=event_started_at)
                self.session.photos.append(path)
                self.session.poses = pose_paths
                self.session.photo_source_frame = None
                self.session.photo_style = "original"
                self.session.photo_style_person_only = False
            storage.save_original_jpegs(path, self._original_jpegs)
            getattr(self.nav.camera, "acknowledge_native_photos", lambda _photos: None)(self._original_jpegs)
        except (OSError, ValueError, cv2.error):
            log.exception("Échec de l'enregistrement de la photo")
            self._fail(SAVE_ERROR)
            return
        self._poses = []
        self._original_jpegs = []
        self._development_effect_sources.clear()
        self._back.hide()
        generation = self._capture_generation
        QTimer.singleShot(FLASH_PAUSE_MS,
                          lambda: self._finish() if generation == self._capture_generation else None)

    def _finish(self) -> None:
        CaptureScreen._end_phone_sequence(self)
        if self._active and self._state is State.SAVING:
            self.nav.go_next()

    def _end_phone_sequence(self) -> None:
        sequence_id = getattr(self, "_phone_sequence_id", None)
        self._phone_sequence_id = None
        if sequence_id:
            getattr(self.nav.camera, "end_native_photo_sequence", lambda _id: None)(sequence_id)
