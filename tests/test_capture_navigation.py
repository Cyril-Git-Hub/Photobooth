import os
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFont, QFontMetrics

from app.session import Session
from app.ui.screens.capture import CaptureScreen, State, _PhotoRenderTask
from app.ui.widgets.countdown_overlay import fit_countdown_font
import numpy as np
from pathlib import Path


class CaptureNavigationTests(unittest.TestCase):
    def test_phone_shows_processing_through_development(self):
        screen = SimpleNamespace(
            nav=SimpleNamespace(camera=Mock()), _renderer=None,
            _photo_render_cancel=threading.Event(), _photo_render_job_id=0,
            _development_sources=[], _status=Mock(),
            config=SimpleNamespace(dossier_theme=Path("missing-theme"),
                                   dossier_themes=Path("missing-themes"), dossier_modeles=Path("missing-models")))
        with patch("app.ui.screens.capture.QTimer.singleShot"):
            CaptureScreen._start_photo_development(screen)
        screen.nav.camera.show_phone_cue.assert_called_once_with("processing")
        screen.nav.camera.set_preview_enabled.assert_called_once_with(False)

    def test_smile_message_fits_a_narrow_preview(self):
        font = QFont()
        font.setBold(True)
        font.setPixelSize(150)
        fitted = fit_countdown_font(font, "Souriez !", 320)
        self.assertLessEqual(QFontMetrics(fitted).horizontalAdvance("Souriez !"), 300)

    def test_cancelled_development_skips_compositing_and_later_poses(self):
        cancelled = threading.Event()
        matting = Mock()
        matting.segment.side_effect = lambda frame: (cancelled.set(), np.ones(frame.shape[:2]))[1]
        renderer, signals = Mock(), Mock()
        task = _PhotoRenderTask(1, renderer, [np.zeros((4, 4, 3), dtype=np.uint8)] * 2,
                                signals, Path("model.onnx"), 0.4, cancelled)
        with patch("app.ui.screens.capture.RvmMattingSegmenter", return_value=matting):
            task.run()
        matting.segment.assert_called_once()
        matting.close.assert_called_once()
        renderer.render_photo.assert_not_called()
        signals.finished.emit.assert_not_called()

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    @staticmethod
    def make_capture_stub(challenge_type):
        screen = SimpleNamespace(
            session=SimpleNamespace(
                challenge_type=challenge_type,
                photo_format="gif",
                frame_mode=False,
                before_after_stage="",
            ),
            _planned_poses=lambda: 5,
            _state=State.READY,
            _back=Mock(),
            _frame_option=Mock(),
            _mask_option=Mock(),
            _frame_panel=Mock(),
            _mask_panel=Mock(),
            _body_mask_option=Mock(),
            _zoom_controls=Mock(busy=False),
            _controls_before_busy=None,
            _frame_buttons={},
            _mask_buttons={},
            _action=Mock(),
            _status=Mock(),
            _preview=Mock(),
        )
        screen._restore_capture_controls = lambda: CaptureScreen._restore_capture_controls(screen)
        return screen

    def test_just_dance_cancel_button_stays_enabled_during_countdown(self):
        screen = self.make_capture_stub("dance")

        CaptureScreen._set_state(screen, State.COUNTING)

        screen._back.setEnabled.assert_called_once_with(True)
        screen._back.setText.assert_called_once_with("Annuler le défi")
        screen._back.hide.assert_not_called()
        screen._action.setVisible.assert_called_with(False)

    def test_regular_gif_can_be_cancelled_during_countdown(self):
        screen = self.make_capture_stub("photo")

        CaptureScreen._set_state(screen, State.COUNTING)

        screen._back.setEnabled.assert_called_once_with(True)
        screen._back.setText.assert_called_once_with("Annuler la prise")
        screen._back.hide.assert_not_called()
        screen._action.setVisible.assert_called_with(False)

    def test_controls_hide_during_capture_and_return_after_error(self):
        screen = self.make_capture_stub("photo")
        for control in (screen._back, screen._action, screen._frame_option,
                        screen._mask_option, screen._frame_panel, screen._mask_panel,
                        screen._body_mask_option, screen._zoom_controls):
            control.isHidden.return_value = False
        screen._error_text = "erreur"

        CaptureScreen._set_state(screen, State.COUNTING)
        CaptureScreen._set_state(screen, State.SAVING)
        screen._back.hide.assert_not_called()
        screen._frame_option.hide.assert_called_once()
        screen._zoom_controls.hide.assert_called_once()

        CaptureScreen._set_state(screen, State.ERROR)
        screen._frame_option.setVisible.assert_called_with(True)
        screen._zoom_controls.setVisible.assert_called_with(True)
        screen._action.setVisible.assert_called_with(True)

    def test_cancel_during_development_discards_pending_results_and_returns_to_framing(self):
        screen = SimpleNamespace(
            _capture_generation=4, _native_photo_job_id=8, _photo_render_job_id=3,
            _photo_render_cancel=Mock(),
            _native_photo_cancel=Mock(),
            _native_photo_request_id="old", _timer=Mock(), _preview=Mock(),
            _development_movie=Mock(), _development_view_stack=Mock(),
            _poses=[object()], _original_jpegs=[b"jpeg"], _development_sources=[object()],
            _development_effect_sources=[object()], _last_source_frame=object(),
            _last_development_source=object(), _set_state=Mock(),
            nav=SimpleNamespace(camera=Mock(), capture_display=Mock()),
        )
        screen.nav.camera.has_frame.return_value = True
        CaptureScreen._cancel_capture(screen)
        self.assertEqual(screen._capture_generation, 5)
        self.assertEqual(screen._native_photo_job_id, 9)
        self.assertEqual(screen._photo_render_job_id, 4)
        self.assertIsNone(screen._native_photo_request_id)
        self.assertEqual(screen._poses, [])
        self.assertEqual(screen._original_jpegs, [])
        screen._set_state.assert_called_once_with(State.READY)
        screen.nav.camera.set_preview_enabled.assert_called_once_with(True)

    def test_late_phone_result_cannot_enter_new_capture(self):
        screen = SimpleNamespace(_native_photo_request_id="new", _active=True, _state=State.SAVING,
                                 _original_jpegs=[])
        CaptureScreen._on_native_photo_captured(screen, "old", None, b"jpeg")
        self.assertEqual(screen._original_jpegs, [])

    def test_photo_phone_countdown_replaces_one_with_smile(self):
        screen = SimpleNamespace(
            _remaining=3,
            _timer=Mock(),
            _preview=Mock(),
            _capture_pose=Mock(),
            nav=SimpleNamespace(camera=Mock(), capture_display=Mock(), sounds=Mock()),
        )
        CaptureScreen._tick(screen)
        CaptureScreen._tick(screen)
        CaptureScreen._tick(screen)
        self.assertEqual([call.args[0] for call in screen.nav.camera.show_phone_cue.call_args_list], ["2", "capture"])
        self.assertEqual([call.args[0] for call in screen._preview.overlay.show_number.call_args_list], ["2", "Souriez !"])
        self.assertEqual([call.args[0] for call in screen.nav.capture_display.set_countdown.call_args_list], ["2", "Souriez !"])
        screen._capture_pose.assert_called_once()

    def test_cancelled_capture_does_not_restart_sequence_from_queued_callback(self):
        screen = self.make_capture_stub("dance")
        screen._active = False
        screen._planned_poses = Mock()

        CaptureScreen._start_sequence(screen)

        screen._planned_poses.assert_not_called()

    def test_single_photo_challenges_can_offer_frames_but_dance_cannot(self):
        for challenge_type, photo_format, expected in (
            ("photo", "single", True),
            ("guest_wheel", "single", True),
            ("dance", "gif", False),
        ):
            with self.subTest(challenge_type=challenge_type):
                nav = SimpleNamespace(
                    session=Session(
                        challenge_id="challenge",
                        challenge_type=challenge_type,
                        photo_format=photo_format,
                    ),
                    config=SimpleNamespace(),
                    camera=Mock(),
                )
                screen = CaptureScreen(nav)
                self.addCleanup(screen.close)
                screen._prepare_mask_gallery = Mock()
                screen._update_preview_processor = Mock()

                self.assertTrue(CaptureScreen._prepare_scene(screen))

                self.assertEqual(not screen._frame_option.isHidden(), expected)


if __name__ == "__main__":
    unittest.main()
