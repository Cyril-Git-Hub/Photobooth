import io
import os
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage
import cv2
import numpy as np
from app.core.camera import CameraWorker
from app.core.admin_settings import AdminSettingsService
from app.core.video_guestbook import commit_recording, video_crop_rect
from app.core.smartphone_camera import MAX_PHOTO_BYTES, MAX_PREVIEW_FRAME_BYTES, SmartphoneCameraClient
from app.core.smartphone_camera import SmartphoneProtocolError
from app.ui.screens.capture import CaptureScreen, State
from app.ui.screens.guestbook import GuestbookScreen


class MediaResponse(io.BytesIO):
    def __init__(self, body, kind, expected):
        super().__init__(body)
        self.headers = {"Content-Type": kind, "Content-Length": str(expected)}


class PhoneCueTests(unittest.TestCase):
    def test_processing_cue_is_sent_as_an_authenticated_visual_request(self):
        client = SmartphoneCameraClient("http://localhost:8765/?token=test")
        with patch("urllib.request.urlopen") as request:
            client.show_cue("processing")
        self.assertIn("value=processing", request.call_args.args[0].full_url)
        self.assertIn("token=test", request.call_args.args[0].full_url)

    def test_only_latest_cue_is_kept_and_stale_cue_is_dropped(self):
        worker = CameraWorker(SimpleNamespace(camera_source="smartphone", smartphone_preview_url="http://localhost/?token=test"))
        worker._cue_worker_running = True
        with patch("app.core.camera.time.monotonic", return_value=10.0):
            worker.show_phone_cue("3")
            worker.show_phone_cue("2")
        client = Mock()
        with patch("app.core.camera.SmartphoneCameraClient", return_value=client), patch("app.core.camera.time.monotonic", return_value=10.3):
            worker._send_phone_cues()
        client.show_cue.assert_called_once_with("2")
        worker._cue_pending = ("1", 10.0)
        worker._cue_worker_running = True
        with patch("app.core.camera.SmartphoneCameraClient") as factory, patch("app.core.camera.time.monotonic", return_value=11.0):
            worker._send_phone_cues()
        factory.assert_not_called()

    def test_webcam_does_not_send_cues(self):
        worker = CameraWorker(SimpleNamespace(camera_source="webcam", smartphone_preview_url=""))
        with patch("app.core.camera.threading.Thread") as thread:
            worker.show_phone_cue("3")
        thread.assert_not_called()


class PhonePhotoCancellationTests(unittest.TestCase):
    def test_retry_waits_for_abandoned_capture_and_skips_cancelled_request(self):
        worker = CameraWorker(SimpleNamespace(camera_source="smartphone", smartphone_preview_url="http://localhost"))
        started = threading.Event()
        release = threading.Event()
        completed = threading.Event()
        encoded, jpeg = cv2.imencode(".jpg", np.zeros((4, 4, 3), dtype=np.uint8))
        self.assertTrue(encoded)
        calls = []

        def capture():
            calls.append(1)
            if len(calls) == 1:
                started.set()
                if not release.wait(5):
                    raise TimeoutError("capture not released")
            return jpeg.tobytes()

        worker._smartphone_client = SimpleNamespace(capture_photo=capture)
        results = []
        worker.photo_captured.connect(lambda request_id, _frame, _jpeg: (results.append(request_id), completed.set()),
                                      Qt.ConnectionType.DirectConnection)
        worker.request_native_photo("old")
        try:
            self.assertTrue(started.wait(5))
            worker.cancel_native_photo("old")
            worker.request_native_photo("abandoned")
            worker.cancel_native_photo("abandoned")
            worker.request_native_photo("retry")
        finally:
            release.set()
        self.assertTrue(completed.wait(5))
        self.assertEqual(results, ["retry"])
        self.assertEqual(len(calls), 2)


