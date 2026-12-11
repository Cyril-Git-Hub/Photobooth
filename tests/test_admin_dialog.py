import os
import unittest
import queue
from types import SimpleNamespace
from unittest.mock import Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QDialog, QPushButton, QLineEdit, QLabel, QDoubleSpinBox, QComboBox, QGroupBox

from app.ui.admin_dialog import AdminDialog, _show_fullscreen_on_screen


class AdminDialogDisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_dialog_uses_fullscreen_state_and_target_screen_geometry(self):
        screen = self.app.primaryScreen()
        dialog = QDialog()
        self.addCleanup(dialog.close)

        _show_fullscreen_on_screen(dialog, screen)
        dialog.show()
        self.app.processEvents()

        self.assertTrue(dialog.windowState() & Qt.WindowState.WindowFullScreen)
        self.assertEqual(dialog.windowHandle().screen(), screen)
        self.assertEqual(dialog.geometry(), screen.geometry())

    def test_phone_capabilities_control_ranges_and_availability(self):
        for supported in (True, False):
            settings = {"zoomMin": 1.0, "zoomMax": 20.0, "zoom": 1.5,
                        "exposureMin": -2, "exposureMax": 2, "exposure": 1,
                        "exposureStep": 0.25, "exposureSupported": supported,
                        "focusSupported": supported}
            screen = SimpleNamespace(_camera_check_results=queue.Queue(), _camera_check_timer=Mock(),
                _camera_check=QPushButton(), _smartphone_url=QLineEdit(), _camera_check_status=QLabel(),
                _camera_zoom=QDoubleSpinBox(), _camera_exposure=QComboBox(),
                _camera_focus=QPushButton(), _camera_controls=QGroupBox())
            screen._camera_check_results.put(("Connected", settings))
            AdminDialog._poll_camera_connection(screen)
            self.assertEqual(screen._camera_zoom.minimum(), 1.0)
            self.assertEqual(screen._camera_zoom.maximum(), 20.0)
            self.assertEqual(screen._camera_zoom.value(), 1.5)
            self.assertEqual(screen._camera_exposure.currentData(), 1)
            self.assertEqual(screen._camera_exposure.currentText(), "+0.25 EV")
            self.assertEqual(screen._camera_exposure.isEnabled(), supported)
            self.assertEqual(screen._camera_focus.isEnabled(), supported)


if __name__ == "__main__":
    unittest.main()
