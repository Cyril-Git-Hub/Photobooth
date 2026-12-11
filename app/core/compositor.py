"""Mélange de la personne détourée avec le décor choisi."""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

import cv2
import numpy as np

from .segmentation import Segmenter

log = logging.getLogger(__name__)

STATS_EVERY = 60          # une ligne de statistiques dans les logs toutes les N images d'aperçu
MaskModifier = Callable[[np.ndarray, np.ndarray], np.ndarray]


def cover_resize(image: np.ndarray, width: int, height: int) -> np.ndarray:
    """Remplit exactement width x height : redimensionne puis recadre au centre (aucune déformation)."""
    src_h, src_w = image.shape[:2]
    scale = max(width / src_w, height / src_h)
    new_w, new_h = max(width, round(src_w * scale)), max(height, round(src_h * scale))
    interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    resized = cv2.resize(image, (new_w, new_h), interpolation=interpolation)
    x, y = (new_w - width) // 2, (new_h - height) // 2
    return np.ascontiguousarray(resized[y:y + height, x:x + width])


def crop_to_portrait(frame: np.ndarray) -> np.ndarray:
    """Recadre au centre en 9:16 sans déformer l'image."""
    height, width = frame.shape[:2]
    crop_width = max(1, min(width, round(height * 9 / 16)))
    left = (width - crop_width) // 2
    return np.ascontiguousarray(frame[:, left:left + crop_width])


def crop_to_landscape(frame: np.ndarray) -> np.ndarray:
    """Recadre au centre en 16:9 sans agrandir ni déformer l'image."""
    height, width = frame.shape[:2]
    crop_width = min(width, max(1, round(height * 16 / 9)))
    crop_height = min(height, max(1, round(width * 9 / 16)))
    left, top = (width - crop_width) // 2, (height - crop_height) // 2
    return np.ascontiguousarray(frame[top:top + crop_height, left:left + crop_width])


def blend(frame: np.ndarray, mask: np.ndarray, background: np.ndarray) -> np.ndarray:
    """frame * mask + background * (1 - mask). Les trois ont la même taille."""
    if frame.shape != background.shape or mask.shape != frame.shape[:2]:
        raise ValueError(f"Tailles incompatibles : image {frame.shape}, masque {mask.shape}, décor {background.shape}")
    # Une photo du téléphone peut dépasser 12 MP : calculer en bandes évite de
    # garder simultanément plusieurs tableaux float32 de la taille de l'image.
    result = np.empty(frame.shape, dtype=np.uint8)
    for top in range(0, frame.shape[0], 128):
        bottom = min(top + 128, frame.shape[0])
        fg = frame[top:bottom].astype(np.float32)
        bg = background[top:bottom].astype(np.float32)
        out = bg + (fg - bg) * mask[top:bottom, :, None]
        result[top:bottom] = np.clip(out, 0, 255).astype(np.uint8)
    return result


