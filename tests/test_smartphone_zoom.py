import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QApplication
from app.ui.widgets.smartphone_zoom import SmartphoneZoom


class Camera(QObject):
    settings_ready = pyqtSignal(str, object)
    settings_failed = pyqtSignal(str, str)
    uses_smartphone = True

    def __init__(self):
        super().__init__()
        self.requests = []

    def request_zoom(self, request_id, zoom):
        self.requests.append((request_id, zoom))


class SmartphoneZoomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.camera = Camera()
        self.widget = SmartphoneZoom(self.camera)
        self.addCleanup(self.widget.deleteLater)

    def ready(self, zoom=1.0):
        self.widget.begin()
        self.widget.set_available(True)
        request_id = self.camera.requests[-1][0]
        self.camera.settings_ready.emit(request_id, {"zoomMin": 1.0, "zoomMax": 2.0, "zoom": zoom})

    def test_slider_sends_latest_value_after_inflight_command(self):
        self.ready()
        self.assertTrue(self.widget._slider.isEnabled())
        self.widget._slider.setValue(300)
        self.widget._flush_zoom()
        first_id = self.camera.requests[-1][0]
        count = len(self.camera.requests)
        self.widget._slider.setValue(700)
        self.widget._flush_zoom()
        self.assertEqual(len(self.camera.requests), count)
        self.camera.settings_ready.emit(first_id, {"zoomMin": 1.0, "zoomMax": 2.0, "zoom": 1.23})
        self.assertEqual(len(self.camera.requests), count + 1)
        self.assertAlmostEqual(self.camera.requests[-1][1], 2 ** 0.7, places=3)

    def test_sequence_freezes_zoom_controls(self):
        self.ready()
        self.widget.set_available(False)
        count = len(self.camera.requests)
        self.widget._slider.setValue(500)
        self.widget._reset_zoom()
        self.assertEqual(len(self.camera.requests), count)
        self.assertFalse(self.widget._slider.isEnabled())

    def test_old_reply_is_ignored_after_leaving_and_returning(self):
        self.widget.begin()
        old_request = self.camera.requests[-1][0]
        self.widget.end()
        self.widget.begin()
        self.camera.settings_ready.emit(old_request, {"zoomMin": 1.0, "zoomMax": 2.0, "zoom": 2.0})
        self.assertTrue(self.widget.busy)
        self.assertIsNone(self.widget._settings)

    def test_error_releases_capture_without_enabling_unknown_zoom(self):
        busy = []
        self.widget.busy_changed.connect(busy.append)
        self.widget.begin()
        request_id = self.camera.requests[-1][0]
        self.camera.settings_failed.emit(request_id, "offline")
        self.assertFalse(self.widget.busy)
        self.assertEqual(busy, [True, False])
        self.assertFalse(self.widget._slider.isEnabled())

    def test_webcam_does_not_show_remote_zoom(self):
        self.camera.uses_smartphone = False
        self.widget.begin()
        self.assertTrue(self.widget.isHidden())
        self.assertFalse(self.camera.requests)

    def test_reset_requests_native_one_times_zoom(self):
        self.ready(1.7)
        self.assertEqual(self.camera.requests[-1][1], 1.0)
        request_id = self.camera.requests[-1][0]
        self.camera.settings_ready.emit(request_id, {"zoomMin": 1.0, "zoomMax": 2.0, "zoom": 1.0})
        self.widget._slider.setValue(500)
        self.widget._flush_zoom()
        request_id = self.camera.requests[-1][0]
        self.camera.settings_ready.emit(request_id, {"zoomMin": 1.0, "zoomMax": 2.0, "zoom": 1.4})
        self.widget._reset.click()
        self.assertEqual(self.camera.requests[-1][1], 1.0)
