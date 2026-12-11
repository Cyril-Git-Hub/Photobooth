"""« Qui es-tu ? » : liste d'invités avec recherche au clavier tactile."""
from __future__ import annotations

import logging

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QScroller, QVBoxLayout, QWidget,
)

from ...core.guests import Guest, GuestListError, load_guests, search_guests
from ...core.guest_directory import event_guests
from ...core.keyboards import SEARCH_ROWS
from ...core.text_buffer import TextBuffer
from ..widgets.big_button import BigButton
from ..widgets.virtual_keyboard import VirtualKeyboard
from .base import BaseScreen
from ..scale import px, touch_px

log = logging.getLogger(__name__)

EMPTY_LIST = ("La liste d'invités est vide.\nAjoute des lignes dans le fichier {name} "
              "(colonnes : nom, prénom, pseudo, mail), puis reviens sur cet écran.")


class GuestSelectScreen(BaseScreen):
    def __init__(self, nav) -> None:
        super().__init__(nav)
        self._guests: list[Guest] = []
        self._error = ""
        self._loaded: tuple | None = None          # (fichier, date de modification) du dernier chargement
        self._search_open = False
        self._query = TextBuffer(max_length=40, allow_space=True)

        heading = QLabel("Qui es-tu ?")
        heading.setObjectName("heading")
        heading.setProperty("screenRole", "screenTitle")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._search_label = QLabel("")
        self._search_label.setObjectName("search")
        self._search_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._grid_host = QWidget()
        self._grid = QGridLayout(self._grid_host)
        self._grid.setContentsMargins(px(10), px(8), px(10), px(8))
        self._grid.setHorizontalSpacing(px(12))
        self._grid.setVerticalSpacing(px(10))
        self._grid_scroll = QScrollArea()
        self._grid_scroll.setWidgetResizable(True)
        self._grid_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._grid_scroll.setWidget(self._grid_host)
        QScroller.grabGesture(
            self._grid_scroll.viewport(), QScroller.ScrollerGestureType.LeftMouseButtonGesture
        )

        self._keyboard = VirtualKeyboard(SEARCH_ROWS)
        self._keyboard.setVisible(False)
        self._keyboard.text_typed.connect(self._on_text)
        self._keyboard.backspace_pressed.connect(self._on_backspace)
        self._keyboard.clear_pressed.connect(self._on_clear)

        back = BigButton("Retour", "secondary")
        back.clicked.connect(lambda: self.nav.go_back())
        self._search_button = BigButton("Rechercher", "secondary")
        self._search_button.clicked.connect(lambda: self._toggle_search())
        not_listed = BigButton("Je ne suis pas dans la liste", "notListed")
        not_listed.clicked.connect(lambda: self._not_listed())
        buttons = QHBoxLayout()
        buttons.setSpacing(px(24))
        buttons.addStretch(1)
        for button in (back, self._search_button, not_listed):
            buttons.addWidget(button)
        buttons.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(px(32), px(18), px(32), px(18))
        layout.setSpacing(px(8))
        layout.addWidget(heading)
        layout.addWidget(self._search_label)
        layout.addWidget(self._grid_scroll, 1)
        layout.addWidget(self._keyboard)
        layout.addLayout(buttons)

    # ---------- chargement ----------

    def on_enter(self) -> None:
        self._load_if_needed()
        self._query.clear()
        self._search_open = False
        self._refresh()

    def _load_if_needed(self) -> None:
        """Relit le fichier configuré s'il a changé depuis le dernier passage (ou si la lecture avait échoué)."""
        if getattr(self.nav, "events", None) is not None:
            try:
                active = self.nav.events.active_event()
                self._guests = event_guests(self.config, self.nav.events, active.id if active else "")
                self._error = ""
            except (GuestListError, OSError, ValueError) as exc:
                self._guests, self._error = [], str(exc)
            return
        path = self.config.fichier_invites
        try:
            stamp = (str(path), path.stat().st_mtime)
        except OSError:
            stamp = (str(path), None)
        if stamp == self._loaded and not self._error:
            return
        try:
            self._guests = load_guests(path)
            self._error = ""
        except GuestListError as exc:
            log.error("Liste d'invités : %s", exc.args[0].replace("\n", " "))
            self._guests, self._error = [], exc.args[0]
        self._loaded = stamp

    # ---------- affichage ----------

    def _refresh(self) -> None:
        self._keyboard.setVisible(self._search_open)
        self._search_button.setText("Fermer le clavier" if self._search_open else "Rechercher")
        self._search_label.setVisible(self._search_open)
        self._search_label.setText(f"Recherche : {self._query.value}|")
        self._build_grid()

    def _build_grid(self) -> None:
        while self._grid.count():
            widget = self._grid.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        matches = search_guests(self._guests, self._query.value)
        if self._error or not matches:
            text = (self._error or ("Aucun invité dans cette liste. Utilise « Je ne suis pas dans la liste » ou demande à l'organisateur de la compléter." if not self._guests
                                    else f"Aucun invité ne correspond à « {self._query.value} »."))
            message = QLabel(text)
            message.setObjectName("note")
            message.setAlignment(Qt.AlignmentFlag.AlignCenter)
            message.setWordWrap(True)
            self._grid.addWidget(message, 0, 0)
            return
        margins = self._grid.contentsMargins()
        viewport_width = self._grid_scroll.viewport().width() or self.width() - px(80)
        available_width = max(1, viewport_width - margins.left() - margins.right())
        min_tile_width = px(180)
        columns = max(1, min(10, available_width // min_tile_width))
        prompt = QLabel("Sélectionner votre nom")
        prompt.setObjectName("guestSelectPrompt")
        prompt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        prompt.setFixedHeight(px(56))
        self._grid.addWidget(prompt, 0, 0, 1, columns)

        rows = (len(matches) + columns - 1) // columns
        viewport_height = (
            self._grid_scroll.viewport().height() or max(px(300), self.height() - px(210))
        )
        available_height = (
            viewport_height - prompt.height() - margins.top() - margins.bottom()
            - self._grid.verticalSpacing() * rows
        )
        tile_height = max(touch_px(48), min(px(68), available_height // max(1, rows)))
        for index, guest in enumerate(matches):
            variant = {"M": "man", "F": "woman"}.get(guest.sex, "secondary")
            tile = BigButton(guest.display_name, variant)
            tile.setObjectName("guestNameButton")
            tile.setMinimumSize(min_tile_width, tile_height)
            tile.setMaximumHeight(tile_height)
            tile.clicked.connect(lambda _checked=False, g=guest: self._choose(g))
            self._grid.addWidget(tile, 1 + index // columns, index % columns)

    # ---------- recherche ----------

    def _toggle_search(self) -> None:
        self._search_open = not self._search_open
        if not self._search_open:
            self._query.clear()
        self._refresh()

    def _on_text(self, text: str) -> None:
        self._query.insert(text)
        self._refresh()

    def _on_backspace(self) -> None:
        self._query.backspace()
        self._refresh()

    def _on_clear(self) -> None:
        self._query.clear()
        self._refresh()

    # ---------- choix ----------

    def _choose(self, guest: Guest) -> None:
        self.session.guest_last_name = guest.last_name
        self.session.guest_first_name = guest.first_name
        self.session.guest_pseudo = guest.pseudo
        self.session.guest_from_list = True
        self.session.email = guest.email
        # L'adresse de la liste est déjà connue : inutile de la faire confirmer ou corriger.
        # Les invités sans adresse gardent l'étape de saisie pour pouvoir en fournir une.
        self.nav.go_to("email_entry" if not guest.email else "format_select")

    def _not_listed(self) -> None:
        self.session.guest_last_name = ""
        self.session.guest_first_name = ""
        self.session.guest_pseudo = ""
        self.session.guest_from_list = False
        self.session.email = ""
        self.nav.go_next()
