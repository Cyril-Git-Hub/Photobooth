"""Événements persistants et index privé des résultats photo par adresse mail."""
from __future__ import annotations

import logging
import json
import unicodedata
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from ..config import Config

log = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    started_at REAL NOT NULL,
    active INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_events_single_active ON events(active) WHERE active = 1;
CREATE TABLE IF NOT EXISTS photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL REFERENCES events(id),
    email TEXT NOT NULL,
    first_name TEXT NOT NULL DEFAULT '',
    last_name TEXT NOT NULL DEFAULT '',
    photo_path TEXT NOT NULL,
    media_type TEXT NOT NULL,
    created_at REAL NOT NULL,
    UNIQUE(event_id, email, photo_path)
);
CREATE INDEX IF NOT EXISTS idx_event_photos ON photos(event_id, email, created_at);
CREATE TABLE IF NOT EXISTS event_media (
    event_id TEXT NOT NULL REFERENCES events(id),
    photo_path TEXT NOT NULL,
    media_type TEXT NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY(event_id, photo_path)
);
"""


@dataclass(frozen=True)
class Event:
    id: str
    name: str
    started_at: float
    active: bool
    preparation: dict = field(default_factory=dict)


def event_name(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("Nom d’événement invalide.")
    name = unicodedata.normalize("NFC", value).strip()
    if not 1 <= len(name) <= 80 or any(unicodedata.category(c).startswith("C") for c in name):
        raise ValueError("Choisis un nom d’événement de 1 à 80 caractères, sur une ligne.")
    return name


@dataclass(frozen=True)
class GuestPhotos:
    email: str
    first_name: str
    last_name: str
    count: int

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip() or self.email


@dataclass(frozen=True)
class PhotoRecord:
    path: Path
    media_type: str
    created_at: float


class EventStore:
    """Index indépendant de la file de mails ; il reste disponible après redémarrage."""

    def __init__(self, config: Config) -> None:
        self.path = config.dossier_donnees / "soirees.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection, connection:
            connection.executescript(_SCHEMA)
            if "preparation" not in {row[1] for row in connection.execute("PRAGMA table_info(events)")}:
                connection.execute("ALTER TABLE events ADD COLUMN preparation TEXT NOT NULL DEFAULT '{}'")

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.path), timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @staticmethod
    def _event(row: sqlite3.Row | None) -> Event | None:
        if row is None:
            return None
        preparation = json.loads(row["preparation"])
        return Event(row["id"], row["name"], row["started_at"], bool(row["active"]), preparation)

    def active_event(self) -> Event | None:
        with closing(self._connect()) as connection:
            row = connection.execute("SELECT * FROM events WHERE active = 1").fetchone()
        return self._event(row)

    def list_events(self) -> list[Event]:
        with closing(self._connect()) as connection:
            rows = connection.execute("SELECT * FROM events ORDER BY started_at DESC").fetchall()
        return [self._event(row) for row in rows if row is not None]

    def start_event(self, now: datetime | None = None, *, name: str | None = None,
                    preparation: dict | None = None, before_commit=None, guest_selection=None) -> Event:
        now = now or datetime.now()
        started_at = now.timestamp()
        event_id = uuid4().hex
        name = event_name(name) if name is not None else f"Événement du {now:%d/%m/%Y à %H:%M}"
        serialized = json.dumps(preparation or {}, ensure_ascii=False)
        with closing(self._connect()) as connection, connection:
            connection.execute("UPDATE events SET active = 0 WHERE active = 1")
            connection.execute("INSERT INTO events (id, name, started_at, active, preparation) VALUES (?, ?, ?, 1, ?)",
                               (event_id, name, started_at, serialized))
            if guest_selection is not None:
                from .guest_directory import GuestDirectory
                if GuestDirectory.revision(connection) != guest_selection["revision"]:
                    raise ValueError("Les invités ont changé. Actualise la préparation.")
                # Schema was initialized while validating the preparation, before this transaction.
                GuestDirectory.compose(connection, event_id, guest_selection["mode"], guest_selection["groupIds"])
            if before_commit is not None:
                before_commit()
        event = Event(event_id, name, started_at, True, json.loads(serialized))
        log.info("Nouvel événement démarré : %s (%s)", name, event_id)
        return event

    def end_event(self) -> Event | None:
        """Cloture la soiree active sans supprimer son historique ni ses photos."""
        with closing(self._connect()) as connection, connection:
            row = connection.execute("SELECT * FROM events WHERE active = 1").fetchone()
            if row is None:
                return None
            connection.execute("UPDATE events SET active = 0 WHERE id = ?", (row["id"],))
        event = replace(self._event(row), active=False)
        log.info("Soiree terminee : %s (%s)", event.name, event.id)
        return event

    def record_photo(self, event_id: str, email: str, first_name: str, last_name: str,
                     path: Path, media_type: str, now: datetime | None = None) -> None:
        email = email.strip().casefold()
        if not email or not event_id or not path.is_file():
            return
        timestamp = (now or datetime.now()).timestamp()
        with closing(self._connect()) as connection, connection:
            connection.execute(
                "INSERT OR IGNORE INTO photos "
                "(event_id, email, first_name, last_name, photo_path, media_type, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (event_id, email, first_name.strip(), last_name.strip(), str(path.resolve()), media_type, timestamp),
            )

    def record_media(self, event_id: str, path: Path, media_type: str) -> None:
        """Index a validated result, including guests who did not supply email."""
        if not event_id or not path.is_file():
            return
        with closing(self._connect()) as connection, connection:
            connection.execute(
                "INSERT OR IGNORE INTO event_media VALUES (?, ?, ?, ?)",
                (event_id, str(path.resolve()), media_type, datetime.now().timestamp()))

    def media_for_event(self, event_id: str) -> list[PhotoRecord]:
        """Validated results, including the historical email-based index."""
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT photo_path, MIN(media_type) AS media_type, MAX(created_at) AS created_at FROM ("
                "SELECT photo_path, media_type, created_at FROM photos WHERE event_id = ? UNION ALL "
                "SELECT photo_path, media_type, created_at FROM event_media WHERE event_id = ?) "
                "GROUP BY photo_path", (event_id, event_id)).fetchall()
        return [PhotoRecord(Path(row["photo_path"]), row["media_type"], row["created_at"]) for row in rows]

    def guests(self, event_id: str) -> list[GuestPhotos]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT email, MIN(first_name) AS first_name, MIN(last_name) AS last_name, COUNT(*) AS count "
                "FROM photos WHERE event_id = ? GROUP BY email ORDER BY first_name COLLATE NOCASE, "
                "last_name COLLATE NOCASE, email COLLATE NOCASE", (event_id,)
            ).fetchall()
        return [GuestPhotos(row["email"], row["first_name"], row["last_name"], row["count"]) for row in rows]

    def photos_for_guest(self, event_id: str, email: str) -> list[PhotoRecord]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT photo_path, media_type, created_at FROM photos "
                "WHERE event_id = ? AND email = ? ORDER BY created_at, id", (event_id, email.casefold())
            ).fetchall()
        return [PhotoRecord(Path(row["photo_path"]), row["media_type"], row["created_at"]) for row in rows]
