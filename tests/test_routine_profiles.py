import copy
from concurrent.futures import Future
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.config import Config
from app.core.admin_server import AdminServer
from app.core.admin_settings import AdminSettingsService
from app.core.routine_profiles import PROFILE_LABELS, RoutineProfiles
from app.core.routine_profiles import validate_camera, camera_from_settings


class RoutineProfileTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.cfg = Config.load(base_dir=self.root)
        self.ready = True
        self.features, self.sound = Mock(), Mock()
        self.service = AdminSettingsService(self.cfg, self.sound, event_changes_allowed=lambda: self.ready,
                                            feature_applier=self.features)

    def save(self, name="Salle habituelle"):
        self.service.apply_mobile({"operation": "profileCreate", "name": name, "expected": self.service.routine_values()})
        return next(p for p in self.service.profiles_snapshot()["items"] if p["name"] == name.strip())

    def apply_body(self, item):
        return {"operation": "profileApply", "id": item["id"], "revision": item["revision"],
                "expected": self.service.routine_values()}

    def test_camera_association_survives_routine_update_and_reloading(self):
        item = self.save()
        camera = {"zoom": 1.5, "exposureEv": 1.0, "antiBanding": "50hz", "flash": "auto", "sequenceConsistency": True}
        self.service.profile_operation(dict(self.apply_body(item), operation="profileCameraSave", camera=camera))
        item = self.service.profiles_snapshot()["items"][0]
        self.assertEqual(item["camera"], camera)
        self.service.profile_operation(dict(self.apply_body(item), operation="profileUpdate", name="Renamed"))
        fresh = AdminSettingsService(Config.load(base_dir=self.root))
        item = fresh.profiles_snapshot()["items"][0]
        self.assertEqual(item["camera"], camera)
        before = self.cfg.config_path.read_bytes()
        self.service.profile_operation(dict(self.apply_body(item), operation="profileCameraCheck"))
        self.assertEqual(self.cfg.config_path.read_bytes(), before)

    def test_camera_association_rejects_bad_values_busy_and_stale_revision(self):
        item = self.save()
        camera = {"zoom": 1.5, "exposureEv": 1.0, "antiBanding": "auto", "flash": "off", "sequenceConsistency": False}
        for invalid in (dict(camera, torch=True), dict(camera, zoom=float("nan")), dict(camera, zoom=True),
                        dict(camera, flash="torch"), dict(camera, exposureEv=200)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.service.profile_operation(dict(self.apply_body(item), operation="profileCameraSave", camera=invalid))
        self.ready = False
        with self.assertRaises(ValueError):
            self.service.profile_operation(dict(self.apply_body(item), operation="profileCameraSave", camera=camera))
        self.ready = True
        self.service.profile_operation(dict(self.apply_body(item), operation="profileCameraSave", camera=camera))
        with self.assertRaises(ValueError):
            self.service.profile_operation(dict(self.apply_body(item), operation="profileCameraCheck"))

    def test_camera_snapshot_uses_ev_and_has_no_phone_identity_or_torch(self):
        settings = {"cameraProfileSupported": True, "zoom": 2.0, "exposure": 3, "exposureStep": .25,
                    "antiBanding": "auto", "antiBandingApplied": True, "antiBandingPending": False,
                    "sequenceConsistencyEnabled": True, "flash": {"mode": "off", "applied": True},
                    "torch": {"state": "on"}, "model": "device", "cameraId": "0"}
        values = camera_from_settings(settings)
        self.assertEqual(values["exposureEv"], .75)
        self.assertEqual(set(values), {"zoom", "exposureEv", "antiBanding", "flash", "sequenceConsistency"})
        for key in ("antiBandingApplied", "cameraProfileSupported"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                camera_from_settings(dict(settings, **{key: False}))

    def test_create_persists_portable_allowlist_without_changing_configuration(self):
        before = self.cfg.config_path.read_bytes()
        item = self.save()
        self.assertEqual(self.cfg.config_path.read_bytes(), before)
        self.assertEqual(set(item["values"]), set(PROFILE_LABELS))
        self.assertEqual(RoutineProfiles(self.cfg.dossier_donnees / "profils-soiree.json").list(), [item])
        self.assertNotIn(str(self.root), str(item))
        self.assertNotIn("camera", str(item))
        self.features.assert_not_called()
        self.sound.assert_not_called()

    def test_apply_all_settings_once_and_preserve_unrelated_values_and_comments(self):
        item = self.save()
        target = copy.deepcopy(item["values"])
        target.update(countdownSeconds=7, poses=3, betweenPoses=5, mirror=False, liveBackground=False,
                      soundActive=False, soundVolume=22, gif=not target["gif"], mail=not target["mail"])
        store = self.service._profiles()
        item = store.save(item["name"], target, item["id"], item["revision"])
        with self.cfg.config_path.open("a", encoding="utf-8") as file:
            file.write("\n# Conserver ce commentaire\n[personnel]\nsecret = keep-me\n")
        self.service.apply_mobile(self.apply_body(item))
        self.assertEqual(self.service.routine_values(), target)
        reloaded = AdminSettingsService(Config.load(base_dir=self.root))
        self.assertEqual(reloaded.routine_values(), target)
        content = self.cfg.config_path.read_text(encoding="utf-8")
        self.assertIn("# Conserver ce commentaire", content)
        self.assertIn("secret = keep-me", content)
        self.features.assert_called_once_with({"gif", "mail"})
        self.sound.assert_called_once_with(False, 22)
        self.assertEqual(self.cfg.config_path.with_suffix(".ini.bak").read_text(encoding="utf-8").count("secret = keep-me"), 1)

    def test_noop_apply_does_not_write_or_restart_services(self):
        item = self.save()
        with patch.object(self.cfg, "save_routine_profile") as save:
            self.service.apply_mobile(self.apply_body(item))
            save.assert_not_called()
        self.features.assert_not_called()
        self.sound.assert_not_called()

    def test_updated_pose_count_and_countdown_survive_store_reload_and_reapplication(self):
        item = self.save()
        self.cfg.save_countdown_settings(8)
        self.cfg.save_capture_options(3, 5, False, True)
        expected = self.service.routine_values()
        self.service.profile_operation({"operation": "profileUpdate", "id": item["id"],
                                        "revision": item["revision"], "name": item["name"], "expected": expected})
        fresh = AdminSettingsService(Config.load(base_dir=self.root), event_changes_allowed=lambda: True)
        updated = fresh.profiles_snapshot()["items"][0]
        self.assertEqual(updated["values"], expected)
        self.cfg.save_countdown_settings(2)
        self.cfg.save_capture_options(6, 1, True, False)
        self.service.profile_operation(self.apply_body(updated))
        self.assertEqual(self.service.routine_values(), expected)

    def test_mobile_direct_update_saves_draft_poses_and_countdown_without_applying_them(self):
        item = self.save()
        expected = self.service.routine_values()
        edited = dict(expected, poses=6, countdownSeconds=8)
        before = self.cfg.config_path.read_bytes()
        self.service.profile_operation({"operation": "profileUpdate", "id": item["id"],
                                        "revision": item["revision"], "name": item["name"],
                                        "expected": expected, "values": edited})
        fresh = AdminSettingsService(Config.load(base_dir=self.root))
        updated = fresh.profiles_snapshot()["items"][0]
        self.assertEqual(updated["values"], edited)
        self.assertEqual(self.cfg.config_path.read_bytes(), before)
        self.assertEqual(self.service.routine_values(), expected)
        self.service.profile_operation(self.apply_body(updated))
        self.assertEqual(self.service.routine_values(), edited)

    def test_mobile_creation_also_includes_draft_values(self):
        expected = self.service.routine_values()
        edited = dict(expected, poses=2, countdownSeconds=9)
        self.service.profile_operation({"operation": "profileCreate", "name": "Brouillon",
                                        "expected": expected, "values": edited})
        self.assertEqual(self.service.profiles_snapshot()["items"][0]["values"], edited)
        self.assertEqual(self.service.routine_values(), expected)

    def test_invalid_draft_cannot_overwrite_existing_profile(self):
        item = self.save()
        for values in (dict(item["values"], poses=True), dict(item["values"], countdownSeconds=11),
                       dict(item["values"], cameraSource="smartphone")):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.service.profile_operation({"operation": "profileUpdate", "id": item["id"],
                                                "revision": item["revision"], "name": item["name"],
                                                "expected": item["values"], "values": values})
        self.assertEqual(self.service.profiles_snapshot()["items"], [item])

    def test_changed_current_or_profile_revision_rejects_application(self):
        item = self.save()
        old_body = self.apply_body(item)
        self.cfg.save_countdown_settings(8 if self.cfg.duree_decompte != 8 else 7)
        before = self.cfg.config_path.read_bytes()
        with self.assertRaises(ValueError):
            self.service.apply_mobile(old_body)
        self.service.apply_mobile({"operation": "profileUpdate", "id": item["id"], "revision": item["revision"],
                                   "name": "Autre salle", "expected": self.service.routine_values()})
        with self.assertRaises(ValueError):
            self.service.apply_mobile(self.apply_body(item))
        self.assertEqual(self.cfg.config_path.read_bytes(), before)
        self.assertEqual(self.service.profiles_snapshot()["items"][0]["name"], "Autre salle")

    def test_busy_rejects_creation_update_and_application(self):
        item = self.save()
        self.ready = False
        operations = [self.apply_body(item), {"operation": "profileCreate", "name": "new", "expected": item["values"]},
                      {"operation": "profileUpdate", "id": item["id"], "revision": item["revision"],
                       "name": "new", "expected": item["values"]}]
        for body in operations:
            with self.subTest(operation=body["operation"]), self.assertRaises(ValueError):
                self.service.apply_mobile(body)
        self.assertEqual(self.service.profiles_snapshot()["items"], [item])

    def test_invalid_payload_cannot_inject_settings_or_overwrite_profiles(self):
        item = self.save()
        bodies = []
        body = self.apply_body(item)
        body["expected"]["cameraSource"] = "smartphone"
        bodies.append(body)
        for key, value in (("countdownSeconds", True), ("soundVolume", 101), ("mirror", "true")):
            body = self.apply_body(item)
            body["expected"][key] = value
            bodies.append(body)
        body = self.apply_body(item)
        body["id"] = None
        bodies.append(body)
        for body in bodies:
            with self.subTest(body=body), self.assertRaises(ValueError):
                self.service.apply_mobile(body)
        self.assertEqual(self.service.profiles_snapshot()["items"], [item])

    def test_names_are_unique_normalized_and_bounded(self):
        self.save("Café")
        for name in ("CAFE\u0301", "", "x" * 61, "deux\nlignes"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.save(name)
        self.assertEqual(len(self.service.profiles_snapshot()["items"]), 1)

    def test_config_disk_failure_preserves_entire_previous_state(self):
        item = self.save()
        self.cfg.save_countdown_settings(8 if self.cfg.duree_decompte != 8 else 7)
        original, current = self.cfg.config_path.read_bytes(), self.service.routine_values()
        with patch("app.config.os.replace", side_effect=OSError("disk")), self.assertRaises(OSError):
            self.service.apply_mobile(self.apply_body(item))
        self.assertEqual(self.cfg.config_path.read_bytes(), original)
        self.assertEqual(self.service.routine_values(), current)
        self.assertFalse(self.cfg.config_path.with_suffix(".ini.tmp").exists())
        self.sound.assert_not_called()
        self.features.assert_not_called()

    def test_corrupt_catalog_does_not_block_other_settings_or_get_overwritten(self):
        item = self.save()
        path = self.service._profiles().path
        path.write_text("not-json", encoding="utf-8")
        self.assertFalse(self.service.snapshot()["profiles"]["available"])
        self.service.apply_mobile({"operation": "countdown", "value": 6})
        with self.assertRaises(ValueError):
            self.save("new")
        self.assertEqual(path.read_text(encoding="utf-8"), "not-json")

    def test_profile_file_failure_keeps_previous_catalog(self):
        item = self.save()
        path = self.service._profiles().path
        before = path.read_bytes()
        with patch("app.core.routine_profiles.os.replace", side_effect=OSError("disk")), self.assertRaises(OSError):
            self.save("new")
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(path.parent.glob("profils-soiree.json.*.tmp")), [])

    def test_backup_cannot_be_enabled_without_destination(self):
        item = self.save()
        target = dict(item["values"], backup=True)
        item = self.service._profiles().save(item["name"], target, item["id"], item["revision"])
        self.cfg.save_activation_settings({("sauvegarde", "actif"): False})
        self.assertIsNone(self.cfg.dossier_sauvegarde)
        before = self.cfg.config_path.read_bytes()
        with self.assertRaises(ValueError):
            self.service.apply_mobile(self.apply_body(item))
        self.assertEqual(self.cfg.config_path.read_bytes(), before)

    def test_mobile_profile_write_respects_existing_pc_admin_exclusion(self):
        server = AdminServer()
        # Feed the exact authenticated job envelope used by /settings to the Qt dispatcher.
        server._server = Mock()
        future = Future()
        server.jobs.put((server._generation, time.monotonic() + 6,
                         {"operation": "profileCreate", "name": "new", "expected": self.service.routine_values()}, future))
        server.drain(self.service, local_admin_open=True)
        with self.assertRaises(ValueError):
            future.result()
        self.assertEqual(self.service.profiles_snapshot()["items"], [])

    def test_https_profiles_creation_readback_and_application(self):
        import base64
        from concurrent.futures import ThreadPoolExecutor
        import json
        import ssl
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        from urllib.parse import urlsplit

        server = AdminServer()
        self.addCleanup(server.stop)
        link = server.start("127.0.0.1", 0)
        payload = json.loads(base64.urlsafe_b64decode(link.split(":", 1)[1] + "==="))
        endpoint = urlsplit(payload["url"])
        context = ssl.create_default_context(cadata=ssl.get_server_certificate((endpoint.hostname, endpoint.port)))
        def request(path, body=None, token=None):
            headers = {"Authorization": "Bearer " + token} if token else {}
            req = Request(payload["url"] + path, data=json.dumps(body).encode() if body is not None else None, headers=headers)
            with urlopen(req, context=context, timeout=8) as response:
                return json.load(response)
        expected = self.service.routine_values()
        edited = dict(expected, poses=2, countdownSeconds=9)
        create = {"operation": "profileCreate", "name": "Salle", "expected": expected, "values": edited}
        with self.assertRaises(HTTPError) as denied:
            request("/settings", create)
        self.assertEqual(denied.exception.code, 403)
        token = request("/pair", {"code": payload["code"]})["token"]
        with ThreadPoolExecutor(max_workers=1) as executor:
            def operation(body):
                task = executor.submit(request, "/settings", body, token)
                deadline = time.monotonic() + 4
                while server.jobs.empty() and not task.done() and time.monotonic() < deadline:
                    time.sleep(.01)
                server.drain(self.service)
                return task.result(timeout=8)
            snapshot = operation(create)
            item = snapshot["profiles"]["items"][0]
            self.assertEqual(snapshot["applied"]["operation"], "profileCreate")
            self.assertEqual(item["values"], edited)
            self.assertEqual(snapshot["profiles"]["current"], expected)
            self.cfg.save_countdown_settings(8 if self.cfg.duree_decompte != 8 else 7)
            snapshot = operation(self.apply_body(item))
            self.assertEqual(snapshot["profiles"]["current"], item["values"])
            self.assertEqual(snapshot["countdownSeconds"], item["values"]["countdownSeconds"])
            self.assertEqual(snapshot["applied"], {"operation": "profileApply", "application": "immediate"})
            self.assertNotIn(str(self.root), json.dumps(snapshot))
            camera = {"zoom": 1.5, "exposureEv": 1.0, "antiBanding": "auto", "flash": "off", "sequenceConsistency": False}
            snapshot = operation(dict(self.apply_body(item), operation="profileCameraSave", camera=camera))
            updated = snapshot["profiles"]["items"][0]
            self.assertEqual(updated["camera"], camera)
            snapshot = operation(dict(self.apply_body(updated), operation="profileCameraCheck"))
            self.assertEqual(snapshot["applied"]["operation"], "profileCameraCheck")


class RoutineProfileDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_pc_preview_displays_differences_and_apply_refreshes_current_values(self):
        from PyQt6.QtWidgets import QMessageBox
        from app.ui.routine_profiles_dialog import RoutineProfilesDialog
        with tempfile.TemporaryDirectory() as temporary:
            cfg = Config.load(base_dir=Path(temporary))
            service = AdminSettingsService(cfg, event_changes_allowed=lambda: True)
            service.profile_operation({"operation": "profileCreate", "name": "Salle", "expected": service.routine_values()})
            target = service.routine_values()["countdownSeconds"]
            cfg.save_countdown_settings(8 if target != 8 else 7)
            dialog = RoutineProfilesDialog(service)
            self.addCleanup(dialog.close)
            dialog.choice.setCurrentIndex(1)
            self.assertTrue(dialog.table.item(0, 0).font().bold())
            self.assertTrue(dialog.apply.isEnabled())
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                dialog.execute("profileApply")
            self.assertEqual(cfg.duree_decompte, target)
            self.assertFalse(dialog.apply.isEnabled())

    def test_pc_camera_readback_is_confirmed_and_saved_to_selected_profile(self):
        from PyQt6.QtWidgets import QMessageBox
        from app.ui.routine_profiles_dialog import RoutineProfilesDialog
        with tempfile.TemporaryDirectory() as temporary:
            service = AdminSettingsService(Config.load(base_dir=Path(temporary)), event_changes_allowed=lambda: True)
            service.profile_operation({"operation": "profileCreate", "name": "Salle", "expected": service.routine_values()})
            dialog = RoutineProfilesDialog(service)
            self.addCleanup(dialog.close)
            dialog.choice.setCurrentIndex(1)
            item = dialog.choice.currentData()
            camera = {"zoom": 1.5, "exposureEv": 1.0, "antiBanding": "auto", "flash": "off", "sequenceConsistency": False}
            body = {"operation": "profileCameraSave", "id": item["id"], "revision": item["revision"], "expected": dialog.current}
            dialog.camera_results.put((False, body, camera, None))
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                dialog._finish_camera()
            self.assertEqual(service.profiles_snapshot()["items"][0]["camera"], camera)
            self.assertTrue(dialog.apply_camera.isEnabled())


class CameraProfileClientTests(unittest.TestCase):
    def test_profile_request_preserves_session_and_encodes_only_validated_settings(self):
        import io
        import json
        from urllib.parse import parse_qs, urlsplit
        from app.core.smartphone_camera import SmartphoneCameraClient
        camera = {"zoom": 1.5, "exposureEv": 1.0, "antiBanding": "auto", "flash": "off", "sequenceConsistency": False}
        settings = {"zoomMin": 1.0, "zoomMax": 4.0, "zoom": 1.5, "exposureSupported": True,
                    "exposureMin": -4, "exposureMax": 4, "exposure": 2, "exposureStep": .5,
                    "focusSupported": True, "profileResult": {"applied": ["zoom", "exposure"], "notices": []}}
        response = io.BytesIO(json.dumps(settings).encode())
        response.headers = {"Content-Type": "application/json"}
        client = SmartphoneCameraClient("http://localhost:8765/?token=test")
        with patch.object(client, "_ensure_session", return_value="session"), patch.object(client, "_open_media_response", return_value=response) as opened:
            self.assertEqual(client.camera_settings("profile", camera), settings)
        request = opened.call_args.args[0]
        query = parse_qs(urlsplit(request.full_url).query)
        self.assertEqual(query["setting"], ["profile"])
        self.assertEqual(json.loads(query["value"][0]), camera)
        self.assertEqual(query["token"], ["test"])
        self.assertEqual(request.get_header("X-camera-session"), "session")
        self.assertEqual(request.method, "POST")

    def test_timeout_does_not_replay_camera_profile(self):
        from app.core.smartphone_camera import SmartphoneCameraClient
        client = SmartphoneCameraClient("http://localhost:8765/?token=test")
        camera = {"zoom": 1.5, "exposureEv": 1.0, "antiBanding": "auto", "flash": "off", "sequenceConsistency": False}
        with patch.object(client, "_ensure_session", return_value="session"), patch.object(client, "_open_media_response", side_effect=TimeoutError) as opened:
            with self.assertRaises(TimeoutError):
                client.camera_settings("profile", camera)
        self.assertEqual(opened.call_count, 1)


if __name__ == "__main__":
    unittest.main()
