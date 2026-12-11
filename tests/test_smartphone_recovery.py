import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core.smartphone_camera import SmartphoneCameraClient


class Response(io.BytesIO):
    def __init__(self, body, kind="application/json", length=None, receipt=None):
        super().__init__(body)
        self.headers = {"Content-Type": kind, "Content-Length": str(len(body) if length is None else length)}
        if receipt:
            self.headers["X-Recovery-Id"] = receipt


class SmartphoneRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.client = SmartphoneCameraClient("http://localhost:8765/?token=test")
        self.client._session_id = "session"
        self.item = {"id": "a" * 32, "kind": "photo", "bytes": 8, "createdAt": 1797000000000}
        self.jpeg = b"\xff\xd8data\xff\xd9"
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def test_listing_accepts_finalized_media_and_binds_requests_to_session(self):
        with patch.object(self.client, "connection_status", return_value={"recoverySupported": True}), patch(
                "urllib.request.urlopen", return_value=Response(json.dumps({"items": [self.item]}).encode())) as open_url:
            self.assertEqual(self.client.recovery_media(), [self.item])
        self.assertEqual(open_url.call_args.args[0].get_header("X-camera-session"), "session")

    def test_listing_rejects_path_ids_duplicates_and_unbounded_sizes(self):
        for invalid in ([dict(self.item, id="../secret")], [self.item, self.item], [dict(self.item, bytes=2**40)]):
            with self.subTest(invalid=invalid), patch.object(self.client, "connection_status", return_value={"recoverySupported": True}), patch(
                    "urllib.request.urlopen", return_value=Response(json.dumps({"items": invalid}).encode())):
                with self.assertRaises(ValueError):
                    self.client.recovery_media()

    def test_recovery_confirms_only_after_durable_local_publication(self):
        def acknowledge(media_id, session):
            self.assertEqual(media_id, self.item["id"])
            self.assertEqual(session, "session")
            self.assertEqual((self.folder / (media_id + ".jpg")).read_bytes(), self.jpeg)
            return True
        with patch("urllib.request.urlopen", return_value=Response(self.jpeg, "image/jpeg")), patch.object(
                self.client, "_acknowledge_media", side_effect=acknowledge) as receipt:
            path, confirmed = self.client.recover_media(self.item, self.folder)
        self.assertTrue(confirmed)
        self.assertEqual(path.read_bytes(), self.jpeg)
        receipt.assert_called_once()
        self.assertEqual(len(list(self.folder.iterdir())), 1)

    def test_truncated_or_mismatched_download_never_confirms_or_leaves_partial_file(self):
        for body, length in ((self.jpeg[:4], 8), (self.jpeg, 9), (b"notajpeg", 8)):
            with self.subTest(body=body, length=length), patch("urllib.request.urlopen", return_value=Response(body, "image/jpeg", length)), patch.object(
                    self.client, "_acknowledge_media") as receipt:
                with self.assertRaises((ValueError, ConnectionError)):
                    self.client.recover_media(self.item, self.folder)
                receipt.assert_not_called()
                self.assertEqual(list(self.folder.iterdir()), [])

    def test_existing_identical_copy_is_confirmed_but_different_copy_is_preserved(self):
        path = self.folder / (self.item["id"] + ".jpg")
        for existing in (self.jpeg, b"other"):
            path.write_bytes(existing)
            with self.subTest(existing=existing), patch("urllib.request.urlopen", return_value=Response(self.jpeg, "image/jpeg")), patch.object(
                    self.client, "_acknowledge_media", return_value=True) as receipt:
                if existing == self.jpeg:
                    self.assertTrue(self.client.recover_media(self.item, self.folder)[1])
                    receipt.assert_called_once()
                else:
                    with self.assertRaises(ValueError):
                        self.client.recover_media(self.item, self.folder)
                    receipt.assert_not_called()
                self.assertEqual(path.read_bytes(), existing)

    def test_disk_publication_failure_never_confirms(self):
        with patch("urllib.request.urlopen", return_value=Response(self.jpeg, "image/jpeg")), patch(
                "app.core.smartphone_camera.os.link", side_effect=OSError("disk")), patch.object(self.client, "_acknowledge_media") as receipt:
            with self.assertRaises(OSError):
                self.client.recover_media(self.item, self.folder)
            receipt.assert_not_called()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_photo_receipt_waits_for_explicit_original_save_confirmation(self):
        with patch("urllib.request.urlopen", return_value=Response(self.jpeg, "image/jpeg", receipt=self.item["id"])), patch.object(
                self.client, "_acknowledge_media", return_value=True) as receipt:
            jpeg = self.client.capture_photo()
            receipt.assert_not_called()
            self.client.acknowledge_photos([jpeg])
            self.client.acknowledge_photos([jpeg])
            receipt.assert_called_once_with(self.item["id"], "session")

    def test_failed_receipt_keeps_local_copy_and_can_be_retried(self):
        with patch("urllib.request.urlopen", return_value=Response(self.jpeg, "image/jpeg")), patch.object(
                self.client, "_acknowledge_media", return_value=False):
            path, confirmed = self.client.recover_media(self.item, self.folder)
        self.assertFalse(confirmed)
        self.assertEqual(path.read_bytes(), self.jpeg)

    def test_normal_video_confirms_after_file_is_saved(self):
        mp4 = b"\x00\x00\x00\x18ftypisom" + bytes(1500)
        path = self.folder / "pending.mp4"
        def acknowledge(*_args):
            self.assertEqual(path.read_bytes(), mp4)
            return True
        with patch("urllib.request.urlopen", return_value=Response(mp4, "video/mp4", receipt=self.item["id"])), patch.object(
                self.client, "_acknowledge_media", side_effect=acknowledge) as receipt:
            self.client.stop_video(path)
        receipt.assert_called_once_with(self.item["id"], "session")


if __name__ == "__main__":
    unittest.main()
