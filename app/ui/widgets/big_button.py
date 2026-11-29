"""Gros bouton tactile. `variant` : primary, secondary ou danger (voir theme.py)."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QGraphicsDropShadowEffect, QPushButton
from ..scale import px, touch_px


class BigButton(QPushButton):
    def __init__(self, text: str, variant: str = "primary", parent=None) -> None:
        super().__init__(text, parent)
        self.setProperty("variant", variant)
        self.setMinimumSize(px(260), touch_px(90))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # pas de cadre de focus au doigt
        self._shadow = QGraphicsDropShadowEffect(self)
        self._shadow.setBlurRadius(px(18))
        self._shadow.setOffset(0, px(5))
        self._shadow.setColor(QColor(0, 0, 0, 150))
        self.setGraphicsEffect(self._shadow)

    def mousePressEvent(self, event) -> None:
        self._shadow.setBlurRadius(px(9))
        self._shadow.setOffset(0, px(2))
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        self._shadow.setBlurRadius(px(18))
        self._shadow.setOffset(0, px(5))
