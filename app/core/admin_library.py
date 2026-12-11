"""Read-only owner library. Paths never cross the network; no folder migration."""
from __future__ import annotations

from datetime import datetime
import hashlib
from pathlib import Path
import re
import unicodedata


class AdminLibrary:
    PAGE_SIZE = 12

    def __init__(self, config, events):
        self.config, self.events = config, events

    @staticmethod
    def offset(value):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,7}", value):
            raise ValueError("Page invalide.")
        return int(value)

    def event(self, event_id):
        if not re.fullmatch(r"[a-f0-9]{32}", event_id):
            raise ValueError("Événement invalide.")
        event = next((e for e in self.events.list_events() if e.id == event_id), None)
        if event is None:
            raise FileNotFoundError("Événement introuvable.")
        return event

    @staticmethod
    def search_text(value):
        value = unicodedata.normalize("NFKD", value.casefold())
        value = "".join(char for char in value if not unicodedata.combining(char))
        return re.sub(r"[\W_]+", " ", value).strip()

    def search_query(self, value):
        if not isinstance(value, str) or len(value) > 120:
            raise ValueError("Recherche limitée à 120 caractères.")
        return self.search_text(value)

    def list_events(self, offset=0, query=""):
        search = self.search_query(query)
        events = self.events.list_events()
        if search:
            events = [e for e in events if search in self.search_text(
                e.name + " " + datetime.fromtimestamp(e.started_at).strftime("%Y-%m-%d"))]
        return {"items": [{"id": e.id, "name": e.name, "active": e.active,
                           "startedAt": e.started_at,
                           "preparation": {"theme": getattr(e, "preparation", {}).get("theme"),
                                           "profileName": (getattr(e, "preparation", {}).get("profile") or {}).get("name")}}
                          for e in events[offset:offset + self.PAGE_SIZE]],
                "total": len(events),
                "nextOffset": offset + self.PAGE_SIZE if len(events) > offset + self.PAGE_SIZE else None}

    def _records(self, event_id):
        event = self.event(event_id)
        rows = self.events.media_for_event(event_id)
        photo_root = self.config.dossier_photos.resolve()
        video_root = (self.config.base_dir / "livre-or").resolve()
        records = {}

        def add(path, root, created):
            try:
                resolved = path.resolve()
                if not resolved.is_relative_to(root) or not resolved.is_file():
                    return
                suffix = resolved.suffix.lower()
                if suffix not in {".jpg", ".jpeg", ".png", ".gif", ".mp4"}:
                    return
                key = hashlib.sha256((event_id + str(resolved)).encode()).hexdigest()
                records[key] = (resolved, created, "video" if suffix == ".mp4" else "gif" if suffix == ".gif" else "photo")
            except OSError:
                pass  # A file can disappear through the PC administration during a read.

        for row in rows:
            add(row.path, photo_root, row.created_at)
        # Inspect both historical layouts without invoking event_folder(), which migrates files.
        started = datetime.fromtimestamp(event.started_at)
        for folder in (video_root / event_id, video_root / f"soiree_{started:%Y-%m-%d}_{event_id[:8]}"):
            if folder.is_dir() and folder.resolve().is_relative_to(video_root):
                for path in folder.glob("*.mp4"):
                    try:
                        add(path, video_root, path.stat().st_mtime)
                    except OSError:
                        pass
        return records

    def list_media(self, event_id, offset=0, kind="all", query=""):
        search = self.search_query(query)
        if kind not in {"all", "photo", "video"}:
            raise ValueError("Filtre invalide.")
        records = sorted(self._records(event_id).items(), key=lambda item: (item[1][1], item[0]), reverse=True)
        records = [(key, record) for key, record in records
                   if (kind == "all" or (record[2] == "video") == (kind == "video"))
                   and (not search or search in self.search_text(record[0].name))]
        return {"items": [{"id": key, "name": record[0].name, "createdAt": record[1], "kind": record[2]}
                          for key, record in records[offset:offset + self.PAGE_SIZE]],
                "total": len(records),
                "nextOffset": offset + self.PAGE_SIZE if len(records) > offset + self.PAGE_SIZE else None}

    def file(self, event_id, media_id):
        if not re.fullmatch(r"[a-f0-9]{64}", media_id):
            raise ValueError("Média invalide.")
        record = self._records(event_id).get(media_id)
        if record is None:
            raise FileNotFoundError("Média introuvable sur le PC.")
        return record

    def preview(self, record, large=False):
        import cv2
        import numpy as np
        path, _, kind = record
        if kind == "video":
            capture = cv2.VideoCapture(str(path))
            try:
                ok, frame = capture.read()
                if not ok:
                    raise ValueError("Aperçu vidéo indisponible.")
            finally:
                capture.release()
        else:
            # Pillow handles GIF as well as still photos, including Unicode paths.
            from PIL import Image, ImageOps
            with Image.open(path) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
                image.thumbnail((1600, 1600) if large else (360, 360))
                frame = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        edge = 1600 if large else 360
        height, width = frame.shape[:2]
        ratio = min(1, edge / max(height, width))
        if ratio < 1:
            frame = cv2.resize(frame, (max(1, round(width * ratio)), max(1, round(height * ratio))))
        ok, data = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            raise ValueError("Aperçu indisponible.")
        return data.tobytes()