class SceneRenderer:
    """Détoure puis incruste dans le décor. Une instance par décor choisi."""

    def __init__(self, segmenter: Segmenter, background_bgr: np.ndarray,
                 mask_modifier: MaskModifier | None = None,
                 preview_mask_modifier: MaskModifier | None = None,
                 orientation: str = "landscape",
                 subject_offset_x: float = 0.0) -> None:
        self._segmenter = segmenter
        self._background = background_bgr
        self._mask_modifier = mask_modifier
        self._preview_mask_modifier = preview_mask_modifier or mask_modifier
        self._orientation = orientation
        self._subject_offset_x = subject_offset_x
        self._cache: dict[tuple[int, int], np.ndarray] = {}
        self._cache_lock = threading.Lock()
        self._inference_lock = threading.Lock()
        self._frames = 0
        self._total_s = 0.0

    def _background_for(self, width: int, height: int) -> np.ndarray:
        with self._cache_lock:
            cached = self._cache.get((width, height))
            if cached is None:
                cached = cover_resize(self._background, width, height)
                self._cache[(width, height)] = cached
            return cached

    def _render(
        self,
        frame: np.ndarray,
        mask: np.ndarray,
        mask_modifier: MaskModifier | None,
    ) -> np.ndarray:
        if mask.shape != frame.shape[:2]:
            mask = cv2.resize(mask, (frame.shape[1], frame.shape[0]), interpolation=cv2.INTER_LINEAR)
        if self._orientation == "portrait":
            height, width = frame.shape[:2]
            crop_width = max(1, min(width, round(height * 9 / 16)))
            left = (width - crop_width) // 2
            frame = frame[:, left:left + crop_width]
            mask = mask[:, left:left + crop_width]
        if mask_modifier is not None:
            mask = mask_modifier(frame, mask)
        if self._subject_offset_x:
            dx = frame.shape[1] * self._subject_offset_x
            matrix = np.float32([
                [1, 0, dx],
                [0, 1, 0],
            ])
            size = (frame.shape[1], frame.shape[0])
            # Transformer directement l'image RGB crée un halo aux bords semi-transparents :
            # l'interpolation mélange les pixels du sujet avec ceux du fond d'origine avant
            # le mélange avec le nouveau décor. Transformer les couleurs prémultipliées par
            # l'alpha conserve un contour propre, y compris quand la transformation découvre
            # des pixels hors de l'image.
            frame = self._segmenter.clean_frame(frame, mask)
            alpha = np.clip(mask.astype(np.float32), 0.0, 1.0)
            foreground = frame.astype(np.float32) * alpha[:, :, None]
            foreground = cv2.warpAffine(foreground, matrix, size, flags=cv2.INTER_LINEAR,
                                        borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
            mask = cv2.warpAffine(alpha, matrix, size, flags=cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_CONSTANT, borderValue=0)
            background = self._background_for(frame.shape[1], frame.shape[0]).astype(np.float32)
            out = foreground + background * (1.0 - mask[:, :, None])
            return np.clip(out, 0, 255).astype(np.uint8)
        frame = self._segmenter.clean_frame(frame, mask)
        return blend(frame, mask, self._background_for(frame.shape[1], frame.shape[0]))

    def render_preview(self, frame: np.ndarray) -> np.ndarray:
        """Aperçu en direct. Le masque n'est volontairement PAS lissé d'une image à l'autre : un lissage
        dans le temps laisse une image fantôme derrière une personne qui bouge."""
        started = time.perf_counter()
        with self._inference_lock:
            out = self._render(frame, self._segmenter.segment(frame), self._preview_mask_modifier)
        self._record(time.perf_counter() - started, frame.shape)
        return out

    def segment_photo(self, frame: np.ndarray) -> np.ndarray:
        """Calcule le masque IA sans composer le décor (pour le post-traitement fixe)."""
        with self._inference_lock:
            return self._segmenter.segment(frame)

    def render_photo(self, frame: np.ndarray, mask: np.ndarray | None = None) -> np.ndarray:
        """Photo finale en pleine résolution."""
        with self._inference_lock:
            person_mask = mask if mask is not None else self._segmenter.segment(frame)
            return self._render(frame, person_mask, self._mask_modifier)

    def render_mask_debug_preview(self, frame: np.ndarray) -> np.ndarray:
        """Montre sur l’image caméra les pixels conservés en vert et ceux retirés en rouge."""
        mask = self._segmenter.segment(frame)
        if mask.shape != frame.shape[:2]:
            mask = cv2.resize(mask, (frame.shape[1], frame.shape[0]), interpolation=cv2.INTER_LINEAR)
        if self._preview_mask_modifier is None:
            return self._crop_portrait(frame)

        modified_mask = self._preview_mask_modifier(frame, mask)
        kept = np.clip(modified_mask, 0.0, 1.0) * 0.3
        removed = np.clip(mask - modified_mask, 0.0, 1.0) * 0.75
        overlay = frame.astype(np.float32)
        overlay = overlay * (1.0 - kept[:, :, None])
        overlay[:, :, 1] += 255.0 * kept
        overlay = overlay * (1.0 - removed[:, :, None])
        overlay[:, :, 2] += 255.0 * removed
        return self._crop_portrait(np.clip(overlay, 0, 255).astype(np.uint8))

    def _crop_portrait(self, frame: np.ndarray) -> np.ndarray:
        return crop_to_portrait(frame) if self._orientation == "portrait" else frame

    def _record(self, seconds: float, shape: tuple) -> None:
        self._frames += 1
        self._total_s += seconds
        if self._frames % STATS_EVERY == 0:
            average_ms = 1000 * self._total_s / STATS_EVERY
            log.info("Aperçu avec décor : %.0f ms par image (%.0f images/s max) en %dx%d",
                     average_ms, 1000 / max(average_ms, 0.001), shape[1], shape[0])
            self._total_s = 0.0