class OwnerCameraStatusTests(unittest.TestCase):
    def test_mobile_photo_options_require_home_and_current_values(self):
        options = {"poses": 4, "betweenPoses": 2, "mirror": True, "liveBackground": True}
        config = SimpleNamespace(nb_poses=4, pm_decompte_entre_poses=2, miroir=True, apercu_incruste=True,
                                 save_capture_options=Mock())
        service = AdminSettingsService(config, event_changes_allowed=lambda: True)
        values = {**options, "poses": 3, "mirror": False}
        service.apply_mobile({"operation": "captureOptions", "values": values, "expected": options})
        config.save_capture_options.assert_called_once_with(3, 2, False, True)
        with self.assertRaisesRegex(ValueError, "changé"):
            service.apply_mobile({"operation": "captureOptions", "values": values,
                                  "expected": {**options, "poses": 5}})
        with self.assertRaises(ValueError):
            service.apply_mobile({"operation": "captureOptions", "values": {**values, "poses": True},
                                  "expected": options})
        service._event_changes_allowed = lambda: False
        with self.assertRaisesRegex(ValueError, "accueil"):
            service.apply_mobile({"operation": "captureOptions", "values": values, "expected": options})

    def test_mobile_camera_selection_preserves_url_and_rejects_stale_changes(self):
        config = SimpleNamespace(camera_source="webcam", smartphone_preview_url="http://phone/?token=secret",
                                 save_camera_settings=Mock())
        service = AdminSettingsService(config, camera_source_reader=lambda: "webcam")
        result = service.apply_mobile({"operation": "cameraSource", "source": "smartphone", "expectedSource": "webcam"})
        self.assertEqual(result.application, "restart")
        config.save_camera_settings.assert_called_once_with("smartphone", "http://phone/?token=secret")
        self.assertEqual(config.camera_source, "smartphone")
        with self.assertRaisesRegex(ValueError, "changé"):
            service.apply_mobile({"operation": "cameraSource", "source": "webcam", "expectedSource": "webcam"})
        with self.assertRaises(ValueError):
            service.apply_mobile({"operation": "cameraSource", "source": {}, "expectedSource": "smartphone"})

    def test_mobile_camera_selection_does_not_change_source_when_url_is_invalid(self):
        config = SimpleNamespace(camera_source="webcam", smartphone_preview_url="",
                                 save_camera_settings=Mock(side_effect=ValueError("invalid")))
        service = AdminSettingsService(config)
        with self.assertRaisesRegex(ValueError, "Configure d'abord"):
            service.apply_mobile({"operation": "cameraSource", "source": "smartphone", "expectedSource": "webcam"})
        self.assertEqual(config.camera_source, "webcam")

    def test_snapshot_reports_selected_runtime_source_without_exposing_url(self):
        config = SimpleNamespace(duree_decompte=3, nb_photos_veille=4, son_active=True,
            son_volume=50, ecran_principal=0, camera_source="smartphone", dossier_sauvegarde=None,
            mode_detourage="ia", smartphone_preview_url="http://private/?token=secret")
        service = AdminSettingsService(config, camera_source_reader=lambda: "webcam")
        with patch.object(service, "_feature_values", return_value={}):
            snapshot = service.snapshot()
        self.assertEqual(snapshot["camera"]["source"], "smartphone")
        self.assertEqual(snapshot["camera"]["activeSource"], "webcam")
        self.assertNotIn("secret", str(snapshot))


