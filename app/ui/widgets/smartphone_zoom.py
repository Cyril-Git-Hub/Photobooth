"""Touch zoom for framing, with one remote command at a time."""
from __future__ import annotations

import uuid
import math

from PyQt6.QtCore import Qt, QSize, QTimer, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSlider, QSizePolicy, QStyle, QToolButton, QWidget

from ..scale import px


class SmartphoneZoom(QWidget):
    busy_changed = pyqtSignal(bool)

    def __init__(self, camera, parent=None):
        super().__init__(parent)
        self._camera = camera
        self._active = False
        self._available = False
        self._request_id = None
        self._settings = None
        self._reset_on_load = False
        self._queued_zoom = None
        self._send_timer = QTimer(self)
        self._send_timer.setSingleShot(True)
        self._send_timer.setInterval(120)
        self._send_timer.timeout.connect(self._flush_zoom)
        self._label = QLabel("Zoom")
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setFixedWidth(px(110))
        self._slider = QSlider(Qt.Orientation.Horizontal, self)
        self._slider.setRange(0, 1000)
        self._slider.setMinimumWidth(0)
        self._slider.setFixedHeight(px(60))
        self._slider.setAccessibleName("Zoom caméra")
        self._slider.setToolTip("Glisser pour ajuster le zoom")
        self._slider.setStyleSheet(f"""
            QSlider::groove:horizontal {{ height: {px(8)}px; background: #64748b;
                border-radius: {px(4)}px; }}
            QSlider::sub-page:horizontal {{ background: #38bdf8; border-radius: {px(4)}px; }}
            QSlider::handle:horizontal {{ width: {px(30)}px; margin: -{px(12)}px 0;
                background: #f8fafc; border: {px(2)}px solid #0284c7; border-radius: {px(15)}px; }}
            QSlider::handle:horizontal:pressed {{ background: #bae6fd; }}
            QSlider::groove:horizontal:disabled {{ background: #475569; }}
            QSlider::handle:horizontal:disabled {{ background: #94a3b8; border-color: #64748b; }}
        """)
        self._slider.valueChanged.connect(self._slider_changed)
        self._slider.sliderPressed.connect(lambda: self.busy_changed.emit(True))
        self._slider.sliderReleased.connect(self._released)
        self._reset = self._button("", self._reset_zoom)
        self._reset.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_BrowserReload))
        self._reset.setIconSize(QSize(px(28), px(28)))
        self._reset.setToolTip("Réinitialiser le zoom à 1×")
        self._reset.setAccessibleName("Réinitialiser le zoom à 1×")
        panel = QWidget(self)
        panel.setMaximumWidth(px(560))
        panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        controls = QHBoxLayout(panel)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(px(14))
        controls.addWidget(self._label)
        controls.addWidget(self._slider, 1)
        controls.addWidget(self._reset)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(px(10))
        row.addStretch(1)
        row.addWidget(panel, 100)
        row.addStretch(1)
        camera.settings_ready.connect(self._received)
        camera.settings_failed.connect(self._failed)
        self.hide()

    def _button(self, text, callback):
        button = QToolButton(self)
        button.setObjectName("captureChoiceButton")
        button.setText(text)
        button.setFixedSize(px(70), px(60))
        button.clicked.connect(callback)
        return button

    @property
    def busy(self):
        return self._request_id is not None or self._queued_zoom is not None or self._slider.isSliderDown()

    def begin(self):
        self.end()
        self._active = bool(self._camera.uses_smartphone)
        self.setVisible(self._active)
        if self._active:
            self._label.setText("Zoom…")
            self._reset_on_load = True
            self._request()

    def end(self):
        was_busy = self.busy
        self._active = False
        self._available = False
        self._request_id = None
        self._send_timer.stop()
        self._queued_zoom = None
        self._slider.setSliderDown(False)
        self._settings = None
        self._reset_on_load = False
        self.hide()
        if was_busy:
            self.busy_changed.emit(False)

    def set_available(self, available):
        self._available = bool(available)
        if not self._available:
            self._queued_zoom = None
            self._send_timer.stop()
        self._update_buttons()

    def _request(self, zoom=None):
        self._request_id = uuid.uuid4().hex
        self._update_buttons()
        self.busy_changed.emit(True)
        self._camera.request_zoom(self._request_id, zoom)

    def _slider_changed(self, value):
        if not self._active or not self._available or self._settings is None:
            return
        # A logarithmic scale leaves enough finger travel around the useful 1–3× range.
        low, high = self._settings["zoomMin"], self._settings["zoomMax"]
        self._queued_zoom = min(high, max(low, round(low * (high / low) ** (value / 1000), 3)))
        self._label.setText(f"Zoom {self._queued_zoom:.2f}×")
        self.busy_changed.emit(True)
        if not self._send_timer.isActive():
            self._send_timer.start()

    def _released(self):
        self._send_timer.stop()
        self._flush_zoom()
        self._update_buttons()
        self.busy_changed.emit(self.busy)

    def _flush_zoom(self):
        if self._request_id is not None or self._queued_zoom is None:
            return
        target, self._queued_zoom = self._queued_zoom, None
        self._request(target)

    def _sync_slider(self):
        low, high = self._settings["zoomMin"], self._settings["zoomMax"]
        value = 0 if high == low else round(1000 * math.log(self._settings["zoom"] / low) / math.log(high / low))
        previous = self._slider.blockSignals(True)
        self._slider.setValue(value)
        self._slider.blockSignals(previous)

    def _reset_zoom(self):
        if not self._active or not self._available or self.busy or self._settings is None:
            return
        self._request(min(self._settings["zoomMax"], max(self._settings["zoomMin"], 1.0)))

    def _received(self, request_id, settings):
        if not self._active or request_id != self._request_id:
            return
        self._request_id = None
        self._settings = settings
        if self._reset_on_load:
            self._reset_on_load = False
            target = min(settings["zoomMax"], max(settings["zoomMin"], 1.0))
            if abs(settings["zoom"] - target) > 0.001:
                self._request(target)
                return
        if self._queued_zoom is not None:
            self._flush_zoom()
            return
        if not self._slider.isSliderDown():
            self._sync_slider()
        self._label.setText(f"Zoom {settings['zoom']:.2f}×")
        self.setToolTip("")
        self._update_buttons()
        self.busy_changed.emit(self.busy)

    def _failed(self, request_id, message):
        if not self._active or request_id != self._request_id:
            return
        self._request_id = None
        self._queued_zoom = None
        self._send_timer.stop()
        self._settings = None
        self._label.setText("Zoom —")
        self.setToolTip(message)
        self._update_buttons()
        self.busy_changed.emit(False)

    def _update_buttons(self):
        enabled = self._active and self._available and self._settings is not None
        self._slider.setEnabled(enabled and self._settings["zoomMax"] > self._settings["zoomMin"])
        self._reset.setEnabled(enabled and not self.busy)
