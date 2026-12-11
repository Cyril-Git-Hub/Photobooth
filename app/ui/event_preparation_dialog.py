"""Start a named evening using an installed theme and optional saved routine."""
from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QVBoxLayout

from ..core.routine_profiles import PROFILE_LABELS
from .scale import px
from .widgets.big_button import BigButton


class EventPreparationDialog(QDialog):
    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        self.snapshot = service.event_preparation_snapshot()
        self.setWindowTitle("Préparer un nouvel événement")
        self.resize(px(760), px(660))
        layout = QVBoxLayout(self)
        hint = QLabel("Choisis un thème déjà installé et, si besoin, un profil de déroulement.\n"
                      "Ces choix seront appliqués au démarrage et conservés dans l'historique de l’événement.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        form = QFormLayout()
        layout.addLayout(form)
        self.name = QLineEdit(f"Événement du {datetime.now():%d/%m/%Y à %H:%M}")
        self.name.setMaxLength(80)
        self.theme = QComboBox()
        for item in self.snapshot["themes"]:
            self.theme.addItem(item["name"], item)
        current = next((i for i in range(self.theme.count())
                        if self.theme.itemData(i)["id"] == self.snapshot["currentTheme"]), 0)
        self.theme.setCurrentIndex(current)
        self.profile = QComboBox()
        self.profile.addItem("Conserver les réglages actuels", None)
        profiles = service.profiles_snapshot()
        for item in profiles.get("items", []):
            self.profile.addItem(item["name"], item)
        form.addRow("Nom de l’événement", self.name)
        form.addRow("Thème existant", self.theme)
        form.addRow("Profil facultatif", self.profile)
        self.directory = service.directory().summary()
        self.all_guests = QCheckBox("Tous les invités de la base")
        self.all_guests.setChecked(True)
        self.guest_groups = QListWidget()
        self.guest_groups.setMaximumHeight(px(110))
        self.guest_groups.setEnabled(False)
        for group in self.directory["groups"]:
            row = QListWidgetItem(f"{group['name']} ({group['count']})")
            row.setData(Qt.ItemDataRole.UserRole, group["id"])
            row.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            row.setCheckState(Qt.CheckState.Unchecked)
            self.guest_groups.addItem(row)
        self.all_guests.toggled.connect(lambda checked: self.guest_groups.setEnabled(not checked))
        if self.directory["enabled"]:
            form.addRow("Invités", self.all_guests)
            form.addRow("Sinon, groupes retenus", self.guest_groups)
        else:
            layout.addWidget(QLabel("Invités : liste historique utilisée tant que la base n'a pas été alimentée dans « Invités et groupes »."))
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary, 1)
        if not profiles.get("available"):
            layout.addWidget(QLabel("Les profils sont indisponibles ; les réglages actuels peuvent être conservés."))
        actions = QHBoxLayout()
        layout.addLayout(actions)
        cancel = BigButton("Annuler", "secondary")
        self.start = BigButton("Vérifier et démarrer", "primary")
        for button in (cancel, self.start):
            button.setMinimumHeight(px(50))
            actions.addWidget(button)
        cancel.clicked.connect(self.reject)
        self.start.clicked.connect(self.start_event)
        self.start.setEnabled(bool(self.snapshot["themes"]))
        self.profile.currentIndexChanged.connect(self.update_summary)
        self.update_summary()

    def body(self):
        profile = self.profile.currentData()
        theme = self.theme.currentData()
        body = {"operation": "eventPrepareStart", "name": self.name.text(),
                "theme": theme["id"] if theme else "", "profileId": profile["id"] if profile else "",
                "profileRevision": profile["revision"] if profile else "", "expected": self.snapshot["expected"]}
        if self.directory["enabled"]:
            body["guests"] = {"mode": "all" if self.all_guests.isChecked() else "groups",
                "groupIds": [self.guest_groups.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.guest_groups.count())
                             if self.guest_groups.item(i).checkState() == Qt.CheckState.Checked], "revision": self.directory["revision"]}
        return body

    def update_summary(self):
        profile = self.profile.currentData()
        values = profile["values"] if profile else self.snapshot["expected"]["values"]
        rows = [f"{label} : {('activé' if value else 'désactivé') if type(value) is bool else value}"
                for key, label in PROFILE_LABELS.items() for value in [values[key]]]
        note = "\nRéglages caméra associés : à rappeler séparément depuis les profils." if profile and "camera" in profile else ""
        self.summary.setText("Déroulement au démarrage :\n" + "\n".join(rows) + note
                             + ("\nAucun thème installé disponible." if not self.snapshot["themes"] else ""))

    def start_event(self):
        body = self.body()
        try:
            plan = self.service.plan_event(body)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Préparation d’événement", str(exc))
            return
        active = self.service._events.active_event()
        lines = [f"Événement : {plan['name']}", f"Thème : {plan['theme']['name']}",
                 "Profil : " + (plan["profile"]["name"] if plan["profile"] else "réglages actuels conservés")]
        if active:
            lines.append(f"L’événement « {active.name} » sera clôturé. Ses médias seront conservés.")
        if "guests" in body:
            selected = body["guests"]
            lines.append("Invités : " + ("toute la base au démarrage" if selected["mode"] == "all" else
                ", ".join(g["name"] for g in self.directory["groups"] if g["id"] in selected["groupIds"]) or "liste vide"))
        lines.append("Le thème et le déroulement s'appliqueront aux prochaines prises. La caméra ne sera pas rappelée automatiquement.")
        box = QMessageBox(QMessageBox.Icon.Question, "Démarrer cet événement ?", "\n\n".join(lines), parent=self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        if box.exec() != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.start_prepared_event(body)
        except Exception as exc:
            QMessageBox.warning(self, "Préparation d’événement", str(exc))
            return
        self.accept()
