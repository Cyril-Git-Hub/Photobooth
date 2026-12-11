"""Owner-managed people and groups; each event gets its own materialized roster."""
from contextlib import closing
import json
import re
import sqlite3
import unicodedata
from uuid import uuid4

from .emails import is_valid_email, normalize_email
from .guests import Guest, GuestListError, load_guests, normalize_text

SCHEMA = """
CREATE TABLE IF NOT EXISTS directory_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS people (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS guest_groups (id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS group_people (
 group_id TEXT REFERENCES guest_groups(id) ON DELETE CASCADE,
 person_id TEXT REFERENCES people(id), PRIMARY KEY(group_id, person_id));
CREATE TABLE IF NOT EXISTS event_rosters (event_id TEXT PRIMARY KEY REFERENCES events(id), sources TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS event_people (
 event_id TEXT REFERENCES events(id), person_id TEXT REFERENCES people(id), data TEXT NOT NULL,
 PRIMARY KEY(event_id, person_id));
"""
FIELDS = ("last_name", "first_name", "email", "pseudo", "sex")


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{32}", value):
        raise ValueError("Référence d'invité ou de groupe invalide.")
    return value


def text(value, limit=80):
    if not isinstance(value, str):
        raise ValueError("Texte invalide.")
    value = unicodedata.normalize("NFC", value).strip()
    if len(value) > limit or any(unicodedata.category(c).startswith("C") for c in value):
        raise ValueError(f"Texte limité à {limit} caractères, sur une ligne.")
    return value


def person_values(values):
    if not isinstance(values, dict) or set(values) != set(FIELDS):
        raise ValueError("Fiche d'invité invalide.")
    result = {key: text(values[key], 254 if key == "email" else 80) for key in FIELDS}
    result["email"] = normalize_email(result["email"])
    if not any(result[k] for k in ("last_name", "first_name", "pseudo")):
        raise ValueError("Renseigne au moins un nom, un prénom ou un pseudo.")
    if result["email"] and not is_valid_email(result["email"]):
        raise ValueError("Adresse mail invalide.")
    if result["sex"] not in ("", "M", "F"):
        raise ValueError("Choisis M, F ou non renseigné pour la couleur de la fiche.")
    return result


