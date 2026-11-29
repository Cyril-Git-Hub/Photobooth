"""Choix du décor : onglets par thème, miniatures tactiles, « Surprends-moi » et « Sans décor »."""
from __future__ import annotations

import logging
from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon, QImageReader, QPixmap
from PyQt6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QScroller, QToolButton, QVBoxLayout, QWidget,
)

from ...core import backgrounds
from ..widgets.big_button import BigButton
from .base import BaseScreen
from ..scale import px, touch_px

log = logging.getLogger(__name__)



def _icon_size(orientation: str) -> QSize:
    return QSize(px(101), px(180)) if orientation == "portrait" else QSize(px(180), px(101))


EMPTY_TEXT = ("Aucun décor trouvé.\nAjoute des images (jpg, png) dans les sous-dossiers du dossier « fonds », "
              "puis reviens sur cet écran.")
PORTRAIT_EMPTY_TEXT = ("Aucun décor portrait trouvé.\nAjoute des images dans le sous-dossier « Portrait » de chaque décor, "
                       "par exemple fonds/films/Portrait/.")


class BackgroundSelectScreen(BaseScreen):
    def __init__(self, nav) -> None:
        super().__init__(nav)
        self._themes: list[backgrounds.Theme] = []
        self._current = 0
        self._icons: dict[tuple[str, float, str], QIcon] = {}   # miniatures déjà calculées
        self._challenge_requires_background = False
        self._empty_text = EMPTY_TEXT

        heading = QLabel("Choisis ton décor")
        heading.setObjectName("heading")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._orientation_label = QLabel("Orientation de la photo")
        self._orientation_label.setObjectName("note")
        self._orientation_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._orientation_buttons = {
            "landscape": BigButton("Paysage", "notListed"),
            "portrait": BigButton("Portrait", "secondary"),
        }
        orientation_row = QHBoxLayout()
        orientation_row.addStretch(1)

        self._background_label = QLabel("Choix du décor")
        self._background_label.setObjectName("note")
        self._background_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._background_label.setStyleSheet("font-weight: 700;")
        self._section_divider = QFrame()
        self._section_divider.setFrameShape(QFrame.Shape.HLine)
        self._section_divider.setFrameShadow(QFrame.Shadow.Plain)
        for orientation, button in self._orientation_buttons.items():
            button.setObjectName("orientationOptionButton")
            button.setMinimumSize(px(140), touch_px(48))
            button.setMaximumSize(px(140), touch_px(48))
            button.clicked.connect(lambda _checked=False, value=orientation: self._select_orientation(value))
            orientation_row.addWidget(button)
        orientation_row.addStretch(1)

        self._tabs = QHBoxLayout()
        self._tabs.setSpacing(px(16))

        self._grid_host = QWidget()
        self._grid = QGridLayout(self._grid_host)
        self._grid.setSpacing(px(20))
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setWidget(self._grid_host)
        # défilement au doigt (glisser) sur l'écran tactile
        QScroller.grabGesture(self._scroll.viewport(), QScroller.ScrollerGestureType.LeftMouseButtonGesture)

        self._back = BigButton("Retour", "secondary")
        self._back.clicked.connect(self._go_back)
        self._none = BigButton("Sans décor", "secondary")
        self._none.clicked.connect(lambda: self._no_background())
        surprise = BigButton("Surprends-moi !", "surprise")
        surprise.clicked.connect(lambda: self._surprise())
        buttons = QHBoxLayout()
        buttons.setSpacing(px(30))
        buttons.addStretch(1)
        for button in (self._back, self._none, surprise):
            buttons.addWidget(button)
        buttons.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(px(30), px(30), px(30), px(30))
        layout.setSpacing(px(16))
        layout.addWidget(heading)
        layout.addWidget(self._orientation_label)
        layout.addLayout(orientation_row)
        layout.addWidget(self._section_divider)
        layout.addWidget(self._background_label)
        layout.addLayout(self._tabs)
        layout.addWidget(self._scroll, 1)
        layout.addLayout(buttons)

    # ---------- affichage ----------

    def on_enter(self) -> None:
        self._challenge_requires_background = bool(
            self.session.challenge_id and self.session.challenge_background_required)
        allow_orientation = self.session.photo_format == "single" and not self.session.challenge_id
        self._orientation_label.setVisible(allow_orientation)
        self._section_divider.setVisible(allow_orientation)
        for button in self._orientation_buttons.values():
            button.setVisible(allow_orientation)
        self._set_orientation_buttons()
        self._none.setVisible(not self._challenge_requires_background)
        folder = self.nav.theme.backgrounds if self.nav.theme and self.nav.theme.backgrounds.exists() else self.config.dossier_fonds
        self._themes = backgrounds.scan_backgrounds(folder, self.session.photo_orientation)   # relu à chaque passage
        if not self._themes and folder != self.config.dossier_fonds:
            self._themes = backgrounds.scan_backgrounds(self.config.dossier_fonds, self.session.photo_orientation)
        if self.session.photo_orientation == "portrait" and self._challenge_requires_background:
            self._empty_text = "Ce défi nécessite un décor portrait. Ajoute une image dans le sous-dossier « Portrait » du décor."
        elif self.session.photo_orientation == "portrait":
            self._empty_text = PORTRAIT_EMPTY_TEXT
        else:
            self._empty_text = (
                "Ce défi nécessite un décor. Ajoute une image dans le dossier « fonds », puis reviens sur cet écran."
                if self._challenge_requires_background else EMPTY_TEXT)
        if self._current >= len(self._themes):
            self._current = 0
        self._build_tabs()
        self._build_grid()

    def _select_orientation(self, orientation: str) -> None:
        if self.session.challenge_id or self.session.photo_format != "single":
            return
        if orientation == self.session.photo_orientation:
            return
        current_theme = self._themes[self._current].name if self._themes and self._current < len(self._themes) else ""
        self.session.photo_orientation = orientation
        self._set_orientation_buttons()
        folder = self.nav.theme.backgrounds if self.nav.theme and self.nav.theme.backgrounds.exists() else self.config.dossier_fonds
        self._themes = backgrounds.scan_backgrounds(folder, orientation)
        if not self._themes and folder != self.config.dossier_fonds:
            self._themes = backgrounds.scan_backgrounds(self.config.dossier_fonds, orientation)
        self._empty_text = PORTRAIT_EMPTY_TEXT if orientation == "portrait" else EMPTY_TEXT
        self._current = next((index for index, theme in enumerate(self._themes)
                              if theme.name == current_theme), 0)
        self.session.background_path = None
        self._build_tabs()
        self._build_grid()

    def _set_orientation_buttons(self) -> None:
        for orientation, button in self._orientation_buttons.items():
            button.setProperty("variant", "notListed" if self.session.photo_orientation == orientation else "secondary")
            button.style().unpolish(button)
            button.style().polish(button)

    @staticmethod
    def _clear(layout) -> None:
        while layout.count():
            widget = layout.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()

    def _build_tabs(self) -> None:
        self._clear(self._tabs)
        self._tabs.addStretch(1)
        for index, theme in enumerate(self._themes):
            tab = BigButton(theme.name, "notListed" if index == self._current else "secondary")
            tab.setMinimumSize(px(160), px(64))
            tab.clicked.connect(lambda _checked=False, i=index: self._select_theme(i))
            self._tabs.addWidget(tab)
        self._tabs.addStretch(1)

    def _select_theme(self, index: int) -> None:
        self._current = index
        self._build_tabs()
        self._build_grid()

    def _build_grid(self) -> None:
        self._clear(self._grid)
        if not self._themes:
            empty = QLabel(self._empty_text)
            empty.setObjectName("note")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setWordWrap(True)
            self._grid.addWidget(empty, 0, 0)
            return
        icon_size = _icon_size(self.session.photo_orientation)
        tile_width = icon_size.width() + px(20)
        spacing = self._grid.horizontalSpacing()
        available_width = self._scroll.viewport().width() or self.width()
        margins = self._grid.contentsMargins()
        available_width -= margins.left() + margins.right()
        columns = max(1, (available_width + spacing) // (tile_width + spacing))
        column = row = 0
        for path in self._themes[self._current].images:
            icon = self._icon_for(path)
            if icon is None:
                continue
            tile = QToolButton()
            tile.setIcon(icon)
            tile.setIconSize(icon_size)
            tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            tile.setMinimumSize(icon_size.width() + px(20), icon_size.height() + px(20))
            tile.clicked.connect(lambda _checked=False, p=path: self._choose(p))
            self._grid.addWidget(tile, row, column)
            column += 1
            if column == columns:
                column, row = 0, row + 1

    def _icon_for(self, path: Path) -> QIcon | None:
        try:
            key = (str(path), path.stat().st_mtime, self.session.photo_orientation)
        except OSError:
            return None
        icon = self._icons.get(key)
        if icon is None:
            reader = QImageReader(str(path))
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid():   # décodage directement à la taille de la miniature : bien plus rapide
                reader.setScaledSize(size.scaled(_icon_size(self.session.photo_orientation), Qt.AspectRatioMode.KeepAspectRatio))
            image = reader.read()
            if image.isNull():
                log.warning("Miniature impossible, image ignorée : %s", path)
                return None
            icon = QIcon(QPixmap.fromImage(image))
            self._icons[key] = icon
        return icon

    # ---------- choix ----------

    def _choose(self, path: Path) -> None:
        self.session.background_path = path
        if self.session.challenge_id:
            self.nav.go_to("gif_options" if self.session.photo_format == "gif" else "capture")
        else:
            self.nav.go_next()

    def _surprise(self) -> None:
        path = backgrounds.random_background(self._themes)
        if path is not None:
            self._choose(path)

    def _no_background(self) -> None:
        if self._challenge_requires_background:
            return
        self.session.background_path = None
        self.nav.go_next()

    def _go_back(self) -> None:
        if self.session.challenge_id:
            self.nav.go_to("challenge")
        else:
            self.nav.go_back()
