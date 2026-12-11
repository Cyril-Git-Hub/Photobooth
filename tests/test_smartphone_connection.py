import io
import unittest
import urllib.error
import json
from unittest.mock import patch

from app.core.smartphone_camera import SmartphoneCameraClient, SmartphoneProtocolError
from app.core.admin_settings import camera_admin_action


class Response(io.BytesIO):
    def __init__(self, body):
        super().__init__(body)
        self.headers = {"Content-Type": "application/json"}


class SmartphoneConnectionTests(unittest.TestCase):
    def setUp(self):
        self.client = SmartphoneCameraClient("http://localhost:8765/?token=secret")
        self.client._session_id = "test-session"

    def test_cue_is_authenticated_and_bounded(self):
        with patch("urllib.request.urlopen", return_value=Response(b"OK")) as request:
            self.client.show_cue("3")
        sent = request.call_args.args[0]
        self.assertEqual(sent.get_method(), "POST")
        self.assertIn("/cue?token=secret&value=3", sent.full_url)
        self.assertEqual(request.call_args.kwargs["timeout"], 0.4)
        with patch("urllib.request.urlopen") as request:
            with self.assertRaises(ValueError):
                self.client.show_cue("999")
            request.assert_not_called()

    def test_camera_admin_displays_optional_device_status(self):
        fake = unittest.mock.Mock()
        fake.connection_status.return_value = {"ready": True, "device": {
            "batteryPercent": 76, "plugged": True, "thermalStatus": 2,
            "storageAvailableBytes": 2048 * 1024 * 1024,
        }}
        fake.camera_settings.return_value = {"zoom": 1}
        with patch("app.core.admin_settings.SmartphoneCameraClient", return_value=fake):
            message, settings = camera_admin_action("http://unused", "info")
        self.assertIn("76 %", message)
        self.assertIn("2048 Mio", message)
        self.assertIn("Android", message)
        self.assertEqual(settings["zoom"], 1)

    def test_camera_admin_accepts_older_device_without_health(self):
        fake = unittest.mock.Mock()
        fake.connection_status.return_value = {"ready": False}
        fake.camera_settings.return_value = {}
        with patch("app.core.admin_settings.SmartphoneCameraClient", return_value=fake):
            message, _ = camera_admin_action("http://unused", "info")
        self.assertIn("aucune image", message)

    def test_ready_and_initializing_are_distinguished(self):
        for value, expected in ((b'true', True), (b'false', False)):
            with patch("urllib.request.urlopen", return_value=Response(b'{"ready":' + value + b'}')) as request:
                self.assertIs(self.client.check_connection(), expected)
                self.assertIn("/status?token=secret", request.call_args.args[0].full_url)
                self.assertEqual(request.call_args.kwargs["timeout"], 5)

    def test_invalid_status_is_rejected(self):
        for body in (b'{}', b'[]', b'{"ready":"false"}', b'not json', b'x' * 65537):
            with patch("urllib.request.urlopen", return_value=Response(body)):
                with self.assertRaises(ValueError):
                    self.client.check_connection()

    def test_refused_token_has_useful_message_without_url(self):
        error = urllib.error.HTTPError("http://localhost/?token=secret", 403, "Forbidden", {}, None)
        with patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(ValueError, "Jeton refusé") as caught:
                self.client.check_connection()
        self.assertNotIn("secret", str(caught.exception))

    def test_unreachable_phone_has_useful_message(self):
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
            with self.assertRaisesRegex(ConnectionError, "Téléphone injoignable"):
                self.client.check_connection()

    def test_preview_refused_token_requests_configuration_update(self):
        error = urllib.error.HTTPError("http://localhost/?token=secret", 403, "Forbidden", {}, None)
        with patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(PermissionError, "Administration") as caught:
                next(self.client.preview_frames(lambda: True))
        self.assertNotIn("secret", str(caught.exception))

    def test_preview_html_is_a_configuration_error(self):
        response = Response(b'<html>Wrong server</html>')
        response.headers = {"Content-Type": "text/html"}
        with patch("urllib.request.urlopen", return_value=response):
            with self.assertRaises(SmartphoneProtocolError):
                next(self.client.preview_frames(lambda: True))

    def test_video_orientation_is_sent_only_when_phone_supports_it(self):
        with patch.object(self.client, "connection_status", return_value={"ready": True, "videoOrientations": ["portrait", "landscape"]}), \
             patch("urllib.request.urlopen", return_value=Response(b'{"recording":true}')) as request:
            self.client.start_video("landscape")
        self.assertIn("orientation=landscape", request.call_args.args[0].full_url)
        with patch.object(self.client, "connection_status", return_value={"ready": True}), \
             patch("urllib.request.urlopen") as request:
            with self.assertRaisesRegex(RuntimeError, "jour"):
                self.client.start_video("landscape")
            request.assert_not_called()

    def test_video_start_requires_explicit_positive_confirmation(self):
        for body in (b'{"recording":false}', b'{}', b'[]', b'not-json'):
            with patch("urllib.request.urlopen", return_value=Response(body)):
                with self.assertRaisesRegex(RuntimeError, "confirmé"):
                    self.client.start_video()
        with patch("urllib.request.urlopen", return_value=Response(b'{"recording":true}')):
            self.client.start_video()

    def test_photo_refused_access_is_not_retried(self):
        error = urllib.error.HTTPError("http://localhost/?token=secret", 403, "Forbidden", {}, None)
        with patch("urllib.request.urlopen", side_effect=error) as request, patch("time.sleep") as sleep:
            with self.assertRaises(PermissionError):
                self.client.capture_photo()
        request.assert_called_once()
        sleep.assert_not_called()

    def test_invalid_port_or_embedded_credentials_are_rejected(self):
        for url in ("http://localhost:abc/?token=x", "http://localhost:0/?token=x",
                    "http://localhost:65536/?token=x", "http://user:password@localhost/?token=x",
                    "http://bad host/?token=x"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                SmartphoneCameraClient(url)

    def test_camera_controls_use_session_and_correct_methods(self):
        settings = {"zoomMin": 1.0, "zoomMax": 20.0, "zoom": 1.5,
                    "exposureSupported": True, "exposureMin": -36, "exposureMax": 36,
                    "exposure": 2, "exposureStep": 0.0833, "focusSupported": True, "focused": True}
        for setting, value, method in ((None, None, "GET"), ("zoom", 1.5, "POST"),
                                       ("exposure", 2, "POST"), ("focus", None, "POST")):
            with patch("urllib.request.urlopen", return_value=Response(json.dumps(settings).encode())) as request:
                self.assertEqual(self.client.camera_settings(setting, value), settings)
            command = request.call_args.args[0]
            self.assertEqual(command.get_method(), method)
            self.assertEqual(dict(command.header_items())["X-camera-session"], "test-session")
            if setting == "focus": self.assertIn("/camera/focus?", command.full_url)

    def test_invalid_camera_values_are_rejected_before_command(self):
        with patch("urllib.request.urlopen") as request:
            for setting, value in (("zoom", float("nan")), ("zoom", -1),
                                   ("exposure", 1.5), ("unknown", 0)):
                with self.assertRaises(ValueError):
                    self.client.camera_settings(setting, value)
            request.assert_not_called()

    def test_incomplete_camera_settings_are_rejected(self):
        with patch("urllib.request.urlopen", return_value=Response(b'{"zoom":1}')):
            with self.assertRaisesRegex(RuntimeError, "invalides"):
                self.client.camera_settings()