class GuestDirectory:
    PAGE_SIZE = 20

    def __init__(self, events):
        self.events = events
        with closing(events._connect()) as db, db:
            db.executescript(SCHEMA)
            if "deleted" not in {row[1] for row in db.execute("PRAGMA table_info(people)")}:
                db.execute("ALTER TABLE people ADD COLUMN deleted INTEGER NOT NULL DEFAULT 0")
            db.execute("INSERT OR IGNORE INTO directory_state VALUES ('revision', ?)", (uuid4().hex,))

    @staticmethod
    def revision(db):
        return db.execute("SELECT value FROM directory_state WHERE key='revision'").fetchone()[0]

    @staticmethod
    def touch(db):
        db.execute("UPDATE directory_state SET value=? WHERE key='revision'", (uuid4().hex,))

    @staticmethod
    def enabled(db):
        return db.execute("SELECT 1 FROM directory_state WHERE key='enabled'").fetchone() is not None

    @staticmethod
    def enable(db):
        db.execute("INSERT OR IGNORE INTO directory_state VALUES ('enabled', '1')")

    def summary(self):
        with closing(self.events._connect()) as db:
            return {"revision": self.revision(db), "enabled": self.enabled(db),
                    "personCount": db.execute("SELECT COUNT(*) FROM people WHERE deleted=0").fetchone()[0],
                    "groups": [{"id": row[0], "name": row[1], "count": row[2]} for row in db.execute(
                        "SELECT g.id,g.name,COUNT(p.person_id) FROM guest_groups g LEFT JOIN group_people p ON p.group_id=g.id "
                        "GROUP BY g.id ORDER BY g.name COLLATE NOCASE")]}

    def page(self, query="", offset=0, group_id="", event_id="", only_event=False, sort="name", descending=False):
        query = text(query, 120)
        if sort not in ("name", "email", "event") or type(descending) is not bool:
            raise ValueError("Tri d'invités invalide.")
        if type(offset) is not int or offset < 0 or offset > 10000:
            raise ValueError("Page invalide.")
        if type(only_event) is not bool:
            raise ValueError("Filtre d'invités invalide.")
        if not isinstance(group_id, str) or not isinstance(event_id, str):
            raise ValueError("Référence de liste invalide.")
        with closing(self.events._connect()) as db:
            if group_id:
                identifier(group_id)
            if event_id:
                self.require_event(db, event_id)
            members = {row[0] for row in db.execute("SELECT person_id FROM group_people WHERE group_id=?", (group_id,))} if group_id else None
            roster = {row[0] for row in db.execute("SELECT person_id FROM event_people WHERE event_id=?", (event_id,))} if event_id else set()
            if event_id and not db.execute("SELECT 1 FROM event_rosters WHERE event_id=?", (event_id,)).fetchone():
                roster = {r[0] for r in db.execute("SELECT id FROM people WHERE deleted=0")}
            rows = []
            tokens = normalize_text(query).split()
            for row in db.execute("SELECT id,data FROM people WHERE deleted=0"):
                value = json.loads(row[1])
                if members is not None and row[0] not in members:
                    continue
                if only_event and row[0] not in roster:
                    continue
                if not all(token in normalize_text(" ".join(value.values())) for token in tokens):
                    continue
                rows.append({"id": row[0], "values": value, "inEvent": row[0] in roster})
            def sort_key(row):
                name = normalize_text(Guest(**row["values"]).display_name)
                primary = {"name": name, "email": normalize_text(row["values"]["email"]), "event": row["inEvent"]}[sort]
                return primary, name, row["id"]
            rows.sort(key=sort_key, reverse=descending)
            items = rows[offset:offset + self.PAGE_SIZE]
            for item in items:
                item["groupIds"] = [r[0] for r in db.execute("SELECT group_id FROM group_people WHERE person_id=?", (item["id"],))]
            return {**self.summary(), "items": items, "total": len(rows),
                    "offset": offset, "eventCount": len(roster), "eventId": event_id,
                    "eventConfigured": bool(event_id and db.execute("SELECT 1 FROM event_rosters WHERE event_id=?", (event_id,)).fetchone())}

    @staticmethod
    def require_event(db, event_id, active=False):
        identifier(event_id)
        row = db.execute("SELECT active FROM events WHERE id=?", (event_id,)).fetchone()
        if row is None or (active and not row[0]):
            raise ValueError("Choisis l'événement actif ; son historique reste inchangé.")

    @staticmethod
    def group_ids(db, ids):
        if not isinstance(ids, list) or len(ids) > 100 or len(set(map(str, ids))) != len(ids):
            raise ValueError("Sélection de groupes invalide.")
        for value in ids:
            identifier(value)
            if not db.execute("SELECT 1 FROM guest_groups WHERE id=?", (value,)).fetchone():
                raise ValueError("Un groupe n'est plus disponible. Actualise.")
        return ids

    @classmethod
    def roster_ids(cls, db, mode, group_ids):
        cls.group_ids(db, group_ids)
        if mode not in ("all", "groups"):
            raise ValueError("Choix de liste invalide.")
        if mode == "all":
            return {r[0] for r in db.execute("SELECT id FROM people WHERE deleted=0")}
        return {r[0] for group in group_ids for r in db.execute("SELECT person_id FROM group_people WHERE group_id=?", (group,))}

    @classmethod
    def compose(cls, db, event_id, mode, group_ids, merge=False):
        ids = cls.roster_ids(db, mode, group_ids)
        if not merge:
            db.execute("DELETE FROM event_people WHERE event_id=?", (event_id,))
        for person_id in ids:
            data = db.execute("SELECT data FROM people WHERE id=?", (person_id,)).fetchone()[0]
            db.execute("INSERT OR IGNORE INTO event_people VALUES (?,?,?)", (event_id, person_id, data))
        db.execute("INSERT OR REPLACE INTO event_rosters VALUES (?,?)", (event_id, json.dumps({"mode": mode, "groupIds": group_ids})))
        cls.touch(db)

    def mutate(self, body):
        operation = body.get("operation")
        shapes = {
            "personSave": {"personId", "values", "groupIds"}, "groupSave": {"groupId", "name"},
            "personDelete": {"personId"},
            "groupDelete": {"groupId"}, "eventGuest": {"eventId", "personId", "present"},
            "eventGuestsCompose": {"eventId", "mode", "groupIds", "merge"},
        }
        if operation not in shapes or set(body) != shapes[operation] | {"operation", "expectedRevision"}:
            raise ValueError("Opération d'invités invalide.")
        if operation in ("personSave", "groupSave") and not isinstance(body["personId" if operation == "personSave" else "groupId"], str):
            raise ValueError("Référence de fiche ou de groupe invalide.")
        with closing(self.events._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if body["expectedRevision"] != self.revision(db):
                raise ValueError("Les invités ou groupes ont changé. Actualise avant d'enregistrer.")
            if operation == "personSave":
                values = person_values(body["values"])
                groups = self.group_ids(db, body["groupIds"])
                person_id = body["personId"]
                if person_id:
                    identifier(person_id)
                    if not db.execute("SELECT 1 FROM people WHERE id=? AND deleted=0", (person_id,)).fetchone():
                        raise ValueError("Fiche introuvable.")
                else:
                    if db.execute("SELECT COUNT(*) FROM people WHERE deleted=0").fetchone()[0] >= 10000:
                        raise ValueError("La base est limitée à 10 000 personnes.")
                    person_id = uuid4().hex
                data = json.dumps(values, ensure_ascii=False)
                db.execute("INSERT INTO people (id,data) VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data", (person_id, data))
                db.execute("DELETE FROM group_people WHERE person_id=?", (person_id,))
                db.executemany("INSERT INTO group_people VALUES (?,?)", [(g, person_id) for g in groups])
                db.execute("UPDATE event_people SET data=? WHERE person_id=? AND event_id IN (SELECT id FROM events WHERE active=1)", (data, person_id))
                self.enable(db)
            elif operation == "personDelete":
                person_id = identifier(body["personId"])
                if not db.execute("SELECT 1 FROM people WHERE id=? AND deleted=0", (person_id,)).fetchone():
                    raise ValueError("Fiche introuvable.")
                # Freeze implicit rosters before hiding the person; past events keep their snapshot.
                implicit = db.execute("SELECT id FROM events WHERE id NOT IN (SELECT event_id FROM event_rosters)").fetchall()
                for event in implicit:
                    self.compose(db, event[0], "all", [])
                db.execute("UPDATE people SET deleted=1 WHERE id=?", (person_id,))
                db.execute("DELETE FROM group_people WHERE person_id=?", (person_id,))
                db.execute("DELETE FROM event_people WHERE person_id=? AND event_id IN (SELECT id FROM events WHERE active=1)", (person_id,))
            elif operation == "groupSave":
                name = text(body["name"])
                if not name:
                    raise ValueError("Donne un nom au groupe.")
                group_id = body["groupId"]
                if group_id:
                    identifier(group_id)
                    if not db.execute("SELECT 1 FROM guest_groups WHERE id=?", (group_id,)).fetchone():
                        raise ValueError("Groupe introuvable.")
                elif db.execute("SELECT COUNT(*) FROM guest_groups").fetchone()[0] >= 100:
                    raise ValueError("La base est limitée à 100 groupes.")
                if any(r[0] != group_id and normalize_text(r[1]) == normalize_text(name) for r in db.execute("SELECT id,name FROM guest_groups")):
                    raise ValueError("Un groupe porte déjà ce nom.")
                db.execute("INSERT INTO guest_groups VALUES (?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name", (group_id or uuid4().hex, name))
            elif operation == "groupDelete":
                db.execute("DELETE FROM guest_groups WHERE id=?", (identifier(body["groupId"]),))
            else:
                event_id = body["eventId"]
                self.require_event(db, event_id, active=True)
                if operation == "eventGuestsCompose":
                    if type(body["merge"]) is not bool:
                        raise ValueError("Choix de liste invalide.")
                    self.compose(db, event_id, body["mode"], body["groupIds"], body["merge"])
                else:
                    person_id = identifier(body["personId"])
                    row = db.execute("SELECT data FROM people WHERE id=? AND deleted=0", (person_id,)).fetchone()
                    if row is None or type(body["present"]) is not bool:
                        raise ValueError("Invité invalide.")
                    # Preserve the implicit all-people list before its first individual adjustment.
                    if not db.execute("SELECT 1 FROM event_rosters WHERE event_id=?", (event_id,)).fetchone():
                        self.compose(db, event_id, "all", [])
                    if body["present"]:
                        db.execute("INSERT OR IGNORE INTO event_people VALUES (?,?,?)", (event_id, person_id, row[0]))
                    else:
                        db.execute("DELETE FROM event_people WHERE event_id=? AND person_id=?", (event_id, person_id))
                self.enable(db)
            self.touch(db)

    def import_file(self, path, expected_revision):
        guests = load_guests(path)
        validated = [person_values({key: getattr(g, key) if key != "sex" or g.sex in ("", "M", "F") else "" for key in FIELDS}) for g in guests]
        with closing(self.events._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if self.revision(db) != expected_revision:
                raise ValueError("La base a changé. Actualise avant l'import.")
            existing = {tuple(json.loads(r[0])[k] for k in FIELDS) for r in db.execute("SELECT data FROM people")}
            additions = []
            for values in validated:
                key = tuple(values[k] for k in FIELDS)
                if key not in existing:
                    additions.append((uuid4().hex, json.dumps(values, ensure_ascii=False)))
                    existing.add(key)
            if db.execute("SELECT COUNT(*) FROM people WHERE deleted=0").fetchone()[0] + len(additions) > 10000:
                raise ValueError("La base est limitée à 10 000 personnes.")
            db.executemany("INSERT INTO people (id,data) VALUES (?,?)", additions)
            self.enable(db)
            self.touch(db)
            return len(additions), len(validated) - len(additions)

    def guests(self, event_id=""):
        with closing(self.events._connect()) as db:
            if not self.enabled(db):
                return None # Compatibility until the first explicit import/creation.
            configured = event_id and db.execute("SELECT 1 FROM event_rosters WHERE event_id=?", (event_id,)).fetchone()
            rows = db.execute("SELECT data FROM event_people WHERE event_id=?", (event_id,)) if configured else db.execute("SELECT data FROM people WHERE deleted=0")
            return sorted([Guest(**json.loads(row[0])) for row in rows], key=lambda g: normalize_text(g.display_name))


def event_guests(config, events, event_id=""):
    try:
        directory = GuestDirectory(events)
        guests = directory.guests(event_id)
    except sqlite3.Error as error:
        raise GuestListError("La base d'invités est indisponible. Demande à l'organisateur de vérifier son stockage sur le PC.") from error
    return load_guests(config.fichier_invites) if guests is None else guests
