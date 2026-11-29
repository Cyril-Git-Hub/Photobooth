"""Personnalise le décor Street Fighter avec le pseudo et le combattant tiré au sort."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _font(size: int):
    for name in ("impact.ttf", "DejaVuSansCondensed-BoldOblique.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # CompatibilitÃ© Pillow avant la prise en charge de size.
        return ImageFont.load_default()


def _label(canvas: Image.Image, text: str, center_x: int, y: int, max_width: int) -> None:
    draw = ImageDraw.Draw(canvas)
    size = 43
    font = _font(size)
    text = text.upper().strip() or "INVITÉ"
    while draw.textlength(text, font=font) > max_width and size > 20:
        size -= 2
        font = _font(size)
    draw.rectangle((center_x - max_width // 2, y - 4,
                    center_x + max_width // 2, y + 48), fill=(5, 9, 17))
    bounds = draw.textbbox((0, 0), text, font=font)
    x = center_x - (bounds[2] - bounds[0]) // 2
    draw.text((x, y), text, font=font, fill=(255, 255, 255), stroke_width=1,
              stroke_fill=(30, 30, 30))


def _fighter_rgba(path: Path) -> Image.Image | None:
    """Charge le PNG transparent tel quel ; aucun détourage ou retrait de couleur."""
    try:
        with Image.open(path) as source:
            fighter = source.convert("RGBA")
    except (OSError, ValueError):
        return None
    bounds = fighter.getchannel("A").getbbox()
    return fighter.crop(bounds) if bounds else None


def customize_fight_background(background_bgr: np.ndarray, guest_pseudo: str,
                               fighter_path: Path) -> np.ndarray:
    """Conserve l'affiche, remplace ses deux libellés et pose le héros à droite."""
    height, width = background_bgr.shape[:2]
    # Efface la jauge "SUPER" en bas : le héros est incrusté dans cette zone.
    hud_top, hud_bottom = round(height * 0.88), round(height * 0.98)
    hud_height = hud_bottom - hud_top
    texture_top = max(0, hud_top - hud_height)
    for left, right in ((0, round(width * 0.34)), (round(width * 0.66), width)):
        # Le sol situé juste au-dessus des jauges fournit une texture crédible sans
        # l'inpainting, qui bloquait plusieurs secondes sur cette grande zone masquée.
        texture = background_bgr[texture_top:hud_top, left:right]
        if texture.shape[0] != hud_height:
            texture = cv2.resize(texture, (right - left, hud_height), interpolation=cv2.INTER_LINEAR)
        background_bgr[hud_top:hud_bottom, left:right] = cv2.flip(texture, 0)
    # Le fond fourni est en 3:2, alors que la webcam est 16:9. Une légère mise à
    # l'échelle verticale garde visibles les libellés et la jauge du haut.
    target_height = round(width * 9 / 16)
    resized = cv2.resize(background_bgr, (width, target_height), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
    canvas = Image.fromarray(rgb)
    scale_x, scale_y = width / 1536, target_height / 864
    _label(canvas, guest_pseudo, round(350 * scale_x), round(48 * scale_y), round(360 * scale_x))
    _label(canvas, fighter_path.stem, round(1175 * scale_x), round(48 * scale_y), round(410 * scale_x))

    fighter = _fighter_rgba(fighter_path)
    if fighter is None:
        raise ValueError(f"Image du hÃ©ros illisible : {fighter_path}")
    box_width, box_height = round(width * 0.32), round(target_height * 0.68)
    scale = min(box_width / fighter.width, box_height / fighter.height)
    fw, fh = max(1, round(fighter.width * scale)), max(1, round(fighter.height * scale))
    layer = fighter.resize((fw, fh), Image.Resampling.LANCZOS)
    x = width - fw - round(width * 0.035)
    y = target_height - fh - round(target_height * 0.04)
    canvas.paste(layer, (x, y), layer)
    return cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR)
