"""Enregistrement dans photos/soiree_DATE ou photos/hors-soiree_DATE."""
from __future__ import annotations

import logging
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from ..config import Config

log = logging.getLogger(__name__)

JPEG_QUALITY = 98
POSES_DIR = "poses"   # poses individuelles, dans le dossier du jour
ORIGINALS_DIR = "originaux"  # JPEG natifs smartphone, sans réencodage


def slugify(text: str, max_len: int = 40) -> str:
    """« Léa Martin » -> « lea-martin » : sûr pour un nom de fichier Windows."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9]+", "-", ascii_text).strip("-").lower()
    return slug[:max_len].strip("-")


def next_photo_path(config: Config, guest_name: str = "", now: datetime | None = None,
                    event_started_at: datetime | None = None) -> Path:
    now = now or datetime.now()
    category = "soiree" if event_started_at is not None else "hors-soiree"
    date = event_started_at or now
    folder = config.dossier_photos / f"{category}_{date:%Y-%m-%d}"
    stem = now.strftime("%H%M%S")
    slug = slugify(guest_name)
    if slug:
        stem = f"{stem}_{slug}"
    candidate = folder / f"{stem}.jpg"
    counter = 2
    while candidate.exists():  # deux photos dans la même seconde
        candidate = folder / f"{stem}_{counter}.jpg"
        counter += 1
    return candidate


def _write_jpeg(frame, dest: Path) -> None:
    """Écrit une image BGR en JPEG.

    - cv2.imwrite échoue en silence si le chemin contient des accents sous Windows :
      on encode en mémoire puis on écrit nous-mêmes.
    - Écriture dans un fichier temporaire puis renommage : un diaporama qui surveille le
      dossier ne verra jamais une photo à moitié écrite.
    """
    ok, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise ValueError("Encodage JPEG impossible")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".jpg.tmp")
    tmp.write_bytes(buffer.tobytes())
    os.replace(tmp, dest)


def load_photo(path: Path):
    """Lit une photo BGR, y compris si son chemin Windows contient des caractères accentués."""
    data = np.fromfile(path, dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Image illisible : {path}")
    return image


def replace_photo(path: Path, frame) -> None:
    """Remplace atomiquement une photo après validation d'un rendu."""
    _write_jpeg(frame, path)
    log.info("Photo mise à jour : %s", path)


def save_original_jpegs(output_path: Path, jpegs: list[bytes]) -> list[Path]:
    """Conserve les JPEG smartphone tels que reçus, à côté du résultat traité."""
    if not jpegs:
        return []
    destinations = [output_path.parent / ORIGINALS_DIR / (
        f"{output_path.stem}.jpg" if len(jpegs) == 1
        else f"{output_path.stem}_pose{index}.jpg")
        for index in range(1, len(jpegs) + 1)]
    created: list[Path] = []
    temporary_files: list[Path] = []
    try:
        for dest, jpeg in zip(destinations, jpegs):
            if not jpeg.startswith(b"\xff\xd8") or not jpeg.endswith(b"\xff\xd9"):
                raise ValueError("Le JPEG original reçu du smartphone est incomplet")
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                raise FileExistsError(f"Un original existe déjà : {dest.name}")
            tmp = dest.with_suffix(".jpg.tmp")
            temporary_files.append(tmp)
            with tmp.open("wb") as output:
                output.write(jpeg)
                output.flush()
                os.fsync(output.fileno())
            os.replace(tmp, dest)
            created.append(dest)
    except Exception:
        for path in temporary_files:
            path.unlink(missing_ok=True)
        for path in created:
            path.unlink(missing_ok=True)
        raise
    log.info("JPEG smartphone original conservé : %s (%d fichier(s))", destinations[0], len(destinations))
    return destinations


def save_photo(config: Config, frame, guest_name: str = "", now: datetime | None = None,
               event_started_at: datetime | None = None) -> Path:
    """Enregistre une image BGR en JPEG et renvoie son chemin."""
    path = next_photo_path(config, guest_name, now, event_started_at)
    _write_jpeg(frame, path)
    log.info("Photo enregistrée : %s", path)
    return path


def save_strip(config: Config, strip, poses, guest_name: str = "",
               now: datetime | None = None,
               event_started_at: datetime | None = None) -> tuple[Path, list[Path]]:
    """Enregistre la bande photomaton et ses poses individuelles (dans le sous-dossier poses/).

    La bande est ce qui sera envoyé et affiché ; les poses sont gardées au cas où. Si une écriture échoue,
    tout ce qui vient d'être créé est supprimé : jamais de bande sans ses poses, ni de poses orphelines.
    """
    strip_path = next_photo_path(config, guest_name, now, event_started_at)
    created: list[Path] = []
    pose_paths: list[Path] = []
    try:
        _write_jpeg(strip, strip_path)
        created.append(strip_path)
        for index, pose in enumerate(poses, start=1):
            dest = strip_path.parent / POSES_DIR / f"{strip_path.stem}_pose{index}.jpg"
            _write_jpeg(pose, dest)
            created.append(dest)
            pose_paths.append(dest)
    except Exception:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    log.info("Bande enregistrée : %s (%d poses)", strip_path, len(pose_paths))
    return strip_path, pose_paths
