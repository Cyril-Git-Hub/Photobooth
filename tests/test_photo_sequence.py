import io
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.core.smartphone_camera import SmartphoneCameraClient
from app.ui.screens.capture import CaptureScreen


class Response(io.BytesIO):
    def __init__(self, data=b"\xff\xd8example\xff\xd9"):
        super().__init__(data)
        self.headers = {"Content-Type": "image/jpeg", "Content-Length": str(len(data))}


class PhotoSequenceTests(unittest.TestCase):
    def client(self, supported=True):
        client = SmartphoneCameraClient("http://localhost:8765/?token=test")
        client._session_id = "first-session"
        client._supports_photo_sequences = supported
        return client

    def test_retry_preserves_sequence_request_and_first_session(self):
        client = self.client()
        sequence = "a" * 32
        first = Response(b"\xff\xd8")
        first.headers["Content-Length"] = "12"
        with patch("urllib.request.urlopen", side_effect=[first, Response(), Response()]) as opened, patch("time.sleep"):
            client.capture_sequence_photo(sequence)
            client._session_id = "new-session"
            client.capture_sequence_photo(sequence, last=True)
        requests = [call.args[0] for call in opened.call_args_list]
        self.assertEqual(requests[0].full_url, requests[1].full_url)
        for request in requests:
            self.assertEqual(request.get_header("X-camera-session"), "first-session")
            self.assertEqual(parse_qs(urlsplit(request.full_url).query)["sequence_id"], [sequence])
        self.assertEqual(parse_qs(urlsplit(requests[-1].full_url).query)["sequence_last"], ["1"])

    def test_older_android_gets_an_ordinary_photo(self):
        client = self.client(False)
        with patch("urllib.request.urlopen", return_value=Response()) as opened:
            client.capture_sequence_photo("a" * 32, last=True)
            client.end_photo_sequence("a" * 32)
        self.assertEqual(opened.call_count, 1)
        self.assertNotIn("sequence_id", opened.call_args.args[0].full_url)

    def test_release_uses_sequence_session_and_discards_local_context(self):
        client = self.client()
        sequence = "b" * 32
        with patch("urllib.request.urlopen", return_value=Response()):
            client.capture_sequence_photo(sequence)
        client._session_id = "later-session"
        with patch("urllib.request.urlopen", return_value=Response(b"OK")) as opened:
            client.end_photo_sequence(sequence)
        request = opened.call_args.args[0]
        self.assertEqual(request.get_header("X-camera-session"), "first-session")
        self.assertIn("/photo-sequence/end?", request.full_url)
        self.assertNotIn(sequence, client._photo_sequence_sessions)

    def test_invalid_sequence_never_sends_a_request(self):
        client = self.client()
        with patch("urllib.request.urlopen") as opened:
            for value in ("", "../bad", "z" * 32, "A" * 32):
                with self.assertRaises(ValueError):
                    client.capture_sequence_photo(value)
                with self.assertRaises(ValueError):
                    client.end_photo_sequence(value)
        opened.assert_not_called()

    def test_screen_release_is_idempotent(self):
        camera = Mock()
        screen = SimpleNamespace(_phone_sequence_id="c" * 32, nav=SimpleNamespace(camera=camera))
        CaptureScreen._end_phone_sequence(screen)
        CaptureScreen._end_phone_sequence(screen)
        camera.end_native_photo_sequence.assert_called_once_with("c" * 32)

    def test_last_pose_is_marked_and_single_photo_does_not_use_a_sequence(self):
        for sequence in ("d" * 32, None):
            camera = Mock(uses_smartphone=True)
            screen = SimpleNamespace(_set_state=Mock(), _preview=Mock(), _poses=[1, 2], _total=3,
                _phone_sequence_id=sequence, nav=SimpleNamespace(camera=camera, capture_display=Mock(), sounds=Mock()))
            CaptureScreen._capture_pose(screen)
            if sequence:
                camera.request_sequence_photo.assert_called_once_with(screen._native_photo_request_id, sequence, True)
                camera.request_native_photo.assert_not_called()
            else:
                camera.request_native_photo.assert_called_once_with(screen._native_photo_request_id)
                camera.request_sequence_photo.assert_not_called()
