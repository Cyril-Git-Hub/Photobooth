"""Owner-only preparation profiles, sharing the mobile administration service."""
import queue
import threading

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QComboBox, QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout

from ..core.routine_profiles import PROFILE_LABELS, RoutineProfiles, camera_from_settings
from ..core.smartphone_camera import SmartphoneCameraClient
from .widgets.big_button import BigButton
from .scale import px


class RoutineProfilesDialog(QDialog):
    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        self.current = {}
        self.camera_pending = False
        self.camera_results = queue.Queue()
        self.camera_timer = QTimer(self)
        self.camera_timer.setInterval(100)
        self.camera_timer.timeout.connect(self._finish_camera)
        self.setWindowTitle("Profils de préparation")
        self.resize(px(850), px(650))
        layout = QVBoxLayout(self)
        hint = QLabel("Enregistre les réglages actuels du PC, puis rappelle-les avant un événement.\n"
                      "Déroulement et caméra se rappellent séparément. La torche reste manuelle.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.choice = QComboBox()
        layout.addWidget(self.choice)
        self.name = QLineEdit()
        self.name.setMaxLength(60)
        self.name.setPlaceholderText("Nom du profil, par exemple Salle habituelle")
        layout.addWidget(self.name)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Réglage", "Actuel sur le PC", "Profil sélectionné"])
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.create = BigButton("Créer un profil", "secondary")
        self.update = BigButton("Mettre à jour le profil", "secondary")
        self.apply = BigButton("Appliquer le déroulement", "primary")
        for button in (self.create, self.update, self.apply):
            button.setMinimumHeight(px(48))
            actions.addWidget(button)
        self.create.clicked.connect(lambda: self.execute("profileCreate"))
        self.update.clicked.connect(lambda: self.execute("profileUpdate"))
        self.apply.clicked.connect(lambda: self.execute("profileApply"))
        self.camera_label = QLabel()
        self.camera_label.setWordWrap(True)
        layout.addWidget(self.camera_label)
        camera_actions = QHBoxLayout()
        layout.addLayout(camera_actions)
        self.save_camera = BigButton("Associer la caméra actuelle", "secondary")
        self.apply_camera = BigButton("Rappeler la caméra", "secondary")
        camera_actions.addWidget(self.save_camera)
        camera_actions.addWidget(self.apply_camera)
        self.save_camera.clicked.connect(lambda: self._camera_job(False))
        self.apply_camera.clicked.connect(lambda: self._camera_job(True))
        footer = QHBoxLayout()
        layout.addLayout(footer)
        refresh = BigButton("Actualiser", "secondary")
        refresh.clicked.connect(self.refresh)
        footer.addWidget(refresh)
        manage = BigButton("Réutiliser les profils", "secondary")
        menu = QMenu(manage)
        menu.setStyleSheet("QMenu::item { padding: 12px 20px; }")
        self.duplicate_action = menu.addAction("Dupliquer le profil sélectionné…")
        self.duplicate_action.triggered.connect(self.duplicate_profile)
        self.export_selected_action = menu.addAction("Exporter le profil sélectionné…")
        self.export_selected_action.triggered.connect(lambda: self.export_profiles(False))
        self.export_all_action = menu.addAction("Exporter tous les profils…")
        self.export_all_action.triggered.connect(lambda: self.export_profiles(True))
        menu.addSeparator()
        self.import_action = menu.addAction("Importer des profils…")
        self.import_action.triggered.connect(self.import_profiles)
        manage.setMenu(menu)
        footer.addWidget(manage)
        close = BigButton("Fermer", "secondary")
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        self.choice.currentIndexChanged.connect(self.render)
        self.refresh()

    def refresh(self, selected_id=None):
        state = self.service.profiles_snapshot()
        self.current = state.get("current", {})
        self.catalog_available = state.get("available", False)
        self.catalog_count = len(state.get("items", []))
        self.allowed = state.get("available", False) and state.get("changesAllowed", False)
        self.status.setText(state.get("error", "Les profils s'appliquent aux prochaines prises, à l'accueil uniquement."
                                       if self.allowed else "Reviens à l'accueil et termine les prises en cours pour gérer les profils."))
        self.choice.blockSignals(True)
        self.choice.clear()
        self.choice.addItem("Nouveau profil", None)
        for item in state.get("items", []):
            self.choice.addItem(item["name"], item)
            if item["id"] == selected_id:
                self.choice.setCurrentIndex(self.choice.count() - 1)
        self.choice.blockSignals(False)
        self.render()

    def render(self):
        item = self.choice.currentData()
        self.name.setText(item["name"] if item else "")
        self.create.setEnabled(bool(self.allowed))
        self.update.setEnabled(bool(self.allowed and item))
        self.apply.setEnabled(bool(self.allowed and item and item["values"] != self.current))
        self.duplicate_action.setEnabled(bool(self.allowed and item))
        self.export_selected_action.setEnabled(bool(self.catalog_available and item))
        self.export_all_action.setEnabled(bool(self.catalog_available and self.catalog_count))
        self.import_action.setEnabled(bool(self.allowed))
        self.table.setRowCount(len(PROFILE_LABELS) if self.current else 0)
        for row, (key, label) in enumerate(PROFILE_LABELS.items()):
            if not self.current:
                break
            current = self.current[key]
            target = item["values"][key] if item else None
            for col, value in enumerate((label, self.format_value(current), self.format_value(target))):
                cell = QTableWidgetItem(value)
                cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                if item and target != current:
                    font = cell.font()
                    font.setBold(True)
                    cell.setFont(font)
                self.table.setItem(row, col, cell)
        self.table.resizeColumnsToContents()
        camera = item.get("camera") if item else None
        self.camera_label.setText("Caméra associée : " + self.camera_summary(camera) if camera else "Aucun réglage caméra associé à ce profil.")
        self.save_camera.setEnabled(bool(self.allowed and item))
        self.apply_camera.setEnabled(bool(self.allowed and camera))

    @staticmethod
    def camera_summary(camera):
        flash = {"off": "désactivé", "auto": "automatique", "on": "à chaque photo"}[camera["flash"]]
        return (f"Zoom {camera['zoom']:g}× · exposition {camera['exposureEv']:+g} EV · "
                f"anti-scintillement {camera['antiBanding']} · flash {flash} · "
                f"stabilité des séries {'activée' if camera['sequenceConsistency'] else 'désactivée'}")

    def _camera_job(self, recall):
        item = self.choice.currentData()
        if not item or self.camera_pending:
            return
        body = {"operation": "profileCameraCheck" if recall else "profileCameraSave", "id": item["id"],
                "revision": item["revision"], "expected": dict(self.current)}
        try:
            if not self.service.profiles_snapshot().get("changesAllowed"):
                raise ValueError("Reviens à l'accueil et termine les prises en cours.")
            self.service._profiles().get(item["id"], item["revision"])
            url = self.service.camera_profile_url()
            if recall:
                self.service.profile_operation(body)
                message = self.camera_summary(item["camera"]) + "\n\nLes valeurs seront adaptées aux capacités de la caméra smartphone configurée. "
                message += "La torche reste manuelle. Le déroulement reste inchangé."
                if QMessageBox.question(self, "Rappeler la caméra ?", message) != QMessageBox.StandardButton.Yes:
                    return
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Profils caméra", str(exc))
            return
        self.camera_pending = True
        self.setEnabled(False)
        self.status.setText("Rappel caméra en cours…" if recall else "Lecture des réglages de la caméra smartphone…")
        def run():
            try:
                client = SmartphoneCameraClient(url)
                settings = client.camera_settings()
                if recall:
                    if not settings.get("cameraProfileSupported"):
                        raise ValueError("Mets à jour l'application Android pour rappeler la caméra.")
                    settings = client.camera_settings("profile", item["camera"])
                else:
                    settings = camera_from_settings(settings)
                self.camera_results.put((recall, body, settings, None))
            except Exception as exc:
                # Network exceptions can contain a URL/token; never display their raw text.
                message = str(exc) if isinstance(exc, ValueError) else "Caméra injoignable ou réglages non confirmés. Vérifie la connexion puis relis ses valeurs avant de réessayer."
                self.camera_results.put((recall, body, None, message))
        threading.Thread(target=run, daemon=True).start()
        self.camera_timer.start()

    def _finish_camera(self):
        try:
            recall, body, settings, error = self.camera_results.get_nowait()
        except queue.Empty:
            return
        self.camera_timer.stop()
        self.camera_pending = False
        self.setEnabled(True)
        if error:
            self.status.setText(error)
            QMessageBox.warning(self, "Profils caméra", error)
            return
        if recall:
            notices = settings.get("profileResult", {}).get("notices", [])
            message = "\n".join(notices) if notices else "Réglages caméra rappelés. Le déroulement reste inchangé."
            self.status.setText(message)
            QMessageBox.information(self, "Bilan du rappel caméra", message)
        elif QMessageBox.question(self, "Associer la caméra au profil ?", self.camera_summary(settings)) == QMessageBox.StandardButton.Yes:
            try:
                self.service.profile_operation(dict(body, camera=settings))
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, "Profils caméra", str(exc))
                return
            self.refresh(body["id"])
            self.status.setText("Réglages caméra associés au profil sur le PC.")

    def closeEvent(self, event):
        if self.camera_pending:
            event.ignore()
        else:
            super().closeEvent(event)

    @staticmethod
    def format_value(value):
        return "Activé" if value is True else "Désactivé" if value is False else "—" if value is None else str(value)

    def duplicate_profile(self):
        item = self.choice.currentData()
        if not item:
            return
        name, accepted = QInputDialog.getText(self, "Dupliquer un profil",
            "Nom de la copie (déroulement et caméra enregistrés, sans application) :",
            text=item["name"][:54].rstrip() + " copie")
        if not accepted:
            return
        try:
            copied = self.service.duplicate_profile(item["id"], item["revision"], name)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Profils de préparation", str(exc))
            return
        self.refresh(copied["id"])
        self.status.setText("Profil dupliqué. Modifie cette copie pour préparer une variante ; les réglages actuels restent inchangés.")

    def export_profiles(self, all_profiles):
        item = self.choice.currentData()
        if not all_profiles and not item:
            return
        destination, _ = QFileDialog.getSaveFileName(self, "Exporter les profils" if all_profiles else "Exporter le profil",
            "profils-photobooth.json" if all_profiles else "profil-photobooth.json", "Profils Photobooth (*.json)")
        if not destination:
            return
        try:
            count = self.service._profiles().export(destination, None if all_profiles else item["id"],
                                                      None if all_profiles else item["revision"])
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Export des profils", str(exc))
            return
        self.status.setText(f"{count} profil(s) exporté(s), avec les réglages caméra associés. Aucun compte, connexion ni média inclus.")

    def import_profiles(self):
        source, _ = QFileDialog.getOpenFileName(self, "Importer des profils", "", "Profils Photobooth (*.json)")
        if not source:
            return
        try:
            incoming = RoutineProfiles.read_catalog(source)
            plan = self.service._profiles().preview_import(incoming)
            if not self._confirm_import(plan["items"]):
                return
            imported = self.service.import_profiles(incoming, plan["revision"])
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Import des profils", str(exc))
            return
        self.refresh(imported[0]["id"])
        self.status.setText(f"{len(imported)} profil(s) ajouté(s). Aucun profil remplacé et aucun réglage appliqué.")

    def _confirm_import(self, items):
        box = QMessageBox(self)
        box.setWindowTitle("Importer les profils ?")
        box.setText(f"Ajouter {len(items)} profil(s) à la borne ?")
        box.setInformativeText("Les noms déjà présents sont renommés avec « importé ». Aucun profil existant ne sera remplacé. "
            "Les réglages de la borne restent inchangés. Ouvre les détails pour voir tous les noms avant de confirmer.")
        box.setDetailedText("\n".join(item["name"] + (" — avec caméra" if "camera" in item else "") for item in items))
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        return box.exec() == QMessageBox.StandardButton.Yes

    def execute(self, operation):
        item = self.choice.currentData()
        body = {"operation": operation, "expected": self.current}
        if operation != "profileCreate":
            if not item:
                return
            body.update(id=item["id"], revision=item["revision"])
            message = ("Appliquer les valeurs du profil aux prochaines prises ?" if operation == "profileApply" else
                       "Remplacer le contenu et le nom de ce profil par les réglages actuels affichés ?")
            if QMessageBox.question(self, "Profils de préparation", message) != QMessageBox.StandardButton.Yes:
                return
        if operation != "profileApply":
            body["name"] = self.name.text()
        try:
            self.service.profile_operation(body)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Profils de préparation", str(exc))
            return
        self.refresh(item["id"] if item and operation != "profileCreate" else None)
        self.status.setText("Profil appliqué aux prochaines prises." if operation == "profileApply" else "Profil enregistré sur le PC.")
