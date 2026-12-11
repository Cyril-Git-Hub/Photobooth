import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.config import Config
from app.core.admin_settings import AdminSettingsService
from app.core.routine_profiles import RoutineProfiles


class ProfileTransferTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.cfg = Config.load(base_dir=self.root)
        self.ready = True
        self.service = AdminSettingsService(self.cfg, event_changes_allowed=lambda: self.ready)
        self.store = self.service._profiles()
        self.camera = {"zoom": 1.5, "exposureEv": 1.0, "antiBanding": "50hz", "flash": "off", "sequenceConsistency": True}
        self.item = self.store.save("Salle", self.service.routine_values(), camera=self.camera)

    def test_duplicate_copies_stored_content_instead_of_current_pc_values(self):
        self.cfg.save_countdown_settings(8 if self.cfg.duree_decompte != 8 else 7)
        before = self.cfg.config_path.read_bytes()
        item = self.service.duplicate_profile(self.item["id"], self.item["revision"], "Autre salle")
        self.assertEqual(item["values"], self.item["values"])
        self.assertEqual(item["camera"], self.camera)
        self.assertNotEqual(item["id"], self.item["id"])
        self.assertNotEqual(item["revision"], self.item["revision"])
        self.assertEqual(self.cfg.config_path.read_bytes(), before)

    def test_export_import_roundtrip_preserves_values_and_camera_without_replacing_existing(self):
        path = self.root / "export.json"
        before = self.cfg.config_path.read_bytes()
        self.assertEqual(self.store.export(path), 1)
        incoming = RoutineProfiles.read_catalog(path)
        plan = self.store.preview_import(incoming)
        self.assertEqual(plan["items"][0]["name"], "Salle (importé)")
        imported = self.service.import_profiles(incoming, plan["revision"])
        self.assertEqual(imported[0]["name"], plan["items"][0]["name"])
        self.assertNotEqual(imported[0]["id"], self.item["id"])
        self.assertEqual(imported[0]["values"], self.item["values"])
        self.assertEqual(imported[0]["camera"], self.camera)
        self.assertEqual(self.store.get(self.item["id"], self.item["revision"]), self.item)
        self.assertEqual(self.cfg.config_path.read_bytes(), before)
        second = self.store.preview_import(incoming)
        self.assertEqual(second["items"][0]["name"], "Salle (importé 2)")

    def test_selected_export_contains_only_requested_profile_and_remains_read_only(self):
        self.store.save("Other", self.service.routine_values())
        path = self.root / "single.json"
        before = self.store.path.read_bytes()
        self.assertEqual(self.store.export(path, self.item["id"], self.item["revision"]), 1)
        self.assertEqual(RoutineProfiles.read_catalog(path), [self.item])
        self.assertEqual(self.store.path.read_bytes(), before)
        with self.assertRaises(ValueError):
            self.store.export(self.store.path)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_bad_imports_are_rejected_without_overwriting_catalog(self):
        before = self.store.path.read_bytes()
        for data in ({"version": 2, "items": [self.item]}, {"version": 1, "items": [dict(self.item, secret="x")]},
                     {"version": 1, "items": [dict(self.item, camera=dict(self.camera, torch=True))]},
                     {"version": 1, "items": [self.item, self.item]}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.store.validate_catalog(data)
        for payload in (b"not json", b"x" * 65537, b"\xff\xfe\xff"):
            path = self.root / "bad.json"
            path.write_bytes(payload)
            with self.subTest(payload=payload[:8]), self.assertRaises(ValueError):
                RoutineProfiles.read_catalog(path)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_long_conflicting_names_are_shortened_without_exceeding_limit(self):
        item = self.store.save("é" * 60, self.service.routine_values())
        plan = self.store.preview_import([item])
        self.assertLessEqual(len(plan["items"][0]["name"]), 60)
        self.assertTrue(plan["items"][0]["name"].endswith(" (importé)"))

    def test_catalog_change_between_preview_and_confirmation_rejects_import(self):
        plan = self.store.preview_import([self.item])
        self.store.save("Changed", self.service.routine_values())
        before = self.store.path.read_bytes()
        with self.assertRaises(ValueError):
            self.service.import_profiles([self.item], plan["revision"])
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_busy_rejects_import_and_duplication_without_changes(self):
        plan = self.store.preview_import([self.item])
        before = self.store.path.read_bytes()
        self.ready = False
        with self.assertRaises(ValueError):
            self.service.import_profiles([self.item], plan["revision"])
        with self.assertRaises(ValueError):
            self.service.duplicate_profile(self.item["id"], self.item["revision"], "Copy")
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_full_catalog_or_empty_import_is_not_partially_written(self):
        with self.assertRaises(ValueError):
            self.store.preview_import([])
        for index in range(29):
            self.store.save(str(index), self.service.routine_values())
        before = self.store.path.read_bytes()
        with self.assertRaises(ValueError):
            self.store.preview_import([self.item])
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_failed_import_or_export_preserves_original_files(self):
        path = self.root / "export.json"
        path.write_text("previous export", encoding="utf-8")
        before = self.store.path.read_bytes()
        plan = self.store.preview_import([self.item])
        with patch("app.core.routine_profiles.os.replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                self.service.import_profiles([self.item], plan["revision"])
            with self.assertRaises(OSError):
                self.store.export(path)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(path.read_text(encoding="utf-8"), "previous export")
        self.assertEqual(list(self.root.rglob("*.tmp")), [])


class ProfileTransferDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_pc_import_confirmation_cancel_and_accept_preserve_current_settings(self):
        from PyQt6.QtWidgets import QFileDialog
        from app.ui.routine_profiles_dialog import RoutineProfilesDialog
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cfg = Config.load(base_dir=root)
            service = AdminSettingsService(cfg, event_changes_allowed=lambda: True)
            store = service._profiles()
            item = store.save("Salle", service.routine_values())
            path = root / "export.json"
            store.export(path)
            dialog = RoutineProfilesDialog(service)
            self.addCleanup(dialog.close)
            before = cfg.config_path.read_bytes()
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")), patch.object(dialog, "_confirm_import", return_value=False):
                dialog.import_profiles()
            self.assertEqual(store.list(), [item])
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")), patch.object(dialog, "_confirm_import", return_value=True):
                dialog.import_profiles()
            self.assertEqual(len(store.list()), 2)
            self.assertEqual(dialog.choice.currentData()["name"], "Salle (importé)")
            self.assertEqual(cfg.config_path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
