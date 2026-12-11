"""Owner-initiated recovery of finalized originals, without guessing their event."""
import queue
import threading
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout

from ..core.smartphone_camera import SmartphoneCameraClient
from .files import open_folder
from .scale import px
from .widgets.big_button import BigButton


class SmartphoneRecoveryDialog(QDialog):
    def __init__(self, viewer_url: str, directory: Path, parent=None):
        super().__init__(parent)
        self.viewer_url, self.directory = viewer_url, directory
        self.client = None
        self.items = []
        self.busy = False
        self.results = queue.Queue()
        self.stop = threading.Event()
        self.setWindowTitle("Récupérer les médias du téléphone")
        self.resize(px(850), px(620))
        layout = QVBoxLayout(self)
        hint = QLabel("Retrouve les photos et vidéos terminées mais non reçues par le PC, même après un redémarrage Android.\n"
                      "Les originaux sont enregistrés séparément, sans montage, envoi ni attribution automatique à un événement.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Récupérer", "Prise sur le téléphone", "Taille"])
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        path = QLabel(f"Dossier sur le PC : {directory}")
        path.setWordWrap(True)
        layout.addWidget(path)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.refresh = BigButton("Actualiser", "secondary")
        self.recover = BigButton("Récupérer la sélection", "primary")
        self.open = BigButton("Ouvrir le dossier", "secondary")
        self.close_button = BigButton("Fermer", "secondary")
        for button in (self.refresh, self.recover, self.open, self.close_button):
            button.setMinimumHeight(px(48))
            actions.addWidget(button)
        self.refresh.clicked.connect(self.load)
        self.recover.clicked.connect(self.download)
        self.open.clicked.connect(lambda: open_folder(self.directory))
        self.close_button.clicked.connect(self.reject)
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.poll)
        self.timer.start()
        self.load()

    def set_busy(self, busy):
        self.busy = busy
        self.refresh.setEnabled(not busy)
        self.recover.setEnabled(not busy and bool(self.items))
        self.table.setEnabled(not busy)
        self.close_button.setText("Arrêter après ce fichier" if busy else "Fermer")

    def load(self):
        self.set_busy(True)
        self.status.setText("Recherche des médias en attente…")
        def work():
            try:
                client = SmartphoneCameraClient(self.viewer_url)
                self.results.put(("list", (client, client.recovery_media())))
            except Exception:
                self.results.put(("error", "Liste inaccessible. Démarre la connexion sur le téléphone, vérifie l’adresse enregistrée et installe le nouvel APK."))
        threading.Thread(target=work, name="smartphone-recovery-list", daemon=True).start()

    def download(self):
        selected = [item for row, item in enumerate(self.items)
                    if self.table.item(row, 0).checkState() == Qt.CheckState.Checked]
        if not selected:
            self.status.setText("Coche au moins un média à récupérer.")
            return
        self.stop.clear()
        self.set_busy(True)
        client = self.client
        def work():
            saved = confirmed = 0
            errors = []
            for index, item in enumerate(selected, 1):
                if self.stop.is_set():
                    break
                self.results.put(("progress", f"Récupération {index}/{len(selected)}…"))
                try:
                    _, received = client.recover_media(item, self.directory)
                    saved += 1
                    confirmed += int(received)
                except Exception:
                    errors.append(index)
            self.results.put(("done", (saved, confirmed, len(errors))))
        threading.Thread(target=work, name="smartphone-recovery-download", daemon=True).start()

    def poll(self):
        while True:
            try:
                kind, value = self.results.get_nowait()
            except queue.Empty:
                return
            if kind == "progress":
                self.status.setText(value)
            elif kind == "list":
                self.client, self.items = value
                self.table.setRowCount(len(self.items))
                for row, item in enumerate(self.items):
                    label = QTableWidgetItem("Photo" if item["kind"] == "photo" else "Vidéo")
                    label.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                    label.setCheckState(Qt.CheckState.Checked)
                    self.table.setItem(row, 0, label)
                    date = datetime.fromtimestamp(item["createdAt"] / 1000).strftime("%d/%m/%Y %H:%M:%S")
                    for column, text in ((1, date), (2, f"{item['bytes'] / 1024**2:.1f} Mio")):
                        cell = QTableWidgetItem(text)
                        cell.setFlags(Qt.ItemFlag.ItemIsEnabled)
                        self.table.setItem(row, column, cell)
                self.table.resizeColumnsToContents()
                self.set_busy(False)
                self.status.setText(f"{len(self.items)} média(s) en attente." if self.items else "Aucun média en attente de réception.")
            elif kind == "done":
                saved, confirmed, errors = value
                self.set_busy(False)
                self.recover.setEnabled(False)
                self.status.setText(f"{saved} original(aux) enregistré(s), {confirmed} réception(s) confirmée(s). "
                    + (f"{errors} échec(s) ; les originaux concernés restent sur le téléphone. " if errors else "")
                    + "Actualise pour relire les médias encore en attente.")
            else:
                self.set_busy(False)
                self.status.setText(value)

    def reject(self):
        if self.busy:
            self.stop.set()
            self.status.setText("Arrêt demandé ; attente de la fin du transfert en cours…")
            return
        super().reject()

    def closeEvent(self, event):
        if self.busy:
            self.reject()
            event.ignore()
        else:
            super().closeEvent(event)
