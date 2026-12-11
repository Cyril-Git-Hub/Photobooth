"""Shared SQLite directory editor and active-event roster tools."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout)

from ..core.guests import Guest, GuestListError
from .scale import px


class PersonDialog(QDialog):
    def __init__(self, groups, item=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Modifier la fiche" if item else "Nouvelle personne")
        self.resize(px(620), px(580))
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        values = item["values"] if item else {}
        self.fields = {}
        for key, label in (("first_name", "Prénom"), ("last_name", "Nom"), ("pseudo", "Pseudo"), ("email", "Mail")):
            edit = QLineEdit(values.get(key, ""))
            edit.setMaxLength(254 if key == "email" else 80)
            form.addRow(label, edit)
            self.fields[key] = edit
        self.sex = QComboBox()
        for label, value in (("Non renseigné", ""), ("Masculin", "M"), ("Féminin", "F")):
            self.sex.addItem(label, value)
        self.sex.setCurrentIndex(max(0, self.sex.findData(values.get("sex", ""))))
        form.addRow("Couleur de fiche / sexe", self.sex)
        layout.addWidget(QLabel("Groupes de cette personne (plusieurs possibles)"))
        self.groups = QListWidget()
        for group in groups:
            row = QListWidgetItem(group["name"])
            row.setData(Qt.ItemDataRole.UserRole, group["id"])
            row.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            row.setCheckState(Qt.CheckState.Checked if item and group["id"] in item["groupIds"] else Qt.CheckState.Unchecked)
            self.groups.addItem(row)
        layout.addWidget(self.groups, 1)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        for label, action in (("Annuler", self.reject), ("Enregistrer", self.accept)):
            button = QPushButton(label)
            button.setMinimumHeight(px(48))
            button.clicked.connect(action)
            actions.addWidget(button)

    def values(self):
        return {**{key: widget.text() for key, widget in self.fields.items()}, "sex": self.sex.currentData()}

    def group_ids(self):
        return [self.groups.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.groups.count())
                if self.groups.item(i).checkState() == Qt.CheckState.Checked]


class GuestDirectoryDialog(QDialog):
    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service, self.offset, self.page = service, 0, {}
        self.sort_column, self.sort_descending = 0, False
        self.event = service._events.active_event()
        self.setWindowTitle("Invités, groupes et liste de l'événement")
        self.resize(px(1050), px(730))
        layout = QVBoxLayout(self)
        hint = QLabel("Une fiche par personne, plusieurs groupes possibles. Les listes d'événements restent indépendantes des groupes.\n"
                      "Importe le tableur existant si tu veux retrouver ses contacts dans la base. Il ne sera pas modifié.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        filters = QHBoxLayout()
        layout.addLayout(filters)
        self.query = QLineEdit()
        self.query.setPlaceholderText("Nom, prénom, pseudo ou mail")
        self.query.setMaxLength(120)
        filters.addWidget(self.query, 1)
        self.group = QComboBox()
        filters.addWidget(self.group)
        self.only_event = QCheckBox("Participants uniquement")
        self.only_event.setEnabled(self.event is not None)
        filters.addWidget(self.only_event)
        self.add_button(filters, "Rechercher / actualiser", self.search)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Personne", "Mail", "Dans l'événement"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        header.setStyleSheet("QHeaderView::section { background-color: #e2e8f0; color: #172033; padding: 8px; border: 1px solid #94a3b8; }")
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        header.setSortIndicator(0, Qt.SortOrder.AscendingOrder)
        header.setToolTip("Cliquer pour trier tous les résultats ; cliquer à nouveau pour inverser l'ordre.")
        header.sectionClicked.connect(self.sort_by)
        layout.addWidget(self.table, 1)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.add_button(actions, "Nouvelle personne", lambda: self.person())
        self.add_button(actions, "Modifier la fiche", lambda: self.person(self.selected()) if self.selected() else None)
        self.add_button(actions, "Supprimer la fiche", self.person_delete)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.add_button(actions, "Nouveau groupe", lambda: self.group_edit())
        self.add_button(actions, "Renommer le groupe", lambda: self.group_edit(self.group.currentData()))
        self.add_button(actions, "Supprimer le groupe", self.group_delete)
        roster = QHBoxLayout()
        layout.addLayout(roster)
        self.add_button(roster, "Ajouter à l'événement", lambda: self.event_person(True)).setEnabled(self.event is not None)
        self.add_button(roster, "Retirer de l'événement", lambda: self.event_person(False)).setEnabled(self.event is not None)
        self.add_button(roster, "Ajouter le groupe à l'événement", self.add_group).setEnabled(self.event is not None)
        self.add_button(roster, "Composer la liste", self.compose).setEnabled(self.event is not None)
        footer = QHBoxLayout()
        layout.addLayout(footer)
        self.previous = self.add_button(footer, "Précédent", lambda: self.navigate(-20))
        self.next = self.add_button(footer, "Suivant", lambda: self.navigate(20))
        self.add_button(footer, "Importer un tableur", self.import_file)
        self.add_button(footer, "Fermer", self.accept)
        self.query.returnPressed.connect(self.search)
        self.only_event.toggled.connect(self.search)
        self.refresh()

    @staticmethod
    def add_button(layout, label, action):
        button = QPushButton(label)
        button.setMinimumHeight(px(46))
        button.clicked.connect(action)
        layout.addWidget(button)
        return button

    def search(self):
        self.offset = 0
        self.refresh()

    def navigate(self, delta):
        self.offset = max(0, self.offset + delta)
        self.refresh()

    def sort_by(self, column):
        self.sort_descending = not self.sort_descending if column == self.sort_column else False
        self.sort_column = column
        self.table.horizontalHeader().setSortIndicator(column,
            Qt.SortOrder.DescendingOrder if self.sort_descending else Qt.SortOrder.AscendingOrder)
        self.search()

    def refresh(self):
        group_id = self.group.currentData() or ""
        if group_id not in {g["id"] for g in self.service.directory().summary()["groups"]}:
            group_id = ""
        self.page = self.service.directory().page(self.query.text(), self.offset, group_id,
            self.event.id if self.event else "", self.only_event.isChecked(),
            sort=("name", "email", "event")[self.sort_column], descending=self.sort_descending)
        if self.offset and self.offset >= self.page["total"]:
            self.offset = max(0, ((self.page["total"] - 1) // 20) * 20)
            self.refresh()
            return
        self.group.clear()
        self.group.addItem("Tous les groupes", "")
        for group in self.page["groups"]:
            self.group.addItem(f"{group['name']} ({group['count']})", group["id"])
        self.group.setCurrentIndex(max(0, self.group.findData(group_id)))
        self.table.setRowCount(len(self.page["items"]))
        for row, item in enumerate(self.page["items"]):
            values = item["values"]
            for col, value in enumerate((Guest(**values).display_name, values["email"], "Oui" if item["inEvent"] else "")):
                cell = QTableWidgetItem(value)
                cell.setData(Qt.ItemDataRole.UserRole, item["id"])
                self.table.setItem(row, col, cell)
        self.table.resizeColumnsToContents()
        self.previous.setEnabled(self.offset > 0)
        self.next.setEnabled(self.offset + 20 < self.page["total"])
        self.status.setText(f"{self.page['personCount']} personne(s) en base · {self.page['total']} résultat(s) · "
            + (f"{self.event.name} : {self.page['eventCount']} participant(s)" if self.event else "Aucun événement actif")
            + ("" if self.page["enabled"] else " · Import/création nécessaire ; la liste historique reste utilisée."))

    def selected(self):
        row = self.table.currentRow()
        cell = self.table.item(row, 0)
        return next((item for item in self.page["items"] if cell and item["id"] == cell.data(Qt.ItemDataRole.UserRole)), None)

    def execute(self, operation, **values):
        try:
            self.service.directory_operation({"operation": operation, "expectedRevision": self.page["revision"], **values})
        except Exception as exc:
            QMessageBox.warning(self, "Invités", str(exc))
            return False
        self.refresh()
        return True

    def person(self, item=None):
        dialog = PersonDialog(self.page["groups"], item, self)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            if self.execute("personSave", personId=item["id"] if item else "", values=dialog.values(), groupIds=dialog.group_ids()):
                return

    def group_edit(self, group_id=""):
        item = next((g for g in self.page["groups"] if g["id"] == group_id), None)
        if group_id and item is None:
            return
        name, ok = QInputDialog.getText(self, "Groupe", "Nom du groupe", text=item["name"] if item else "")
        if ok:
            self.execute("groupSave", groupId=group_id or "", name=name)

    def person_delete(self):
        item = self.selected()
        if item and QMessageBox.question(self, "Supprimer la fiche ?",
                "Retirer cette personne de la base, de ses groupes et de l'événement actif ? "
                "Les anciens événements, photos, vidéos et envois seront conservés.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.execute("personDelete", personId=item["id"])

    def group_delete(self):
        group_id = self.group.currentData()
        if group_id and QMessageBox.question(self, "Supprimer le groupe ?", "Les personnes et listes d'événements seront conservées.") == QMessageBox.StandardButton.Yes:
            self.execute("groupDelete", groupId=group_id)

    def event_person(self, present):
        item = self.selected()
        if item and self.event:
            self.execute("eventGuest", eventId=self.event.id, personId=item["id"], present=present)

    def add_group(self):
        group_id = self.group.currentData()
        if self.event and group_id:
            self.execute("eventGuestsCompose", eventId=self.event.id, mode="groups", groupIds=[group_id], merge=True)

    def compose(self):
        if not self.event:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Composer la liste de l'événement")
        dialog.resize(px(580), px(520))
        layout = QVBoxLayout(dialog)
        all_people = QCheckBox("Toute la base")
        layout.addWidget(all_people)
        choices = QListWidget()
        for group in self.page["groups"]:
            row = QListWidgetItem(group["name"])
            row.setData(Qt.ItemDataRole.UserRole, group["id"])
            row.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            row.setCheckState(Qt.CheckState.Unchecked)
            choices.addItem(row)
        layout.addWidget(choices)
        all_people.toggled.connect(lambda checked: choices.setEnabled(not checked))
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.add_button(actions, "Annuler", dialog.reject)
        self.add_button(actions, "Vérifier", dialog.accept)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if QMessageBox.question(self, "Remplacer la liste ?", "Remplacer les participants de l'événement actif par cette sélection ? Sans groupe coché, la liste sera vide. Les autres événements restent inchangés.") != QMessageBox.StandardButton.Yes:
            return
        ids = [choices.item(i).data(Qt.ItemDataRole.UserRole) for i in range(choices.count())
               if choices.item(i).checkState() == Qt.CheckState.Checked]
        self.execute("eventGuestsCompose", eventId=self.event.id, mode="all" if all_people.isChecked() else "groups", groupIds=ids, merge=False)

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Importer des invités", str(self.service._config.fichier_invites), "Tableurs (*.xlsx *.xls *.ods)")
        if not path or QMessageBox.question(self, "Importer les contacts ?", "Ajouter les fiches du fichier à la base ? Seules les lignes strictement identiques seront ignorées. Le fichier sera conservé.") != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service._require_profile_home()
            from pathlib import Path
            count, skipped = self.service.directory().import_file(Path(path), self.page["revision"])
        except (ValueError, OSError, GuestListError) as exc:
            QMessageBox.warning(self, "Import", str(exc))
            return
        self.refresh()
        self.status.setText(f"{count} fiche(s) ajoutée(s), {skipped} ligne(s) identique(s) ignorée(s).")
