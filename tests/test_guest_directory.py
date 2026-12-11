from contextlib import closing
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.config import Config
from app.core.admin_settings import AdminSettingsService
from app.core.events import EventStore
from app.core.guest_directory import GuestDirectory, event_guests
from app.core.guests import Guest


class GuestDirectoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.cfg = Config.load(base_dir=Path(temporary.name))
        self.events = EventStore(self.cfg)
        self.store = GuestDirectory(self.events)
        self.allowed = True
        self.service = AdminSettingsService(self.cfg, events=self.events, event_changes_allowed=lambda: self.allowed)

    def operation(self, operation, **values):
        return self.service.apply_mobile({"operation": operation, "expectedRevision": self.store.summary()["revision"], **values})

    def group(self, name):
        self.operation("groupSave", groupId="", name=name)
        return next(g["id"] for g in self.store.summary()["groups"] if g["name"] == name)

    def person(self, first="Alice", email="", groups=None):
        before = {p["id"] for p in self.store.page(query=first)["items"]}
        self.operation("personSave", personId="", values={"first_name": first, "last_name": "Durand", "pseudo": first,
            "email": email, "sex": ""}, groupIds=groups or [])
        return next(p for p in self.store.page(query=first)["items"] if p["id"] not in before)

    def compose(self, event, groups, merge=False):
        self.operation("eventGuestsCompose", eventId=event.id, mode="groups", groupIds=groups, merge=merge)

    def test_person_deletion_preserves_closed_events_and_removes_current_memberships(self):
        group = self.group("Amis")
        person = self.person(email="shared@example.com", groups=[group])
        other = self.person("Bob", email="shared@example.com", groups=[group])
        closed = self.events.start_event()
        self.compose(closed, [group])
        active = self.events.start_event()
        self.compose(active, [group])
        self.operation("personDelete", personId=person["id"])
        self.assertEqual(self.store.summary()["personCount"], 1)
        self.assertEqual(self.store.summary()["groups"][0]["count"], 1)
        self.assertEqual([p["id"] for p in self.store.page()["items"]], [other["id"]])
        self.assertEqual([g.first_name for g in self.store.guests(active.id)], ["Bob"])
        self.assertEqual([g.first_name for g in self.store.guests(closed.id)], ["Alice", "Bob"])
        self.operation("eventGuestsCompose", eventId=active.id, mode="all", groupIds=[], merge=False)
        self.assertEqual([g.first_name for g in self.store.guests(active.id)], ["Bob"])

    def test_deletion_freezes_implicit_history_and_does_not_restore_tableur_fallback(self):
        person = self.person()
        closed = self.events.start_event()
        active = self.events.start_event()
        self.operation("personDelete", personId=person["id"])
        self.assertEqual([g.first_name for g in self.store.guests(closed.id)], ["Alice"])
        self.assertEqual(self.store.guests(active.id), [])
        with patch("app.core.guest_directory.load_guests") as reader:
            self.assertEqual(event_guests(self.cfg, self.events), [])
            reader.assert_not_called()
        with patch("app.core.guest_directory.load_guests", return_value=[Guest(**person["values"])]):
            self.assertEqual(self.store.import_file(self.cfg.fichier_invites, self.store.summary()["revision"]), (0, 1))
        self.assertEqual(self.store.summary()["personCount"], 0)
        replacement = self.person()
        self.assertNotEqual(replacement["id"], person["id"])

    def test_deletion_rejects_stale_busy_missing_and_deleted_person_writes(self):
        person = self.person()
        revision = self.store.summary()["revision"]
        self.group("Amis")
        with self.assertRaises(ValueError):
            self.service.apply_mobile({"operation": "personDelete", "personId": person["id"], "expectedRevision": revision})
        self.allowed = False
        with self.assertRaises(ValueError):
            self.operation("personDelete", personId=person["id"])
        self.allowed = True
        self.assertEqual(self.store.summary()["personCount"], 1)
        self.operation("personDelete", personId=person["id"])
        event = self.events.start_event()
        for operation, values in (("personDelete", {"personId": person["id"]}),
                ("personDelete", {"personId": "f" * 32}),
                ("personSave", {"personId": person["id"], "values": person["values"], "groupIds": []}),
                ("eventGuest", {"eventId": event.id, "personId": person["id"], "present": True})):
            before = self.store.summary()["revision"]
            with self.subTest(operation=operation, values=values), self.assertRaises(ValueError):
                self.operation(operation, **values)
            self.assertEqual(self.store.summary()["revision"], before)

    def test_existing_two_column_database_migrates_without_losing_people(self):
        person = self.person()
        with closing(self.events._connect()) as db, db:
            db.execute("ALTER TABLE people DROP COLUMN deleted")
        migrated = GuestDirectory(self.events)
        self.assertEqual(migrated.page()["items"][0]["id"], person["id"])
        self.person("Bob")
        self.assertEqual(migrated.summary()["personCount"], 2)

    def test_global_sort_is_applied_before_pagination_with_stable_identity(self):
        for index in range(25):
            self.person(f"Person {index:02d}", email=f"{24-index:02d}@example.com")
        first = self.store.page(sort="email")
        last = self.store.page(offset=20, sort="email")
        self.assertEqual(first["items"][0]["values"]["first_name"], "Person 24")
        self.assertEqual(last["items"][-1]["values"]["first_name"], "Person 00")
        self.assertEqual(self.store.page(sort="email", descending=True)["items"][0]["id"], last["items"][-1]["id"])
        event = self.events.start_event()
        person = first["items"][0]
        self.operation("eventGuestsCompose", eventId=event.id, mode="groups", groupIds=[], merge=False)
        self.operation("eventGuest", eventId=event.id, personId=person["id"], present=True)
        self.assertEqual(self.store.page(event_id=event.id, sort="event", descending=True)["items"][0]["id"], person["id"])

    def test_pc_header_sort_and_confirmed_delete_use_the_selected_identity(self):
        from PyQt6.QtWidgets import QApplication, QMessageBox
        from app.ui.guest_directory_dialog import GuestDirectoryDialog
        self.app = QApplication.instance() or QApplication([])
        first = self.person("Alice", "z@example.com")
        second = self.person("Bob", "a@example.com")
        dialog = GuestDirectoryDialog(self.service)
        self.addCleanup(dialog.close)
        dialog.table.horizontalHeader().sectionClicked.emit(1)
        dialog.table.selectRow(0)
        self.assertEqual(dialog.selected()["id"], second["id"])
        with patch("app.ui.guest_directory_dialog.QMessageBox.question", return_value=QMessageBox.StandardButton.No):
            dialog.person_delete()
        self.assertEqual(self.store.summary()["personCount"], 2)
        with patch("app.ui.guest_directory_dialog.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
            dialog.person_delete()
        self.assertEqual(dialog.page["items"][0]["id"], first["id"])
        dialog.table.horizontalHeader().sectionClicked.emit(1)
        self.assertTrue(dialog.sort_descending)

    def test_shared_people_across_groups_and_events_are_deduplicated_by_id(self):
        family, friends = self.group("Famille"), self.group("Amis")
        alice = self.person(groups=[family, friends])
        self.person("Bob", groups=[friends])
        first = self.events.start_event()
        self.compose(first, [family, friends])
        self.assertEqual(len(self.store.guests(first.id)), 2)
        second = self.events.start_event()
        self.compose(second, [family])
        self.assertEqual([g.first_name for g in self.store.guests(second.id)], ["Alice"])
        self.assertEqual(len(self.store.guests(first.id)), 2)
        self.assertEqual(GuestDirectory(EventStore(self.cfg)).summary()["personCount"], 2)

    def test_shared_email_and_homonyms_are_distinct_people_and_id_survives_email_edit(self):
        first = self.person("Alice", "family@example.com")
        second = self.person("Alice", "family@example.com")
        self.assertNotEqual(first["id"], second["id"])
        self.operation("personSave", personId=first["id"], values={**first["values"], "email": "new@example.com"}, groupIds=[])
        rows = self.store.page()["items"]
        self.assertEqual({p["id"] for p in rows}, {first["id"], second["id"]})
        self.assertEqual({p["values"]["email"] for p in rows}, {"family@example.com", "new@example.com"})

    def test_group_changes_and_deletion_leave_event_rosters_unchanged(self):
        group = self.group("Amis")
        person = self.person(groups=[group])
        event = self.events.start_event()
        self.compose(event, [group])
        self.operation("personSave", personId=person["id"], values=person["values"], groupIds=[])
        self.assertEqual(self.store.summary()["groups"][0]["count"], 0)
        self.assertEqual(len(self.store.guests(event.id)), 1)
        self.operation("groupDelete", groupId=group)
        self.assertEqual(len(self.store.guests(event.id)), 1)
        self.assertEqual(self.store.summary()["personCount"], 1)

    def test_individual_add_remove_and_explicit_empty_event_do_not_change_groups(self):
        group = self.group("Amis")
        person = self.person(groups=[group])
        event = self.events.start_event()
        self.compose(event, [])
        self.assertEqual(self.store.guests(event.id), [])
        self.operation("eventGuest", eventId=event.id, personId=person["id"], present=True)
        self.assertEqual(len(self.store.guests(event.id)), 1)
        self.operation("eventGuest", eventId=event.id, personId=person["id"], present=False)
        self.assertEqual(self.store.guests(event.id), [])
        self.assertEqual(self.store.summary()["groups"][0]["count"], 1)

    def test_first_individual_exclusion_preserves_other_implicit_participants(self):
        first, second = self.person("Alice"), self.person("Bob")
        event = self.events.start_event()
        self.assertTrue(all(p["inEvent"] for p in self.store.page(event_id=event.id)["items"]))
        self.operation("eventGuest", eventId=event.id, personId=first["id"], present=False)
        self.assertEqual([g.first_name for g in self.store.guests(event.id)], ["Bob"])

    def test_contact_correction_updates_active_event_but_preserves_closed_event_snapshot(self):
        person = self.person(email="old@example.com")
        first = self.events.start_event()
        self.operation("eventGuestsCompose", eventId=first.id, mode="all", groupIds=[], merge=False)
        second = self.events.start_event()
        self.operation("eventGuestsCompose", eventId=second.id, mode="all", groupIds=[], merge=False)
        self.operation("personSave", personId=person["id"], values={**person["values"], "email": "new@example.com"}, groupIds=[])
        self.assertEqual(self.store.guests(first.id)[0].email, "old@example.com")
        self.assertEqual(self.store.guests(second.id)[0].email, "new@example.com")
        with self.assertRaises(ValueError):
            self.operation("eventGuest", eventId=first.id, personId=person["id"], present=False)

    def test_stale_writes_busy_guards_and_invalid_data_are_rejected_without_partial_changes(self):
        person = self.person()
        old_revision = self.store.summary()["revision"]
        self.group("Famille")
        with self.assertRaises(ValueError):
            self.service.apply_mobile({"operation": "groupSave", "name": "Amis", "groupId": "", "expectedRevision": old_revision})
        self.allowed = False
        with self.assertRaises(ValueError):
            self.operation("groupSave", name="Amis", groupId="")
        # Owner reads remain possible during an active guest passage.
        result = self.service.apply_mobile({"operation": "directoryRead", "query": "alice", "offset": 0, "groupId": "", "eventId": ""})
        self.assertEqual(result.data["total"], 1)
        self.allowed = True
        for invalid in ({**person["values"], "email": "invalid"}, {**person["values"], "first_name": "x\ny"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.operation("personSave", personId=person["id"], values=invalid, groupIds=[])
        self.assertEqual(self.store.page()["items"][0]["values"], person["values"])

    def test_import_adds_only_missing_exact_rows_and_does_not_modify_source(self):
        guests = [Guest("Durand", "Alice", "family@example.com"), Guest("Durand", "Bob", "family@example.com")]
        path = self.cfg.fichier_invites
        path.write_bytes(b"source stays intact")
        with patch("app.core.guest_directory.load_guests", return_value=guests):
            self.assertEqual(self.store.import_file(path, self.store.summary()["revision"]), (2, 0))
            self.assertEqual(self.store.import_file(path, self.store.summary()["revision"]), (0, 2))
        self.assertEqual(path.read_bytes(), b"source stays intact")
        self.assertEqual(self.store.summary()["personCount"], 2)

    def test_event_guest_source_switches_after_explicit_import_or_creation(self):
        legacy = [Guest("Legacy", "Person")]
        with patch("app.core.guest_directory.load_guests", return_value=legacy) as reader:
            self.assertEqual(event_guests(self.cfg, self.events), legacy)
            self.person()
            self.assertEqual(event_guests(self.cfg, self.events)[0].first_name, "Alice")
            reader.assert_called_once()

    def test_paged_accent_search_filters_and_snapshot_do_not_export_contact_list(self):
        for index in range(25):
            self.person(f"Léa {index:02d}")
        page = self.store.page("lea")
        self.assertEqual(page["total"], 25)
        self.assertEqual(len(page["items"]), 20)
        self.assertEqual(len(self.store.page("LÉA", offset=20)["items"]), 5)
        self.assertNotIn("Léa", json.dumps(self.service.snapshot(), ensure_ascii=False))

    def test_prepared_start_materializes_groups_atomically_and_rejects_stale_directory(self):
        folder = self.cfg.dossier_themes / "classique"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "theme.ini").write_text("[theme]\nnom=Classique\n")
        group = self.group("Amis")
        self.person(groups=[group])
        body = {"operation": "eventPrepareStart", "name": "Test", "theme": "classique", "profileId": "", "profileRevision": "",
                "expected": self.service.event_preparation_snapshot()["expected"],
                "guests": {"mode": "groups", "groupIds": [group], "revision": self.store.summary()["revision"]}}
        self.person("Bob")
        with self.assertRaises(ValueError):
            self.service.start_prepared_event(body)
        self.assertIsNone(self.events.active_event())
        body["guests"]["revision"] = self.store.summary()["revision"]
        event = self.service.start_prepared_event(body)
        self.assertEqual([g.first_name for g in self.store.guests(event.id)], ["Alice"])
        self.person("Charlie", groups=[group])
        self.assertEqual([g.first_name for g in self.store.guests(event.id)], ["Alice"])

    def test_owner_queue_allows_paged_reads_but_blocks_writes_while_pc_admin_is_open(self):
        from concurrent.futures import Future
        import time
        from app.core.admin_server import AdminServer
        self.person()
        server = AdminServer()
        server._server = object()
        try:
            for body, allowed in (({"operation": "directoryRead", "query": "", "offset": 0, "groupId": "", "eventId": ""}, True),
                    ({"operation": "groupSave", "groupId": "", "name": "Amis", "expectedRevision": self.store.summary()["revision"]}, False)):
                result = Future()
                server.jobs.put((server._generation, time.monotonic() + 10, body, result))
                server.drain(self.service, local_admin_open=True)
                if allowed:
                    self.assertEqual(result.result()["directoryPage"]["total"], 1)
                else:
                    with self.assertRaises(ValueError):
                        result.result()
        finally:
            server._server = None

    def test_guest_selection_and_challenge_wheel_follow_active_event_and_do_not_fall_back_on_empty_roster(self):
        from types import SimpleNamespace
        from app.ui.screens.guest_select import GuestSelectScreen
        from app.ui.screens.challenge import ChallengeScreen
        group = self.group("Amis")
        self.person("Alice", groups=[group])
        self.person("Bob")
        event = self.events.start_event()
        self.compose(event, [group])
        screen = SimpleNamespace(nav=SimpleNamespace(events=self.events), config=self.cfg,
                                 session=SimpleNamespace(guest_from_list=False, guest_pseudo=""))
        GuestSelectScreen._load_if_needed(screen)
        ChallengeScreen._load_wheel_guests(screen)
        self.assertEqual([g.first_name for g in screen._guests], ["Alice"])
        self.assertEqual([g.first_name for g in screen._wheel_guests], ["Alice"])
        self.compose(event, [])
        GuestSelectScreen._load_if_needed(screen)
        ChallengeScreen._load_wheel_guests(screen)
        self.assertEqual(screen._guests, [])
        self.assertEqual(screen._wheel_guests, [])

    def test_pc_editor_creates_a_person_with_group_membership_and_adjusts_event_roster(self):
        from PyQt6.QtWidgets import QApplication, QDialog
        from PyQt6.QtCore import Qt
        from app.ui.guest_directory_dialog import GuestDirectoryDialog, PersonDialog
        self.app = QApplication.instance() or QApplication([])
        group = self.group("Amis")
        event = self.events.start_event()
        dialog = GuestDirectoryDialog(self.service)
        self.addCleanup(dialog.close)
        form = PersonDialog(self.store.summary()["groups"], parent=dialog)
        self.addCleanup(form.close)
        form.fields["first_name"].setText("Alice")
        form.fields["email"].setText("alice@example.com")
        form.groups.item(0).setCheckState(Qt.CheckState.Checked)
        with patch("app.ui.guest_directory_dialog.PersonDialog", return_value=form), patch.object(form, "exec", return_value=QDialog.DialogCode.Accepted):
            dialog.person()
        self.assertEqual(dialog.table.rowCount(), 1)
        self.assertEqual(self.store.summary()["groups"][0]["count"], 1)
        dialog.table.selectRow(0)
        dialog.event_person(False)
        self.assertEqual(self.store.guests(event.id), [])
        dialog.event_person(True)
        self.assertEqual(self.store.guests(event.id)[0].email, "alice@example.com")


if __name__ == "__main__":
    unittest.main()
