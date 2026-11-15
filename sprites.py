# -*- coding: utf-8 -*-
"""Загрузка и анимация спрайт-листов бойцов из папки assets/."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from typing import Optional

import pygame

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


@dataclass
class SpriteFrame:
    normal: pygame.Surface
    flipped: pygame.Surface
    dim: pygame.Surface
    dim_flipped: pygame.Surface
    flash: pygame.Surface
    flash_flipped: pygame.Surface
    ax: float
    ay: float

    def surface(self, facing: int, acted: bool = False, flashing: bool = False) -> tuple[pygame.Surface, float, float]:
        flip = facing < 0
        if flashing:
            surf = self.flash_flipped if flip else self.flash
        elif acted:
            surf = self.dim_flipped if flip else self.dim
        else:
            surf = self.flipped if flip else self.normal
        ax = (surf.get_width() - self.ax) if flip else self.ax
        return surf, ax, self.ay


def _tint_surface(surf: pygame.Surface, mult_rgb: tuple[int, int, int], add_rgb: tuple[int, int, int] = (0, 0, 0)) -> pygame.Surface:
    out = surf.copy()
    if mult_rgb != (255, 255, 255):
        m = pygame.Surface(out.get_size(), pygame.SRCALPHA)
        m.fill((*mult_rgb, 255))
        out.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    if add_rgb != (0, 0, 0):
        a = pygame.Surface(out.get_size(), pygame.SRCALPHA)
        a.fill((*add_rgb, 0))
        out.blit(a, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)
    return out


class SpriteSet:
    def __init__(self, name: str, animations: dict[str, list[SpriteFrame]], meta: dict):
        self.name = name
        self.animations = animations
        self.meta = meta
        self.foot_offset_y: float = float(meta.get("foot_offset_y", 16))

    @classmethod
    def load(cls, name: str, assets_dir: str = ASSETS_DIR) -> Optional["SpriteSet"]:
        meta_path = os.path.join(assets_dir, f"{name}.json")
        if not os.path.isfile(meta_path):
            return None
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        sheet_path = os.path.join(assets_dir, meta.get("sheet", f"{name}.png"))
        if not os.path.isfile(sheet_path):
            return None

        sheet = pygame.image.load(sheet_path)
        if pygame.display.get_surface() is not None:
            sheet = sheet.convert_alpha()

        animations: dict[str, list[SpriteFrame]] = {}
        for anim_name, anim_cfg in meta.get("animations", {}).items():
            scale = float(anim_cfg.get("scale", 1.0))
            frames_out: list[SpriteFrame] = []
            for fr in anim_cfg.get("frames", []):
                rect = pygame.Rect(int(fr["x"]), int(fr["y"]), int(fr["w"]), int(fr["h"]))
                sub = sheet.subsurface(rect).copy()
                sw = max(1, int(round(rect.width * scale)))
                sh = max(1, int(round(rect.height * scale)))
                if (sw, sh) != (rect.width, rect.height):
                    try:
                        scaled = pygame.transform.smoothscale(sub, (sw, sh))
                    except ValueError:
                        scaled = pygame.transform.scale(sub, (sw, sh))
                else:
                    scaled = sub
                flipped = pygame.transform.flip(scaled, True, False)
                dim = _tint_surface(scaled, (165, 165, 175))
                dim_flipped = _tint_surface(flipped, (165, 165, 175))
                flash = _tint_surface(scaled, (255, 255, 255), (155, 155, 155))
                flash_flipped = _tint_surface(flipped, (255, 255, 255), (155, 155, 155))
                frames_out.append(SpriteFrame(
                    normal=scaled,
                    flipped=flipped,
                    dim=dim,
                    dim_flipped=dim_flipped,
                    flash=flash,
                    flash_flipped=flash_flipped,
                    ax=float(fr["ax"]) * scale,
                    ay=float(fr["ay"]) * scale,
                ))
            if frames_out:
                animations[anim_name] = frames_out

        if "idle" not in animations:
            return None
        return cls(name, animations, meta)

    def select_frame(self, unit, battle, now_sec: float) -> tuple[str, int, SpriteFrame]:
        """Определить текущую анимацию и кадр для бойца."""
        anim_cfg = self.meta.get("animations", {})

        # 1. Гибель (death)
        if not unit.alive and "death" in self.animations:
            frames = self.animations["death"]
            t = max(0.0, min(1.0, getattr(unit, "death_t", 1.0)))
            idx = min(len(frames) - 1, int(t * len(frames)))
            return "death", idx, frames[idx]

        cur_anim = getattr(battle, "anim", None)

        # 2. Атака (attack)
        if cur_anim is not None and getattr(cur_anim, "att", None) is unit and "attack" in self.animations:
            frames = self.animations["attack"]
            t = max(0.0, min(0.999, float(getattr(cur_anim, "t", 0.0))))
            idx = min(len(frames) - 1, int(t * len(frames)))
            return "attack", idx, frames[idx]

        # 3. Перемещение (run)
        if cur_anim is not None and getattr(cur_anim, "unit", None) is unit and "run" in self.animations:
            frames = self.animations["run"]
            fps = float(anim_cfg.get("run", {}).get("fps", 12.0))
            idx = int(now_sec * fps) % len(frames)
            return "run", idx, frames[idx]

        # 4. Покой (idle)
        frames = self.animations["idle"]
        fps = float(anim_cfg.get("idle", {}).get("fps", 5.0))
        phase = getattr(unit, "uid", 0) * 0.65
        idx = int((now_sec + phase) * fps) % len(frames)
        return "idle", idx, frames[idx]


class SpriteBank:
    def __init__(self, assets_dir: str = ASSETS_DIR):
        self.assets_dir = assets_dir
        self._cache: dict[str, Optional[SpriteSet]] = {}

    def get(self, name: Optional[str]) -> Optional[SpriteSet]:
        if not name:
            return None
        if name not in self._cache:
            self._cache[name] = SpriteSet.load(name, self.assets_dir)
        return self._cache[name]
