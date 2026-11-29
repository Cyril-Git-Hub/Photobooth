"""Composition d'une affiche Wanted autour de la photo prise par le photobooth."""
from __future__ import annotations

import random
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SIZE = (900, 1300)
PHOTO_BOX = (65, 220, 835, 815)
PAPER = (218, 206, 187)
INK = (49, 38, 31)
SERIF_BOLD = ("georgiab.ttf", "timesbd.ttf", "DejaVuSerifCondensed-Bold.ttf",
              "LiberationSerif-Bold.ttf")
SERIF = ("georgia.ttf", "times.ttf", "DejaVuSerif.ttf", "LiberationSerif-Regular.ttf")


def _font(size: int, bold: bool = False):
    for name in SERIF_BOLD if bold else SERIF:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _centered(draw: ImageDraw.ImageDraw, text: str, y: int, font, fill=INK) -> None:
    box = draw.textbbox((0, 0), text, font=font)
    draw.text(((SIZE[0] - (box[2] - box[0])) / 2, y), text, font=font, fill=fill)


def _accusation_lines(draw: ImageDraw.ImageDraw, accusation: str, font, width: int) -> list[str]:
    words = accusation.split()
    lines: list[str] = []
    line = ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if line and draw.textlength(candidate, font=font) > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines


@lru_cache(maxsize=32)
def _poster_template(accusation: str, bounty: int) -> np.ndarray:
    """Construit une seule fois le papier et ses textes pour l'aperçu webcam."""
    width, height = SIZE
    paper = Image.new("RGB", SIZE, PAPER)
    draw = ImageDraw.Draw(paper)

    # Quelques marques discrètes donnent au papier un aspect d'affiche ancienne.
    rng = random.Random(18)
    for _ in range(180):
        x, y = rng.randrange(width), rng.randrange(height)
        shade = rng.choice(((191, 178, 157), (230, 221, 205), (202, 187, 166)))
        draw.ellipse((x, y, x + rng.randrange(1, 4), y + rng.randrange(1, 4)), fill=shade)
    draw.rectangle((8, 8, width - 9, height - 9), outline=(91, 73, 57), width=3)
    for y in range(24, height - 20, 38):
        draw.line((10, y, 20, y + 3), fill=(142, 124, 101), width=2)
        draw.line((width - 20, y + 3, width - 10, y), fill=(142, 124, 101), width=2)

    wanted_font = _font(155, bold=True)
    _centered(draw, "WANTED", 25, wanted_font)

    draw = ImageDraw.Draw(paper)
    left, top, right, bottom = PHOTO_BOX
    draw.rectangle((left, top, right, bottom), fill=(255, 255, 255))
    draw.rectangle((left - 3, top - 3, right + 3, bottom + 3), outline=INK, width=5)

    _centered(draw, "DEAD OR ALIVE", 833, _font(57, bold=True))
    accusation_font = _font(40, bold=True)
    lines = _accusation_lines(draw, accusation.upper(), accusation_font, width - 100)
    while len(lines) > 2 or any(draw.textlength(line, font=accusation_font) > width - 100 for line in lines):
        accusation_font = _font(max(24, accusation_font.size - 2), bold=True)
        lines = _accusation_lines(draw, accusation.upper(), accusation_font, width - 100)
        if accusation_font.size <= 24:
            break
    line_height = accusation_font.size + 7
    y = 914
    for line in lines[:2]:
        _centered(draw, line, y, accusation_font)
        y += line_height

    # Volutes latérales, dans l'esprit des ornements de l'affiche de référence.
    for side_x in (33, width - 33):
        for cy in (870, 985, 1100):
            draw.arc((side_x - 15, cy - 25, side_x + 15, cy + 25), 40, 320, fill=INK, width=5)
        draw.line((side_x, 850, side_x, 1132), fill=INK, width=3)

    currency_font = _font(57, bold=True)
    draw.text((70, 1168), "$B", font=currency_font, fill=INK)
    dollar_width = draw.textlength("$", font=currency_font)
    bar_x = round(70 + dollar_width + draw.textlength("B", font=currency_font) * 0.52)
    draw.line((bar_x, 1177, bar_x, 1225), fill=INK, width=4)
    amount = f"{bounty:,}"
    amount_font = _font(52, bold=True)
    while draw.textlength(amount, font=amount_font) > 465:
        amount_font = _font(amount_font.size - 2, bold=True)
    draw.text((155, 1176), amount, font=amount_font, fill=INK)
    draw.text((650, 1190), "LOLA • 18 ANS", font=_font(28, bold=True), fill=INK)

    return cv2.cvtColor(np.asarray(paper), cv2.COLOR_RGB2BGR)


def stamp_wanted_poster(frame_bgr: np.ndarray, accusation: str, bounty: int) -> np.ndarray:
    """Insère la caméra dans le cadre de l'affiche, pour l'aperçu et la photo finale."""
    canvas = _poster_template(accusation, bounty).copy()
    left, top, right, bottom = PHOTO_BOX
    target_width, target_height = right - left, bottom - top
    source_height, source_width = frame_bgr.shape[:2]
    scale = max(target_width / source_width, target_height / source_height)
    resized = cv2.resize(frame_bgr,
                         (round(source_width * scale), round(source_height * scale)),
                         interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    crop_y = (resized.shape[0] - target_height) // 2
    crop_x = (resized.shape[1] - target_width) // 2
    canvas[top:bottom, left:right] = resized[crop_y:crop_y + target_height,
                                              crop_x:crop_x + target_width]
    return canvas
