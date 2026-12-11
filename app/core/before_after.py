"""Chemins des photos Avant/Après rangées avec les photos de l’événement."""
from datetime import datetime
from pathlib import Path

from ..config import Config
from .storage import slugify


def pair_photo_path(config: Config, guest_pseudo: str, event_started_at: float, phase: str) -> Path:
    """Renvoie le chemin durable de la photo ``before`` ou ``after`` de l'invité."""
    if phase not in {"before", "after"}:
        raise ValueError(f"Étape Avant/Après invalide : {phase}")
    guest = slugify(guest_pseudo) or "invite"
    event_date = datetime.fromtimestamp(event_started_at)
    event_folder = config.dossier_photos / f"soiree_{event_date:%Y-%m-%d}" / "avant-apres"
    suffix = "avant" if phase == "before" else "apres"
    return event_folder / f"{guest}-{suffix}.jpg"