class VideoOrientationTests(unittest.TestCase):
    def test_video_commit_writes_owner_and_moves_the_video(self):
        with tempfile.TemporaryDirectory() as folder:
            pending, destination = Path(folder) / "pending.mp4", Path(folder) / "final.mp4"
            pending.write_bytes(b"video")
            commit_recording(pending, destination, "Alice")
            self.assertFalse(pending.exists())
            self.assertEqual(destination.read_bytes(), b"video")
            self.assertTrue(destination.with_suffix(".json").is_file())

    def test_video_commit_keeps_pending_if_owner_record_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            pending, destination = Path(folder) / "pending.mp4", Path(folder) / "final.mp4"
            pending.write_bytes(b"video")
            with patch("app.core.video_guestbook.save_recording_owner", side_effect=OSError("disk")):
                with self.assertRaises(OSError):
                    commit_recording(pending, destination, "Alice")
            self.assertEqual(pending.read_bytes(), b"video")
            self.assertFalse(destination.exists())

    def test_video_commit_keeps_pending_if_final_rename_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            pending, destination = Path(folder) / "pending.mp4", Path(folder) / "final.mp4"
            pending.write_bytes(b"video")
            original_replace = Path.replace
            def failing_replace(path, target):
                if path == pending:
                    raise OSError("disk")
                return original_replace(path, target)
            with patch.object(Path, "replace", failing_replace):
                with self.assertRaises(OSError):
                    commit_recording(pending, destination, "Alice")
            self.assertEqual(pending.read_bytes(), b"video")
            self.assertFalse(destination.with_suffix(".json").exists())

    def test_centered_crops_have_expected_format_and_even_dimensions(self):
        for source_width, source_height in ((1920, 1080), (1080, 1920), (641, 481)):
            for orientation in ("portrait", "landscape"):
                x, y, width, height = video_crop_rect(source_width, source_height, orientation)
                self.assertEqual(width % 2, 0)
                self.assertEqual(height % 2, 0)
                self.assertLessEqual(x + width, source_width)
                self.assertLessEqual(y + height, source_height)
                self.assertLessEqual(abs(x - (source_width - x - width)), 1)
                self.assertLessEqual(abs(y - (source_height - y - height)), 1)
                self.assertAlmostEqual(width / height, 9 / 16 if orientation == "portrait" else 16 / 9, delta=0.01)

class GuestbookPhoneCountdownTests(unittest.TestCase):
    def test_video_processing_starts_before_transfer_and_cancel_clears_it(self):
        for cancelled, cue in ((False, "processing"), (True, "idle")):
            screen = SimpleNamespace(
                nav=SimpleNamespace(camera=Mock()), _smartphone_video_cancelled=cancelled,
                _timer=Mock(), _timer_label=Mock(), _stop=Mock(), _back=object(),
                _show_actions=Mock(), _message=Mock(), _pending_video=Path("pending.mp4"))
            GuestbookScreen._stop_smartphone_video(screen)
            screen.nav.camera.show_phone_cue.assert_called_once_with(cue)
            screen.nav.camera.request_native_video_stop.assert_called_once_with(screen._pending_video)

    def test_cancel_countdown_returns_to_framing_without_starting_video(self):
        screen = SimpleNamespace(_countdown_timer=Mock(), _countdown_label=Mock(),
                                 _format_selector=Mock(), _message=Mock(), _show_actions=Mock(),
                                 _record=object(), nav=SimpleNamespace(camera=Mock(), capture_display=Mock()))
        screen._countdown_timer.isActive.return_value = True
        GuestbookScreen._cancel_action(screen)
        screen._countdown_timer.stop.assert_called_once()
        screen._countdown_label.hide.assert_called_once()
        screen._format_selector.show.assert_called_once()
        screen._show_actions.assert_called_once_with(screen._record)
        screen.nav.camera.show_phone_cue.assert_called_once_with("look")
        screen.nav.camera.request_native_video_start.assert_not_called()

    def test_phone_shows_smile_instead_of_one(self):
        screen = SimpleNamespace(
            _countdown_remaining=3,
            _countdown_label=Mock(),
            _countdown_timer=Mock(),
            _set_countdown_text=Mock(),
            _start_recording=Mock(),
            nav=SimpleNamespace(camera=Mock(), capture_display=Mock()),
        )
        GuestbookScreen._countdown_tick(screen)
        GuestbookScreen._countdown_tick(screen)
        GuestbookScreen._countdown_tick(screen)
        self.assertEqual([call.args[0] for call in screen.nav.camera.show_phone_cue.call_args_list], ["2", "capture"])
        self.assertEqual([call.args[0] for call in screen._set_countdown_text.call_args_list], [2, 1])
        self.assertEqual([call.args[0] for call in screen.nav.capture_display.set_countdown.call_args_list], ["2", "Souriez !"])
        screen._start_recording.assert_called_once()


