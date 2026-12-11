import base64
from datetime import datetime
import json
from pathlib import Path
import ssl
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image

from app.core.admin_library import AdminLibrary
from app.core.admin_server import AdminServer
from app.core.admin_settings import AdminSettingsService
from app.core.events import EventStore


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        self.config = SimpleNamespace(base_dir=root, dossier_photos=root / "photos", dossier_donnees=root / "data")
        self.config.dossier_photos.mkdir()
        self.events = EventStore(self.config)
        self.event = self.events.start_event(datetime(2026, 12, 11, 18))
        self.library = AdminLibrary(self.config, self.events)

    def photo(self, name="photo.jpg"):
        path = self.config.dossier_photos / name
        Image.new("RGB", (40, 60), "blue").save(path)
        self.events.record_media(self.event.id, path, "single")
        return path

    def test_existing_and_no_email_results_are_deduplicated(self):
        path = self.photo()
        self.events.record_photo(self.event.id, "invite@example.com", "", "", path, "single")
        second = self.photo("sans-mail.jpg")
        items = self.library.list_media(self.event.id)["items"]
        self.assertEqual(len(items), 2)
        self.assertEqual({i["name"] for i in items}, {path.name, second.name})
        self.assertNotIn(str(path.parent), json.dumps(items))
        self.assertNotIn("invite@example.com", json.dumps(items))
        # Contact sheets keep their existing email-based behavior.
        self.assertEqual(len(self.events.guests(self.event.id)), 1)

    def test_legacy_video_folder_is_read_without_migration_and_other_event_is_excluded(self):
        legacy = self.config.base_dir / "livre-or" / self.event.id
        legacy.mkdir(parents=True)
        (legacy / "message.mp4").write_bytes(b"video")
        (legacy / "pending.tmp").write_bytes(b"unfinished")
        other = self.events.start_event()
        self.events.record_media(other.id, self.photo(), "single")
        items = self.library.list_media(self.event.id, kind="video")["items"]
        self.assertEqual([i["name"] for i in items], ["message.mp4"])
        self.assertTrue(legacy.is_dir())
        self.assertEqual(self.library.list_media(other.id, kind="video")["total"], 0)

    def test_pagination_filters_missing_and_outside_files(self):
        for index in range(14):
            self.photo(f"{index}.jpg")
        outside = self.config.base_dir / "private.jpg"
        Image.new("RGB", (1, 1)).save(outside)
        self.events.record_media(self.event.id, outside, "single")
        self.photo("missing.jpg").unlink()
        page = self.library.list_media(self.event.id)
        self.assertEqual(page["total"], 14)
        self.assertEqual(len(page["items"]), 12)
        self.assertEqual(len(self.library.list_media(self.event.id, page["nextOffset"])["items"]), 2)
        with self.assertRaises(ValueError):
            self.library.file(self.event.id, "../../private.jpg")
        with self.assertRaises(FileNotFoundError):
            self.library.file(self.event.id, "0" * 64)

    def test_photo_and_gif_preview_is_jpeg_and_preserves_source(self):
        for suffix in ("jpg", "gif"):
            path = self.photo(f"aperçu.{suffix}")
            before = path.read_bytes()
            item = next(i for i in self.library.list_media(self.event.id)["items"] if i["name"] == path.name)
            data = self.library.preview(self.library.file(self.event.id, item["id"]))
            self.assertTrue(data.startswith(b"\xff\xd8"))
            self.assertEqual(path.read_bytes(), before)

    def test_search_matches_accents_names_and_dates_before_pagination(self):
        for index in range(14):
            self.photo(f"{index:02}_léa-martin.jpg")
        self.photo("paul.jpg")
        page = self.library.list_media(self.event.id, kind="photo", query="LÉA Martin")
        self.assertEqual(page["total"], 14)
        self.assertEqual(len(page["items"]), 12)
        final = self.library.list_media(self.event.id, page["nextOffset"], "photo", "lea martin")
        self.assertEqual(len(final["items"]), 2)
        self.assertIsNone(final["nextOffset"])
        self.assertEqual(self.library.list_media(self.event.id, query="missing")["total"], 0)
        self.assertEqual(self.library.list_events(query="evenement du 11/12/2026")["total"], 1)
        self.assertEqual(self.library.list_events(query="2026-12-11")["total"], 1)
        self.assertEqual(self.library.list_events(query="2025-12-11")["total"], 0)
        for value in ("x" * 121, None):
            with self.assertRaises(ValueError):
                self.library.list_media(self.event.id, query=value)
        # A query searches names only; it cannot expose PC directories or guests' mail addresses.
        self.assertEqual(self.library.list_media(self.event.id, query=str(self.config.base_dir))["total"], 0)

    def test_media_search_and_type_filter_are_combined(self):
        self.photo("alice.jpg")
        folder = self.config.base_dir / "livre-or" / self.event.id
        folder.mkdir(parents=True)
        (folder / "alice.mp4").write_bytes(b"video")
        self.assertEqual(self.library.list_media(self.event.id, kind="video", query="alice")["total"], 1)
        self.assertEqual(self.library.list_media(self.event.id, kind="photo", query="alice")["total"], 1)
        self.assertEqual(self.library.list_media(self.event.id, query="alice")["total"], 2)

    def test_events_pagination_and_invalid_filter(self):
        for _ in range(13):
            self.events.start_event()
        page = self.library.list_events()
        self.assertEqual(len(page["items"]), 12)
        self.assertEqual(len(self.library.list_events(page["nextOffset"])["items"]), 2)
        with self.assertRaises(ValueError):
            self.library.list_media(self.event.id, kind="delete")
        with self.assertRaises(ValueError):
            self.library.offset("-1")

    def test_sending_indexes_validated_result_without_email(self):
        from app.ui.screens.sending import SendingScreen
        path = self.config.dossier_photos / "no-email.jpg"
        Image.new("RGB", (40, 60), "blue").save(path)
        nav = SimpleNamespace(events=self.events, slideshow=Mock(), capture_display=Mock(), backup=Mock(), mail=Mock())
        nav.mail.enqueue_photo.return_value = SimpleNamespace(guest=False, configured=False)
        session = SimpleNamespace(photos=[path], poses=[], event_id=self.event.id, email="",
                                  guest_pseudo="Invité", guest_first_name="", guest_last_name="",
                                  photo_format="single", frame_mode=False)
        screen = SimpleNamespace(nav=nav, session=session)
        self.assertIn("enregistrée", SendingScreen._queue_photo(screen))
        self.assertEqual(self.library.list_media(self.event.id)["total"], 1)
        self.assertEqual(self.events.guests(self.event.id), [])

    def test_https_library_auth_read_only_range_and_revocation(self):
        self.photo()
        gif_path = self.config.dossier_photos / "animation.gif"
        Image.new("RGB", (40, 60), "blue").save(
            gif_path, save_all=True, append_images=[Image.new("RGB", (40, 60), "red")],
            duration=[120, 240], loop=0)
        self.events.record_media(self.event.id, gif_path, "gif")
        original_gif = gif_path.read_bytes()
        folder = self.config.base_dir / "livre-or" / self.event.id
        folder.mkdir(parents=True)
        (folder / "video.mp4").write_bytes(b"0123456789")
        server = AdminServer(self.library)
        self.addCleanup(server.stop)
        link = server.start("127.0.0.1", 0)
        payload = json.loads(base64.urlsafe_b64decode(link.split(":", 1)[1] + "==="))
        from urllib.parse import urlsplit
        endpoint = urlsplit(payload["url"])
        cert = ssl.get_server_certificate((endpoint.hostname, endpoint.port))
        context = ssl.create_default_context(cadata=cert)

        def request(path, token=None, data=None, headers=None):
            fields = dict(headers or {})
            if token:
                fields["Authorization"] = "Bearer " + token
            return urlopen(Request(payload["url"] + path, data=data, headers=fields), context=context, timeout=5)

        with self.assertRaises(HTTPError) as denied:
            request("/events")
        self.assertEqual(denied.exception.code, 403)
        with request("/pair", data=json.dumps({"code": payload["code"]}).encode()) as response:
            token = json.load(response)["token"]
        with request("/events", token) as response:
            self.assertEqual(json.load(response)["items"][0]["id"], self.event.id)
        with request("/events?q=2026-12-11", token) as response:
            self.assertEqual(json.load(response)["total"], 1)
        with request(f"/events/{self.event.id}/media?q=absent", token) as response:
            self.assertEqual(json.load(response)["items"], [])
        with self.assertRaises(HTTPError) as invalid_query:
            request("/events?q=" + "x" * 121, token)
        self.assertEqual(invalid_query.exception.code, 400)
        with request(f"/events/{self.event.id}/media?kind=photo", token) as response:
            photo_items = json.load(response)["items"]
            photo_id = next(item["id"] for item in photo_items if item["kind"] == "photo")
            gif_id = next(item["id"] for item in photo_items if item["kind"] == "gif")
        gif_route = f"/events/{self.event.id}/media/{gif_id}/file"
        with request(gif_route, token) as response:
            self.assertEqual(response.headers["Content-Type"], "image/gif")
            self.assertEqual(response.read(), original_gif)
        with request(gif_route, token, headers={"Range": "bytes=0-5"}) as response:
            self.assertEqual(response.status, 206)
            self.assertEqual(response.read(), original_gif[:6])
        with self.assertRaises(HTTPError) as gif_write:
            request(gif_route, token, data=b"{}")
        self.assertEqual(gif_write.exception.code, 404)
        self.assertEqual(gif_path.read_bytes(), original_gif)
        with request(f"/events/{self.event.id}/media/{photo_id}/preview?large=1", token) as response:
            self.assertEqual(response.headers["Content-Type"], "image/jpeg")
            self.assertTrue(response.read().startswith(b"\xff\xd8"))
        with request(f"/events/{self.event.id}/media?kind=video", token) as response:
            media_id = json.load(response)["items"][0]["id"]
        path = f"/events/{self.event.id}/media/{media_id}/file"
        with request(path, token, headers={"Range": "bytes=2-5"}) as response:
            self.assertEqual(response.status, 206)
            self.assertEqual(response.read(), b"2345")
        with self.assertRaises(HTTPError) as refused:
            request(path, token, headers={"Range": "bytes=100-"})
        self.assertEqual(refused.exception.code, 416)
        with self.assertRaises(HTTPError) as write:
            request("/events", token, data=b"{}")
        self.assertEqual(write.exception.code, 404)
        with request("/events", token) as response:
            self.assertEqual(len(json.load(response)["items"]), 1)
        # Re-pairing revokes the existing session while leaving files intact.
        server._session = "revoked"
        with self.assertRaises(HTTPError) as revoked:
            request(path, token)
        self.assertEqual(revoked.exception.code, 403)
        with self.assertRaises(HTTPError) as gif_revoked:
            request(gif_route, token)
        self.assertEqual(gif_revoked.exception.code, 403)
        self.assertTrue((folder / "video.mp4").exists())

    def test_retry_uses_pc_services_and_rejects_other_fields(self):
        retry = Mock()
        service = AdminSettingsService(self.config, retry_services=retry)
        self.assertEqual(service.apply_mobile({"operation": "retryServices"}).application, "immediate")
        retry.assert_called_once_with()
        with self.assertRaises(ValueError):
            service.apply_mobile({"operation": "retryServices", "delete": True})
        with self.assertRaises(ValueError):
            AdminSettingsService(self.config).apply_mobile({"operation": "retryServices"})

    def test_screen_selection_requires_current_value_and_connected_screen(self):
        self.config.ecran_principal = "auto"
        self.config.save_main_screen = Mock()
        service = AdminSettingsService(self.config, screen_reader=lambda: [{"name": "auto"}, {"name": "DISPLAY2"}])
        self.assertEqual(service.apply_mobile({"operation": "mainScreen", "name": "DISPLAY2", "expected": "auto"}).application, "restart")
        self.config.save_main_screen.assert_called_once_with("DISPLAY2")
        for body in ({"operation": "mainScreen", "name": "absent", "expected": "auto"},
                     {"operation": "mainScreen", "name": "DISPLAY2", "expected": "old"},
                     {"operation": "mainScreen", "name": "DISPLAY2\nmail_password=x", "expected": "auto"}):
            with self.assertRaises(ValueError):
                service.apply_mobile(body)


if __name__ == "__main__":
    unittest.main()
