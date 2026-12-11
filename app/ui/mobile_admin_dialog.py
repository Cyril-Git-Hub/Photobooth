"""Owner-initiated pairing, deliberately accessible only behind the PC admin."""
from __future__ import annotations

import io
import ipaddress

from PyQt6.QtNetwork import QNetworkInterface
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QComboBox, QDialog, QLabel, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from .widgets.big_button import BigButton
from .scale import px


class MobileAdminDialog(QDialog):
    def __init__(self, server, parent=None):
        super().__init__(parent)
        self._source_qr = None
        self._last_error = ""
        self.setWindowTitle("Administration sur le téléphone")
        self.resize(px(620), px(740))
        self._server = server
        outer = QVBoxLayout(self)
        content = QWidget()
        layout = QVBoxLayout(content)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        notice = QLabel("Choisis l'adresse Wi-Fi du PC puis génère un QR. Dans l'application Android, "
                        "ouvre Administration et Scanner. Le QR expire après 5 minutes et ne sert qu'une fois. "
                        "Ferme ensuite l'administration PC pour autoriser les modifications mobiles.")
        notice.setWordWrap(True)
        layout.addWidget(notice)
        self._addresses = QComboBox()
        for value in QNetworkInterface.allAddresses():
            address = value.toString()
            try:
                ip = ipaddress.ip_address(address)
                if ip.version == 4 and not ip.is_loopback and not ip.is_link_local:
                    self._addresses.addItem(address)
            except ValueError:
                pass
        layout.addWidget(self._addresses)
        start = BigButton("Générer un nouvel accès", "primary")
        start.clicked.connect(self._start)
        layout.addWidget(start)
        self._qr = QLabel()
        self._qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._qr, 1)
        self._link = QLineEdit()
        self._link.setReadOnly(True)
        self._link.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        layout.addWidget(self._link)
        self._status = QLabel("Accès actif : utilise le QR déjà généré ou renouvelle-le." if server.running
                              else "Accès mobile désactivé.")
        self._status.setWordWrap(True)
        layout.addWidget(self._status)
        stop = BigButton("Révoquer et arrêter l'accès mobile", "danger")
        stop.clicked.connect(self._stop)
        layout.addWidget(stop)
        close = BigButton("Fermer", "secondary")
        close.clicked.connect(self.accept)
        layout.addWidget(close)
        if server.pairing_link():
            self._display_qr(server.pairing_link())
        self._state_timer = QTimer(self)
        self._state_timer.setInterval(1000)
        self._state_timer.timeout.connect(self._refresh_state)
        self._state_timer.start()
        self._refresh_state()

    def _start(self):
        try:
            data = self._server.start(self._addresses.currentText())
            self._display_qr(data)
            self._last_error = ""
            self._refresh_state()
        except Exception:
            self._server.stop()
            self._source_qr = None
            self._qr.clear()
            self._link.clear()
            self._last_error = ("Ouverture impossible : vérifie l'adresse réseau, le port 8766 "
                                "et la présence des dépendances Python.")
            self._status.setText(self._last_error)

    def _display_qr(self, data):
        import qrcode
        output = io.BytesIO()
        # One source pixel per module, then an integer scale: no uneven
        # module widths caused by resizing a dense QR to an arbitrary size.
        qr = qrcode.QRCode(box_size=1, border=4)
        qr.add_data(data)
        qr.make(fit=True)
        qr.make_image(fill_color="black", back_color="white").save(output, format="PNG")
        pixmap = QPixmap()
        pixmap.loadFromData(output.getvalue())
        self._source_qr = pixmap
        self._render_qr()
        self._link.setText(data)

    def _render_qr(self):
        if self._source_qr is not None:
            source = self._source_qr
            target = max(source.width(), min(px(420), self.width() - px(64)))
            size = source.width() * max(1, target // source.width())
            self._qr.setPixmap(source.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.FastTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "_source_qr", None) is not None:
            self._render_qr()

    def _refresh_state(self):
        state = self._server.state()
        if state["pairingRemainingSeconds"]:
            seconds = state["pairingRemainingSeconds"]
            message = (f"QR valable encore {seconds // 60}:{seconds % 60:02d}. "
                       "Scanne-le dans l'onglet Admin du téléphone. "
                       "Si Windows le demande, autorise uniquement le réseau privé.")
        else:
            self._source_qr = None
            self._qr.clear()
            self._link.clear()
            if state["paired"]:
                minutes = (state["sessionRemainingSeconds"] + 59) // 60
                message = (f"Téléphone appairé — {minutes} min restantes. "
                           "Ferme cette fenêtre et l'administration PC pour autoriser les modifications mobiles.")
            elif state["running"]:
                message = "QR ou session expiré. Génère un nouvel accès pour appairer le téléphone."
            else:
                message = self._last_error or "Accès mobile désactivé."
        self._status.setText(message + "\nFermer laisse l'accès actif ; Révoquer l'arrête.")

    def _stop(self):
        self._server.stop()
        self._source_qr = None
        self._last_error = ""
        self._qr.clear()
        self._link.clear()
        self._status.setText("Accès révoqué. Aucun téléphone ne peut administrer le PC.")

    def done(self, result):
        self._state_timer.stop()
        super().done(result)