class SmartphoneTransferTests(unittest.TestCase):
    def setUp(self):
        self.client = SmartphoneCameraClient("http://localhost:8765/?token=test")
        self.client._session_id = "test-session"

    def test_photo_retries_same_id_and_next_pose_uses_new_id(self):
        jpeg = b'\xff\xd8example\xff\xd9'
        responses = [MediaResponse(jpeg[:4], "image/jpeg", len(jpeg)),
                     MediaResponse(jpeg, "image/jpeg", len(jpeg)),
                     MediaResponse(jpeg, "image/jpeg", len(jpeg))]
        with patch("urllib.request.urlopen", side_effect=responses) as request, patch("time.sleep"):
            self.assertEqual(self.client.capture_photo(), jpeg)
            self.assertEqual(self.client.capture_photo(), jpeg)
        urls = [call.args[0].full_url for call in request.call_args_list]
        self.assertEqual(urls[0], urls[1])
        self.assertNotEqual(urls[1], urls[2])

    def test_oversized_photo_is_rejected_before_body_is_read(self):
        response = MediaResponse(b"", "image/jpeg", MAX_PHOTO_BYTES + 1)
        response.read = Mock(side_effect=AssertionError("body must not be read"))
        with patch("urllib.request.urlopen", return_value=response):
            with self.assertRaisesRegex(ValueError, "volumineuse"):
                self.client.capture_photo()
        response.read.assert_not_called()

    def test_oversized_preview_frame_is_rejected_before_body_is_read(self):
        body = f"--frame\r\nContent-Length: {MAX_PREVIEW_FRAME_BYTES + 1}\r\n\r\n".encode()
        response = MediaResponse(body, "multipart/x-mixed-replace; boundary=frame", len(body))
        response.read = Mock(side_effect=AssertionError("body must not be read"))
        with patch("urllib.request.urlopen", return_value=response):
            with self.assertRaises(SmartphoneProtocolError):
                next(self.client.preview_frames(lambda: True))
        response.read.assert_not_called()

    def test_video_transfer_never_reads_beyond_declared_length(self):
        mp4 = b"\x00\x00\x00\x18ftyp" + b"x" * 2048
        response = MediaResponse(mp4 + b"unexpected trailing bytes", "video/mp4", len(mp4))
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / "video.mp4"
            with patch("urllib.request.urlopen", return_value=response):
                self.client.stop_video(destination)
            self.assertEqual(destination.read_bytes(), mp4)

    def test_video_retries_complete_file(self):
        mp4 = b'\x00\x00\x00\x18ftyp' + b'x' * 2048
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / "video.mp4"
            responses = [MediaResponse(mp4[:100], "video/mp4", len(mp4)),
                         MediaResponse(mp4, "video/mp4", len(mp4))]
            with patch("urllib.request.urlopen", side_effect=responses), patch("time.sleep"):
                self.client.stop_video(destination)
            self.assertEqual(destination.read_bytes(), mp4)
            self.assertFalse(destination.with_suffix(".mp4.tmp").exists())

    def test_failed_video_preserves_destination_and_cleans_temporary(self):
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / "video.mp4"
            destination.write_bytes(b"previous recording")
            responses = [MediaResponse(b'\x00\x00\x00\x18ftyp' + b'x' * 100, "video/mp4", 5000)
                         for _ in range(3)]
            with patch("urllib.request.urlopen", side_effect=responses) as request, patch("time.sleep"):
                with self.assertRaises(ConnectionError):
                    self.client.stop_video(destination)
            self.assertEqual(request.call_count, 3)
            self.assertEqual(destination.read_bytes(), b"previous recording")
            self.assertFalse(destination.with_suffix(".mp4.tmp").exists())

    def test_camera_gateway_timeout_retries_the_same_photo_id(self):
        jpeg = b'\xff\xd8example\xff\xd9'
        error = urllib.error.HTTPError("http://localhost/capture", 504, "Timeout", {}, None)
        with patch("urllib.request.urlopen", side_effect=[error, MediaResponse(jpeg, "image/jpeg", len(jpeg))]) as request, patch("time.sleep"):
            self.assertEqual(self.client.capture_photo(), jpeg)
        self.assertEqual(request.call_args_list[0].args[0].full_url,
                         request.call_args_list[1].args[0].full_url)

    def test_local_disk_error_does_not_repeat_network_transfer(self):
        mp4 = b'\x00\x00\x00\x18ftyp' + b'x' * 2048
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / "video.mp4"
            destination.write_bytes(b"previous")
            with patch("urllib.request.urlopen", return_value=MediaResponse(mp4, "video/mp4", len(mp4))) as request, patch.object(Path, "open", side_effect=OSError("disk full")):
                with self.assertRaisesRegex(OSError, "disk full"):
                    self.client.stop_video(destination)
            request.assert_called_once()
            self.assertEqual(destination.read_bytes(), b"previous")
            self.assertFalse(destination.with_suffix(".mp4.tmp").exists())

    def test_photo_retry_stays_bound_to_original_session(self):
        jpeg = b'\xff\xd8example\xff\xd9'
        requests = []

        def respond(request, **kwargs):
            requests.append(request)
            if len(requests) == 1:
                self.client._session_id = "new-session"
                raise ConnectionError("phone restarted")
            return MediaResponse(jpeg, "image/jpeg", len(jpeg))

        with patch("urllib.request.urlopen", side_effect=respond), patch("time.sleep"):
            self.client.capture_photo()
        self.assertEqual([dict(request.header_items())["X-camera-session"] for request in requests],
                         ["test-session", "test-session"])

    def test_session_conflict_fails_without_new_capture_attempt(self):
        error = urllib.error.HTTPError("http://localhost/capture", 409, "Conflict", {}, None)
        with patch("urllib.request.urlopen", side_effect=error) as request, patch("time.sleep") as sleep:
            with self.assertRaisesRegex(RuntimeError, "redémarré"):
                self.client.capture_photo()
        request.assert_called_once()
        sleep.assert_not_called()

    def test_video_stop_keeps_recording_session_after_preview_reconnects(self):
        with patch("urllib.request.urlopen", return_value=MediaResponse(b'{"recording":true}', "application/json", 18)):
            self.client.start_video()
        self.client._session_id = "new-session"
        with tempfile.TemporaryDirectory() as folder:
            error = urllib.error.HTTPError("http://localhost/video/stop", 409, "Conflict", {}, None)
            with patch("urllib.request.urlopen", side_effect=error) as request:
                with self.assertRaisesRegex(RuntimeError, "redémarré"):
                    self.client.stop_video(Path(folder) / "video.mp4")
            self.assertEqual(dict(request.call_args.args[0].header_items())["X-camera-session"], "test-session")

    def test_first_capture_obtains_session_before_sending_command(self):
        self.client._session_id = None
        jpeg = b'\xff\xd8example\xff\xd9'
        status = b'{"ready":true,"sessionId":"discovered-session"}'
        with patch("urllib.request.urlopen", side_effect=[MediaResponse(status, "application/json", len(status)),
                                                         MediaResponse(jpeg, "image/jpeg", len(jpeg))]) as request:
            self.assertEqual(self.client.capture_photo(), jpeg)
        calls = request.call_args_list
        self.assertIn("/status?", calls[0].args[0].full_url)
        self.assertEqual(dict(calls[1].args[0].header_items())["X-camera-session"], "discovered-session")


class SmartphoneScreenReliabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_preview_loss_preserves_native_photo_and_pose_review(self):
        for state in (State.SAVING, State.POSE_REVIEW):
            screen = SimpleNamespace(nav=SimpleNamespace(camera=SimpleNamespace(uses_smartphone=True)),
                                     _active=True, _state=state, _fail=Mock())
            CaptureScreen._on_camera_failed(screen, "offline")
            screen._fail.assert_not_called()

    def test_preview_loss_still_reports_error_before_capture(self):
        screen = SimpleNamespace(nav=SimpleNamespace(camera=SimpleNamespace(uses_smartphone=True)),
                                 _active=True, _state=State.READY, _fail=Mock())
        CaptureScreen._on_camera_failed(screen, "offline")
        screen._fail.assert_called_once_with("offline")

    def test_recovery_does_not_clear_photo_processing_error(self):
        screen = SimpleNamespace(_active=True, _state=State.ERROR,
                                 _camera_connection_error=False, _set_state=Mock())
        CaptureScreen._on_camera_recovered(screen)
        screen._set_state.assert_not_called()

    def test_recovery_restores_ready_after_connection_error(self):
        screen = SimpleNamespace(_active=True, _state=State.ERROR,
                                 _camera_connection_error=True, _set_state=Mock())
        CaptureScreen._on_camera_recovered(screen)
        screen._set_state.assert_called_once_with(State.READY)
        self.assertFalse(screen._camera_connection_error)

    def test_guestbook_theme_reload_preserves_layout(self):
        camera = SimpleNamespace(**{name: Mock() for name in (
            "preview_ready", "failed", "recovered", "video_started", "video_finished", "video_failed")})
        screen = GuestbookScreen(SimpleNamespace(camera=camera, theme=None))
        self.addCleanup(screen.deleteLater)
        original_layout = screen.layout()
        self.assertIsNotNone(original_layout)
        original_count = original_layout.count()
        theme = SimpleNamespace(guestbook_title="Title", guestbook_invitation_title="Invitation",
                                guestbook_invitation="Text", colors={})
        screen.apply_theme(theme)
        screen.apply_theme(theme)
        self.assertIs(screen.layout(), original_layout)
        self.assertEqual(original_layout.count(), original_count)

    def test_guestbook_controls_survive_repeated_state_changes(self):
        camera = SimpleNamespace(**{name: Mock() for name in (
            "preview_ready", "failed", "recovered", "video_started", "video_finished", "video_failed")})
        screen = GuestbookScreen(SimpleNamespace(camera=camera, theme=None))
        self.addCleanup(screen.deleteLater)
        for _ in range(10):
            for buttons in ((screen._record,), (screen._stop, screen._cancel),
                            (screen._validate_video, screen._retry_video, screen._cancel)):
                screen._show_saved_video_actions = False
                screen._show_actions(*buttons)
                for button in buttons:
                    self.assertFalse(button.isHidden())
                    self.assertGreaterEqual(screen._actions.indexOf(button), 0)
            screen._show_saved_video_actions = True
            screen._show_actions(screen._view_existing, screen._replace_existing,
                                 screen._delete_existing, screen._done)
            screen._show_saved_video_actions = False
            screen._show_actions(screen._back_saved_video)
            self.assertEqual(screen._actions.count(), 1)
            self.assertIs(screen._actions.itemAt(0).widget(), screen._back_saved_video)

        screen._show_actions()
        self.assertEqual(screen._actions.count(), 0)
        screen._show_actions(screen._view_existing, screen._done)
        self.assertTrue(screen._back.isHidden())
        self.assertFalse(screen._done.isHidden())

    def test_slow_preview_effect_does_not_stop_reading_phone_stream(self):
        worker = CameraWorker(SimpleNamespace(camera_source="smartphone", smartphone_preview_url="http://localhost/?token=test"))
        worker._running = True
        worker.set_preview_enabled(True)
        entered, release, second_read = threading.Event(), threading.Event(), threading.Event()
        _, first = cv2.imencode(".jpg", np.zeros((8, 8, 3), dtype=np.uint8))
        _, second = cv2.imencode(".jpg", np.full((8, 8, 3), 200, dtype=np.uint8))

        def render(frame):
            entered.set()
            release.wait(3)
            return QImage()

        def stream(_running):
            yield first.tobytes()
            if not entered.wait(3):
                return
            yield second.tobytes()
            second_read.set()
            release.wait(3)
            worker._running = False

        worker._make_preview = render
        client = SimpleNamespace(preview_frames=stream)
        with patch("app.core.camera.SmartphoneCameraClient", return_value=client):
            thread = threading.Thread(target=worker._run_smartphone)
            thread.start()
            try:
                self.assertTrue(second_read.wait(3))
                self.assertGreater(worker.grab_frame().mean(), 150)
            finally:
                release.set()
                thread.join(5)
        self.assertFalse(thread.is_alive())

    def test_reconnection_signal_has_a_frame_available(self):
        worker = CameraWorker(SimpleNamespace(camera_source="smartphone", smartphone_preview_url=
                                              "http://localhost:8765/?token=test"))
        worker._running = True
        _, jpeg = cv2.imencode(".jpg", np.zeros((8, 8, 3), dtype=np.uint8))
        recovered_frames = []
        worker.recovered.connect(lambda: recovered_frames.append(worker.has_frame()),
                                 Qt.ConnectionType.DirectConnection)

        def stream():
            yield jpeg.tobytes()
            worker._running = False

        client = Mock()
        client.preview_frames.side_effect = [ConnectionError("offline") for _ in range(3)] + [stream()]
        with patch("app.core.camera.SmartphoneCameraClient", return_value=client), patch.object(worker, "msleep"):
            worker._run_smartphone()
        self.assertEqual(recovered_frames, [True])

    def test_revoked_access_stops_retries_and_reports_error(self):
        worker = CameraWorker(SimpleNamespace(camera_source="smartphone", smartphone_preview_url=
                                              "http://localhost:8765/?token=test"))
        worker._running = True
        errors = []
        worker.failed.connect(errors.append, Qt.ConnectionType.DirectConnection)
        client = Mock()
        client.preview_frames.side_effect = PermissionError("Update camera URL")
        with patch("app.core.camera.SmartphoneCameraClient", return_value=client), patch.object(worker, "msleep") as sleep:
            worker._run_smartphone()
        self.assertFalse(worker._running)
        self.assertEqual(errors, ["Update camera URL"])
        client.preview_frames.assert_called_once()
        sleep.assert_not_called()

    def test_source_and_url_stay_fixed_until_next_launch(self):
        config = SimpleNamespace(camera_source="smartphone", smartphone_preview_url=
                                 "http://localhost:8765/?token=original")
        worker = CameraWorker(config)
        config.camera_source = "webcam"
        config.smartphone_preview_url = "http://localhost:8765/?token=new"
        self.assertTrue(worker.uses_smartphone)
        self.assertEqual(worker._smartphone_url, "http://localhost:8765/?token=original")
        self.assertFalse(CameraWorker(config).uses_smartphone)

    def test_leaving_guestbook_cancels_native_recording_or_transfer(self):
        for active in (True, False):
            screen = SimpleNamespace(
                nav=SimpleNamespace(camera=Mock(uses_smartphone=True), capture_display=Mock()),
                _timer=Mock(), _countdown_timer=Mock(), _stop_video_preview=Mock(),
                _recorder=None, _pending_video=Path("pending.mp4"), _showing_video_review=False,
                _smartphone_video_active=active, _smartphone_video_cancelled=False,
                _stop_smartphone_video=Mock())
            GuestbookScreen.on_leave(screen)
            self.assertTrue(screen._smartphone_video_cancelled)
            self.assertEqual(screen._stop_smartphone_video.call_count, int(active))

    def test_late_cancelled_video_is_discarded_without_starting_review(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "cancelled.mp4"
            video.write_bytes(b"video")
            screen = SimpleNamespace(_smartphone_video_cancelled=True,
                                     _recording_cancelled=Mock(), _recording_completed=Mock())
            GuestbookScreen._on_smartphone_video_finished(screen, str(video))
            self.assertFalse(video.exists())
            screen._recording_cancelled.assert_called_once()
            screen._recording_completed.assert_not_called()

    def test_new_video_is_blocked_while_previous_transfer_finishes(self):
        screen = SimpleNamespace(nav=SimpleNamespace(camera=SimpleNamespace(uses_smartphone=True)),
                                 _pending_video=Path("pending.mp4"), _showing_video_review=False,
                                 _message=Mock(), _show_actions=Mock(), _back=object(), _recorder=None)
        GuestbookScreen._accept(screen)
        screen._show_actions.assert_called_once_with(screen._back)

    def test_late_webcam_completion_does_not_change_other_screen(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "pending.mp4"
            path.write_bytes(b"video")
            recorder = object()
            screen = SimpleNamespace(_recorder=recorder, _webcam_departed=True, nav=SimpleNamespace(current_name="home"),
                                     _recording_cancelled=Mock(), _recording_completed=Mock())
            GuestbookScreen._on_webcam_completed(screen, recorder, str(path))
            self.assertFalse(path.exists())
            screen._recording_completed.assert_not_called()
            screen._recording_cancelled.assert_called_once()

    def test_old_webcam_completion_does_not_change_new_recording(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.mp4"
            path.write_bytes(b"video")
            screen = SimpleNamespace(_recorder=object(), _recording_cancelled=Mock(), _recording_completed=Mock())
            GuestbookScreen._on_webcam_completed(screen, object(), str(path))
            self.assertFalse(path.exists())
            screen._recording_cancelled.assert_not_called()
            screen._recording_completed.assert_not_called()

    def test_webcam_guestbook_records_selected_crop(self):
        frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
        camera = Mock()
        camera.grab_frame.return_value = frame
        for orientation in ("portrait", "landscape"):
            screen = SimpleNamespace(nav=SimpleNamespace(camera=camera), config=SimpleNamespace(miroir=False),
                                     _video_orientation=orientation)
            result = GuestbookScreen._grab_recording_frame(screen)
            height, width = result.shape[:2]
            self.assertAlmostEqual(width / height, 9 / 16 if orientation == "portrait" else 16 / 9, delta=0.01)

    def test_guestbook_defaults_to_portrait_and_allows_landscape(self):
        nav = SimpleNamespace(camera=Mock(uses_smartphone=True), theme=None,
                              current_name="guestbook", capture_display=Mock())
        screen = GuestbookScreen(nav)
        self.addCleanup(screen.deleteLater)
        self.assertEqual(screen._video_orientation, "portrait")
        self.assertTrue(screen._portrait_choice.isChecked())
        screen._landscape_choice.setChecked(True)
        self.assertEqual(screen._video_orientation, "landscape")
        self.assertFalse(screen._portrait_choice.isChecked())

    def test_guestbook_late_start_and_delivery_do_not_reopen_departed_screen(self):
        for already_started in (False, True):
            with self.subTest(already_started=already_started), tempfile.TemporaryDirectory() as folder:
                camera = Mock(uses_smartphone=True)
                nav = SimpleNamespace(camera=camera, theme=None, current_name="guestbook",
                                      capture_display=Mock())
                screen = GuestbookScreen(nav)
                self.addCleanup(screen.deleteLater)
                pending = Path(folder) / "pending.mp4"
                screen._pending_video = pending
                screen._pending_folder = Path(folder)
                screen._smartphone_video_active = already_started
                screen._smartphone_video_pending = not already_started
                screen._recording_completed = Mock()
                screen.on_leave()
                nav.current_name = "home"
                if not already_started:
                    screen._on_smartphone_video_started()
                camera.request_native_video_stop.assert_called_once_with(pending)
                pending.write_bytes(b"video")
                screen._on_smartphone_video_finished(str(pending))
                self.assertFalse(pending.exists())
                self.assertIsNone(screen._pending_video)
                self.assertFalse(screen._smartphone_video_pending)
                self.assertFalse(screen._smartphone_video_active)
                screen._recording_completed.assert_not_called()

    def test_wrong_server_stops_preview_retries(self):
        worker = CameraWorker(SimpleNamespace(camera_source="smartphone", smartphone_preview_url=
                                              "http://localhost:8765/?token=test"))
        worker._running = True
        client = Mock()
        client.preview_frames.side_effect = SmartphoneProtocolError("Wrong server")
        with patch("app.core.camera.SmartphoneCameraClient", return_value=client), patch.object(worker, "msleep") as sleep:
            worker._run_smartphone()
        self.assertFalse(worker._running)
        client.preview_frames.assert_called_once()
        sleep.assert_not_called()
