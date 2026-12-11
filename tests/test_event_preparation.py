import copy
from contextlib import closing
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox

from app.config import Config
from app.core.admin_library import AdminLibrary
from app.core.admin_settings import AdminSettingsService
from app.core.events import EventStore
from app.core.themes import installed_themes
from app.ui.event_preparation_dialog import EventPreparationDialog


class EventPreparationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.cfg = Config.load(base_dir=self.root)
        for identifier, name in (("classique", "Classique"), ("fete", "Fête")):
            folder = self.cfg.dossier_themes / identifier
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "theme.ini").write_text(f"[theme]\nnom = {name}\n", encoding="utf-8")
        self.events = EventStore(self.cfg)
        self.allowed = True
        self.theme, self.sound, self.features = Mock(), Mock(), Mock()
        self.service = AdminSettingsService(self.cfg, self.sound, self.events,
            event_changes_allowed=lambda: self.allowed, theme_applier=self.theme, feature_applier=self.features)

    def profile(self, **overrides):
        values = {**self.service.routine_values(), "countdownSeconds": 2, "poses": 3, **overrides}
        return self.service._profiles().save("Salle habituelle", values)

    def body(self, profile=None):
        return {"operation": "eventPrepareStart", "name": " Anniversaire de Julie ", "theme": "fete",
                "profileId": profile["id"] if profile else "", "profileRevision": profile["revision"] if profile else "",
                "expected": copy.deepcopy(self.service.event_preparation_snapshot()["expected"])}

    def test_theme_and_profile_are_applied_together_and_recorded_without_touching_old_media(self):
        previous = self.events.start_event()
        photo = self.root / "original.jpg"
        photo.write_bytes(b"old original")
        self.events.record_media(previous.id, photo, "single")
        profile = self.profile(gif=not self.cfg.gif_actif)
        with patch("app.config.os.replace", wraps=os.replace) as replace:
            event = self.service.start_prepared_event(self.body(profile))
        self.assertEqual(replace.call_count, 1)
        self.assertEqual(event.name, "Anniversaire de Julie")
        self.assertEqual(self.cfg.theme, "fete")
        self.assertEqual(self.service.routine_values(), profile["values"])
        self.assertEqual(Config.load(base_dir=self.root).theme, "fete")
        self.assertEqual(event.preparation["profile"], profile)
        self.assertEqual(self.events.active_event(), event)
        self.assertFalse(next(e for e in self.events.list_events() if e.id == previous.id).active)
        self.assertEqual(self.events.media_for_event(previous.id)[0].path, photo.resolve())
        self.assertEqual(photo.read_bytes(), b"old original")
        self.theme.assert_called_once_with()
        self.features.assert_called_once_with({"gif"})
        self.sound.assert_called_once_with(profile["values"]["soundActive"], profile["values"]["soundVolume"])

    def test_no_profile_preserves_routine_and_history_does_not_apply_anything(self):
        values = self.service.routine_values()
        event = self.service.start_prepared_event(self.body())
        self.assertEqual(self.service.routine_values(), values)
        self.assertIsNone(event.preparation["profile"])
        self.theme.reset_mock()
        before = self.cfg.config_path.read_bytes()
        snapshot = AdminLibrary(self.cfg, EventStore(self.cfg)).list_events()
        self.assertEqual(snapshot["items"][0]["preparation"]["theme"]["id"], "fete")
        self.assertEqual(self.cfg.config_path.read_bytes(), before)
        self.theme.assert_not_called()
        self.sound.assert_not_called()

    def test_later_profile_changes_do_not_change_saved_evening_or_camera_snapshot(self):
        profile = self.profile()
        camera = {"zoom": 1.5, "exposureEv": -.5, "antiBanding": "auto", "flash": "off", "sequenceConsistency": True}
        profile = self.service._profiles().save(profile["name"], profile["values"], profile["id"], profile["revision"], camera)
        event = self.service.start_prepared_event(self.body(profile))
        self.service._profiles().save("Autre nom", {**profile["values"], "poses": 5}, profile["id"], profile["revision"])
        restored = EventStore(self.cfg).active_event()
        self.assertEqual(restored.preparation, event.preparation)
        self.assertEqual(restored.preparation["profile"]["camera"], camera)
        self.events.end_event()
        self.assertEqual(self.events.list_events()[0].preparation, event.preparation)

    def test_stale_settings_event_profile_or_busy_state_refuse_before_writing(self):
        profile = self.profile()
        body = self.body(profile)
        before = self.cfg.config_path.read_bytes()
        self.allowed = False
        with self.assertRaisesRegex(ValueError, "accueil"):
            self.service.start_prepared_event(body)
        self.allowed = True
        self.service._profiles().save(profile["name"], profile["values"], profile["id"], profile["revision"])
        with self.assertRaises(ValueError):
            self.service.start_prepared_event(body)
        self.assertEqual(self.cfg.config_path.read_bytes(), before)
        self.assertIsNone(self.events.active_event())
        body = self.body()
        self.events.start_event()
        with self.assertRaisesRegex(ValueError, "changé"):
            self.service.start_prepared_event(body)
        body = self.body()
        self.service.set_countdown(1 if self.cfg.duree_decompte != 1 else 2)
        with self.assertRaisesRegex(ValueError, "changé"):
            self.service.start_prepared_event(body)

    def test_replayed_start_cannot_create_a_second_evening(self):
        body = self.body()
        self.service.apply_mobile(body)
        with self.assertRaises(ValueError):
            self.service.apply_mobile(body)
        self.assertEqual(len(self.events.list_events()), 1)

    def test_invalid_names_theme_and_backup_configuration_do_not_close_current_evening(self):
        previous = self.events.start_event()
        body = self.body()
        for overrides in ({"name": " "}, {"name": "x\ny"}, {"name": "x" * 81},
                          {"theme": "../../private"}, {"theme": "missing"}, {"profileId": False}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                self.service.start_prepared_event({**body, **overrides})
        self.cfg.sauvegarde_active = False
        with self.assertRaisesRegex(ValueError, "sauvegarde"):
            self.service.start_prepared_event(self.body(self.profile(backup=True)))
        self.assertEqual(self.events.active_event(), previous)

    def test_configuration_write_failure_rolls_back_event_transaction(self):
        previous = self.events.start_event()
        before = self.cfg.config_path.read_bytes()
        with patch.object(self.cfg, "save_routine_profile", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                self.service.start_prepared_event(self.body())
        self.assertEqual(self.events.active_event(), previous)
        self.assertEqual(len(self.events.list_events()), 1)
        self.assertEqual(self.cfg.config_path.read_bytes(), before)
        self.theme.assert_not_called()

    def test_database_commit_failure_restores_configuration_and_active_evening(self):
        previous = self.events.start_event()
        body = self.body(self.profile())
        old_values, old_theme = self.service.routine_values(), self.cfg.theme
        original_connect = self.events._connect
        class FailCommit:
            def __init__(self):
                self.connection = original_connect()
            def __getattr__(self, name):
                return getattr(self.connection, name)
            def __enter__(self):
                return self
            def __exit__(self, kind, value, trace):
                self.connection.rollback()
                if kind is None:
                    raise sqlite3.OperationalError("commit failure")
                return False
        with patch.object(self.events, "_connect", side_effect=FailCommit):
            with self.assertRaises(sqlite3.OperationalError):
                self.service.start_prepared_event(body)
        self.assertEqual(self.events.active_event(), previous)
        self.assertEqual(len(self.events.list_events()), 1)
        self.assertEqual(self.cfg.theme, old_theme)
        self.assertEqual(self.service.routine_values(), old_values)
        self.assertEqual(Config.load(base_dir=self.root).theme, old_theme)
        self.theme.assert_not_called()

    def test_existing_database_is_migrated_without_inventing_historical_choices(self):
        cfg = Config.load(base_dir=self.root / "legacy")
        cfg.dossier_donnees.mkdir(exist_ok=True, parents=True)
        with closing(sqlite3.connect(cfg.dossier_donnees / "soirees.sqlite3")) as connection, connection:
            connection.execute("CREATE TABLE events (id TEXT PRIMARY KEY, name TEXT, started_at REAL, active INTEGER)")
            connection.execute("INSERT INTO events VALUES (?, ?, ?, ?)", ("a" * 32, "Ancienne soirée", 1234, 1))
        store = EventStore(cfg)
        self.assertEqual(store.active_event().name, "Ancienne soirée")
        self.assertEqual(store.active_event().preparation, {})
        self.assertEqual(EventStore(cfg).list_events(), store.list_events())

    def test_catalog_lists_only_readable_existing_themes_and_snapshot_contains_no_private_paths(self):
        for identifier, text in (("broken", "invalid"), ("missing", None)):
            folder = self.cfg.dossier_themes / identifier
            folder.mkdir()
            if text:
                (folder / "theme.ini").write_text(text)
        self.assertEqual({theme["id"] for theme in installed_themes(self.cfg)}, {"classique", "fete"})
        self.cfg.smartphone_preview_url = "http://phone/?token=do-not-export"
        self.service.start_prepared_event(self.body(self.profile()))
        snapshot = json.dumps(self.service.snapshot())
        self.assertNotIn(str(self.root), snapshot)
        self.assertNotIn("do-not-export", snapshot)


class EventPreparationDialogTests(unittest.TestCase):
    setUp = EventPreparationTests.setUp
    profile = EventPreparationTests.profile
    body = EventPreparationTests.body
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_dialog_cancellation_does_not_apply_choices_or_start_evening(self):
        dialog = EventPreparationDialog(self.service)
        self.addCleanup(dialog.close)
        before = self.cfg.config_path.read_bytes()
        with patch.object(QMessageBox, "warning") as warning, patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Cancel):
            dialog.start_event()
        warning.assert_not_called()
        self.assertIsNone(self.events.active_event())
        self.assertEqual(self.cfg.config_path.read_bytes(), before)

    def test_dialog_confirmation_applies_reviewed_theme_profile_and_name(self):
        profile = self.profile()
        dialog = EventPreparationDialog(self.service)
        self.addCleanup(dialog.close)
        dialog.name.setText("Fête de Julie")
        dialog.theme.setCurrentIndex(next(i for i in range(dialog.theme.count()) if dialog.theme.itemData(i)["id"] == "fete"))
        dialog.profile.setCurrentIndex(1)
        with patch.object(QMessageBox, "warning") as warning, patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes):
            dialog.start_event()
        warning.assert_not_called()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(self.events.active_event().name, "Fête de Julie")
        self.assertEqual(self.events.active_event().preparation["profile"]["id"], profile["id"])


if __name__ == "__main__":
    unittest.main()
