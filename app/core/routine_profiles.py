"""Portable evening settings only; profiles never contain accounts, paths or media."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import unicodedata
import uuid


FEATURE_SETTINGS = {
    "mail": ("mail", "actif", "mail_actif"),
    "backup": ("sauvegarde", "actif", "sauvegarde_active"),
    "gif": ("gif", "actif", "gif_actif"),
    "challenges": ("defis", "actif", "defis_actifs"),
    "guestbook": ("livre_or", "actif", "livre_or_actif"),
    "slideshow": ("general", "second_ecran_active", "second_ecran_active"),
}

PROFILE_LABELS = {
    "countdownSeconds": "Décompte (s)", "poses": "Nombre de poses",
    "betweenPoses": "Délai entre poses (s)", "mirror": "Miroir",
    "liveBackground": "Décor dans l'aperçu", "soundActive": "Sons",
    "soundVolume": "Volume (%)", "mail": "Envoi par mail", "backup": "Sauvegarde",
    "gif": "GIF", "challenges": "Casting / Audition", "guestbook": "Livre d'or vidéo",
    "slideshow": "Diaporama",
}


def validate_values(values):
    ranges = {"countdownSeconds": (1, 10), "poses": (1, 6), "betweenPoses": (1, 10), "soundVolume": (0, 100)}
    if not isinstance(values, dict) or set(values) != set(PROFILE_LABELS):
        raise ValueError("Contenu du profil invalide.")
    for key, value in values.items():
        if key in ranges:
            low, high = ranges[key]
            if type(value) is not int or not low <= value <= high:
                raise ValueError("Valeur de profil invalide : " + PROFILE_LABELS[key])
        elif type(value) is not bool:
            raise ValueError("Valeur de profil invalide : " + PROFILE_LABELS[key])
    return copy.deepcopy(values)


def profile_name(value):
    if not isinstance(value, str):
        raise ValueError("Nom de profil invalide.")
    name = unicodedata.normalize("NFC", value).strip()
    if not 1 <= len(name) <= 60 or any(unicodedata.category(c).startswith("C") for c in name):
        raise ValueError("Choisis un nom de profil de 1 à 60 caractères, sur une ligne.")
    return name


def validate_camera(values):
    keys = {"zoom", "exposureEv", "antiBanding", "flash", "sequenceConsistency"}
    if (not isinstance(values, dict) or set(values) != keys
            or any(type(values[k]) not in (int, float) or not math.isfinite(values[k]) for k in ("zoom", "exposureEv"))
            or not .1 <= values["zoom"] <= 100 or not -100 <= values["exposureEv"] <= 100
            or values["antiBanding"] not in ("auto", "50hz", "60hz")
            or values["flash"] not in ("off", "auto", "on") or type(values["sequenceConsistency"]) is not bool):
        raise ValueError("Réglages caméra du profil invalides.")
    return copy.deepcopy(values)


def camera_from_settings(settings):
    if settings.get("cameraProfileSupported") is not True:
        raise ValueError("Mets à jour l'application Android pour utiliser les profils caméra.")
    if (not settings.get("antiBandingApplied") or settings.get("antiBandingPending")
            or not settings.get("flash", {}).get("applied") or settings.get("cameraProfileApplying")):
        raise ValueError("Attends la confirmation des réglages caméra avant de les associer au profil.")
    return validate_camera({"zoom": settings["zoom"],
                            "exposureEv": settings["exposure"] * settings["exposureStep"],
                            "antiBanding": settings["antiBanding"], "flash": settings["flash"]["mode"],
                            "sequenceConsistency": settings["sequenceConsistencyEnabled"]})


class RoutineProfiles:
    MAX_PROFILES = 30

    def __init__(self, path: Path):
        self.path = path

    def list(self):
        if not self.path.exists():
            return []
        return self.read_catalog(self.path)

    @classmethod
    def read_catalog(cls, path):
        with Path(path).open("rb") as source:
            data = source.read(65537)
        if len(data) > 65536:
            raise ValueError("Fichier de profils trop volumineux (64 Kio maximum).")
        try:
            return cls.validate_catalog(json.loads(data.decode("utf-8-sig")))
        except (ValueError, UnicodeError) as exc:
            raise ValueError("Fichier de profils illisible ou incompatible. Aucun profil écrasé.") from exc

    @classmethod
    def validate_catalog(cls, data):
        try:
            if (not isinstance(data, dict) or set(data) != {"version", "items"}
                    or type(data["version"]) is not int or data["version"] != 1
                    or not isinstance(data["items"], list) or len(data["items"]) > cls.MAX_PROFILES):
                raise ValueError()
            ids, names = set(), set()
            for item in data["items"]:
                if (not isinstance(item, dict) or set(item) not in ({"id", "revision", "name", "values"},
                                                                   {"id", "revision", "name", "values", "camera"})
                        or any(not isinstance(item[k], str) or not re.fullmatch(r"[a-f0-9]{32}", item[k])
                               for k in ("id", "revision"))):
                    raise ValueError()
                name = profile_name(item["name"])
                validate_values(item["values"])
                if "camera" in item:
                    validate_camera(item["camera"])
                if name != item["name"] or item["id"] in ids or name.casefold() in names:
                    raise ValueError()
                ids.add(item["id"])
                names.add(name.casefold())
            return copy.deepcopy(sorted(data["items"], key=lambda item: item["name"].casefold()))
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError("Fichier de profils illisible ou incompatible ; vérifier sur le PC. Aucun profil écrasé.") from exc

    def get(self, profile_id, revision):
        item = next((p for p in self.list() if p["id"] == profile_id), None)
        if item is None or item["revision"] != revision:
            raise ValueError("Le profil a changé ou n'existe plus. Actualise avant de continuer.")
        return item

    def save(self, name, values, profile_id=None, revision=None, camera=None):
        name, values = profile_name(name), validate_values(values)
        items = self.list()
        previous = self.get(profile_id, revision) if profile_id is not None else None
        if previous is None and len(items) >= self.MAX_PROFILES:
            raise ValueError("La limite de 30 profils est atteinte.")
        if any(p["name"].casefold() == name.casefold() and p["id"] != profile_id for p in items):
            raise ValueError("Ce nom est déjà utilisé. Choisis le profil existant pour le mettre à jour.")
        item = {"id": profile_id or uuid.uuid4().hex, "revision": uuid.uuid4().hex, "name": name, "values": values}
        if camera is not None:
            item["camera"] = validate_camera(camera)
        elif previous and "camera" in previous:
            item["camera"] = previous["camera"]
        items = [p for p in items if p["id"] != item["id"]] + [item]
        self._write(items, self.path)
        return item

    @classmethod
    def _write(cls, items, path):
        items = cls.validate_catalog({"version": 1, "items": items})
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
        try:
            temporary.write_text(json.dumps({"version": 1, "items": items}, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

    def export(self, destination, profile_id=None, revision=None):
        if Path(destination).resolve() == self.path.resolve():
            raise ValueError("Choisis un autre fichier que le catalogue de profils utilisé par la borne.")
        items = self.list() if profile_id is None else [self.get(profile_id, revision)]
        if not items:
            raise ValueError("Aucun profil à exporter.")
        self._write(items, destination)
        return len(items)

    @staticmethod
    def catalog_revision(items):
        return hashlib.sha256(json.dumps(sorted(items, key=lambda p: p["id"]),
            sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()

    def preview_import(self, incoming):
        incoming = self.validate_catalog({"version": 1, "items": incoming})
        existing = self.list()
        if not incoming:
            raise ValueError("Ce fichier ne contient aucun profil.")
        if len(existing) + len(incoming) > self.MAX_PROFILES:
            raise ValueError("L'import dépasserait la limite de 30 profils. Aucun profil importé.")
        names = {p["name"].casefold() for p in existing}
        planned = []
        for item in incoming:
            name, number = item["name"], 1
            while name.casefold() in names:
                suffix = " (importé)" if number == 1 else f" (importé {number})"
                name = item["name"][:60 - len(suffix)].rstrip() + suffix
                number += 1
            names.add(name.casefold())
            planned.append(dict(item, name=name, id=uuid.uuid4().hex, revision=uuid.uuid4().hex))
        return {"revision": self.catalog_revision(existing), "items": planned}

    def import_profiles(self, incoming, expected_revision):
        plan = self.preview_import(incoming)
        if plan["revision"] != expected_revision:
            raise ValueError("La liste des profils a changé. Relance l'import pour vérifier les nouveaux noms.")
        self._write(self.list() + plan["items"], self.path)
        return plan["items"]
