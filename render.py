# -*- coding: utf-8 -*-
"""Вся отрисовка: гексы, бойцы, панель, журнал, оверлеи.

Никаких внешних ассетов — всё рисуется примитивами pygame,
поэтому прототип запускается сразу после `pip install pygame`.
"""
from __future__ import annotations

import math

import pygame

import combat
import config as C
from hexmap import TERRAINS, center, corners, distance, neighbors
import morale
from sprites import SpriteBank
from units import Unit


def lerp(a, b, t):
    return a + (b - a) * t


def shade(color, k):
    return tuple(max(0, min(255, int(c * k))) for c in color)


def hp_color(frac):
    if frac > 0.6:
        return C.C_HP_GOOD
    if frac > 0.3:
        return C.C_HP_MID
    return C.C_HP_BAD


def morale_color(level: int):
    if level >= 1:
        return C.C_GOLD
    if level == 0:
        return C.C_MUTED
    if level == -1:
        return C.C_HP_MID
    if level == -2:
        return (230, 125, 65)
    return (238, 238, 238)


class Renderer:
    def __init__(self, screen: pygame.Surface):
        self.screen = screen
        self.canvas = pygame.Surface((C.WINDOW_W, C.WINDOW_H))
        self.fx = pygame.Surface((C.WINDOW_W, C.WINDOW_H), pygame.SRCALPHA)
        self._fonts: dict = {}
        self.sprites = SpriteBank()
        self._log_cache_key = None
        self._log_lines: list = []

    # --- текст --------------------------------------------------------------
    def font(self, size: int, bold: bool = False):
        key = (size, bold)
        if key not in self._fonts:
            f = pygame.font.Font(None, size)
            f.set_bold(bold)
            self._fonts[key] = f
        return self._fonts[key]

    def text(self, s, x, y, size=20, color=C.C_TEXT, bold=False, anchor="topleft", surf=None):
        surf = surf if surf is not None else self.canvas
        img = self.font(size, bold).render(s, True, color)
        rect = img.get_rect(**{anchor: (int(x), int(y))})
        surf.blit(img, rect)
        return rect

    def wrap(self, s, size, width):
        f = self.font(size)
        words, lines, cur = s.split(), [], ""
        for w in words:
            trial = (cur + " " + w).strip()
            if f.size(trial)[0] <= width:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines

    # --- главный кадр -------------------------------------------------------
    def draw(self, battle, hover_hex, show_help=False):
        self.canvas.fill(C.C_BG)
        self.fx.fill((0, 0, 0, 0))
        self.draw_field(battle, hover_hex)
        self.canvas.blit(self.fx, (0, 0))
        self.draw_units(battle, hover_hex)
        self.draw_effects(battle)
        self.draw_header(battle)
        self.draw_panel(battle, hover_hex)
        self.draw_bottom_bar(battle)
        if battle.result:
            self.draw_result(battle)
        if show_help:
            self.draw_help()
        dx = dy = 0
        if battle.shake > 0:
            k = battle.shake * 22
            dx = int(math.sin(pygame.time.get_ticks() * 0.09) * k)
            dy = int(math.cos(pygame.time.get_ticks() * 0.13) * k)
        self.screen.fill(C.C_BG)
        self.screen.blit(self.canvas, (dx, dy))

    # --- поле ---------------------------------------------------------------
    def draw_field(self, battle, hover_hex):
        pygame.draw.rect(self.canvas, C.C_FIELD_BG, (0, C.HEADER_H, C.FIELD_W, C.WINDOW_H - C.HEADER_H))
        sel = battle.selected
        reach = {}
        targets = set()
        if battle.player_turn and sel and sel.alive and not sel.fleeing and not battle.busy:
            reach = battle.reachable_for(sel)
            targets = {u.uid for u in battle.targets_for(sel)}

        for h in battle.map.all_hexes():
            t = battle.map.at(h)
            tint = battle.map.tint[h]
            base = tuple(max(0, min(255, c + tint)) for c in t.color)
            pts = corners(h, 0.985)
            pygame.draw.polygon(self.canvas, base, pts)
            pygame.draw.polygon(self.canvas, shade(base, 0.72), pts, 1)
            self.draw_terrain_deco(h, t.key, base)

            if h in reach and h != (sel.pos if sel else None):
                pygame.draw.polygon(self.fx, (*C.C_MOVE, 46), pts)
                pygame.draw.polygon(self.fx, (*C.C_MOVE, 110), pts, 2)
            u = battle.unit_at(h)
            if u and u.uid in targets:
                pygame.draw.polygon(self.fx, (*C.C_ATTACK, 52), pts)
                pygame.draw.polygon(self.fx, (*C.C_ATTACK, 150), pts, 2)

        # превью пути с индикатором перехвата (ZoC)
        if battle.player_turn and sel and sel.can_move and not sel.fleeing and hover_hex in reach and not battle.busy:
            path = battle.map.path(
                sel.pos, hover_hex, sel.type.move,
                battle.pass_blocked(sel), battle.enemy_zoc_hexes(sel.side)
            )
            if len(path) > 1:
                for i, h in enumerate(path[1:], start=1):
                    cx, cy = center(h)
                    risky = bool(battle.zoc_holders_at(path[i - 1], sel.side))
                    dot_col = (*C.C_ATTACK, 230) if risky else (*C.C_PATH, 190)
                    pygame.draw.circle(self.fx, dot_col, (int(cx), int(cy)), 6 if risky else 4)
                cx, cy = center(hover_hex)
                cost = reach[hover_hex]
                self.text(f"{cost}/{sel.type.move}", cx, cy + 18, 16, C.C_PATH, True, "center", self.fx)

        if hover_hex is not None:
            hovered_u = battle.unit_at(hover_hex)
            if hovered_u and hovered_u.side == "enemy":
                if not hovered_u.ranged and not hovered_u.fleeing:
                    for nh in neighbors(hovered_u.pos):
                        if battle.map.passable(nh):
                            pygame.draw.polygon(self.fx, (*C.C_ATTACK, 40), corners(nh, 0.92))
                if (battle.player_turn and sel and sel.alive and sel.ranged
                        and distance(sel.pos, hovered_u.pos) <= combat.attack_range(sel, battle)
                        and not battle.map.has_line_of_sight(sel.pos, hovered_u.pos)):
                    ax, ay = center(sel.pos)
                    bx, by = center(hovered_u.pos)
                    pygame.draw.line(self.fx, (*C.C_ATTACK, 140), (ax, ay), (bx, by), 2)
            pygame.draw.polygon(self.fx, (255, 255, 255, 120), corners(hover_hex, 0.985), 2)

        # трупы
        for h, side, name in battle.corpses:
            cx, cy = center(h)
            col = (*shade(C.C_PLAYER_DARK if side == "player" else C.C_ENEMY_DARK, 1.1), 190)
            pygame.draw.line(self.fx, col, (cx - 11, cy - 9), (cx + 11, cy + 9), 4)
            pygame.draw.line(self.fx, col, (cx + 11, cy - 9), (cx - 11, cy + 9), 4)

    def draw_terrain_deco(self, h, kind, base):
        cx, cy = center(h)
        dark = shade(base, 0.66)
        light = shade(base, 1.25)
        if kind == "forest":
            for dx, dy, s in ((-11, 4, 8), (7, 8, 7), (0, -8, 9)):
                pygame.draw.polygon(self.canvas, dark,
                                    [(cx + dx, cy + dy - s), (cx + dx - s * 0.7, cy + dy + s * 0.6),
                                     (cx + dx + s * 0.7, cy + dy + s * 0.6)])
        elif kind == "hill":
            pygame.draw.arc(self.canvas, dark, (cx - 16, cy - 6, 32, 20), 0.2, math.pi - 0.2, 2)
            pygame.draw.arc(self.canvas, light, (cx - 9, cy - 1, 18, 12), 0.3, math.pi - 0.3, 2)
        elif kind == "swamp":
            for i, dy in enumerate((-6, 2, 10)):
                w = 14 - i * 3
                pygame.draw.line(self.canvas, dark, (cx - w, cy + dy), (cx + w, cy + dy), 2)
        elif kind == "rock":
            pygame.draw.polygon(self.canvas, dark,
                                [(cx - 14, cy + 8), (cx - 6, cy - 10), (cx + 4, cy - 4), (cx + 13, cy + 9)])
            pygame.draw.polygon(self.canvas, light,
                                [(cx - 6, cy - 10), (cx + 4, cy - 4), (cx - 2, cy + 2)])

    # --- бойцы --------------------------------------------------------------
    def draw_units(self, battle, hover_hex):
        sel = battle.selected
        targets = {u.uid for u in battle.targets_for(sel)} if (sel and battle.player_turn) else set()
        pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() * 0.006)
        now_sec = pygame.time.get_ticks() / 1000.0

        # Сначала павшие спрайтовые бойцы (как тела на земле), затем живые по Y
        ordered = sorted(battle.units, key=lambda x: (x.alive, x.pos[1], x.pos[0]))

        # Слой теней и колец выделения под ногами бойцов
        self.fx.fill((0, 0, 0, 0))
        for u in ordered:
            sp_set = self.sprites.get(u.type.sprite)
            if not u.alive and sp_set is None:
                continue
            cx, cy = center(u.pos)
            cx += u.offset[0]
            cy += u.offset[1]
            if sp_set is not None:
                if u.alive:
                    pygame.draw.ellipse(self.fx, (0, 0, 0, 90), (cx - 19, cy + 10, 38, 12))
                    ring_col = (*C.C_PLAYER, 150) if u.side == "player" else (*C.C_ENEMY, 150)
                    pygame.draw.ellipse(self.fx, ring_col, (int(cx - 20), int(cy + 8), 40, 15), 2)
                    if sel is u:
                        pygame.draw.ellipse(self.fx, (*C.C_GOLD, int(170 + 75 * pulse)),
                                            (int(cx - 25), int(cy + 5), 50, 20), 3)
                    if u.uid in targets:
                        pygame.draw.ellipse(self.fx, (*C.C_ATTACK, 225),
                                            (int(cx - 24), int(cy + 6), 48, 18), 2)
                else:
                    pygame.draw.ellipse(self.fx, (0, 0, 0, 55), (cx - 22, cy + 11, 44, 11))
            else:
                pygame.draw.ellipse(self.fx, (0, 0, 0, 80), (cx - 17, cy + 12, 34, 12))
                if sel is u:
                    pygame.draw.circle(self.fx, (*C.C_GOLD, int(150 + 80 * pulse)), (int(cx), int(cy)), 26, 3)
                if u.uid in targets:
                    pygame.draw.circle(self.fx, (*C.C_ATTACK, 220), (int(cx), int(cy)), 24, 2)
        self.canvas.blit(self.fx, (0, 0))

        # Сами бойцы и их индикаторы
        for u in ordered:
            sp_set = self.sprites.get(u.type.sprite)
            if not u.alive and sp_set is None:
                continue
            cx, cy = center(u.pos)
            cx += u.offset[0]
            cy += u.offset[1]

            if sp_set is not None:
                _, _, frame = sp_set.select_frame(u, battle, now_sec)
                surf, ax, ay = frame.surface(
                    u.facing,
                    acted=(u.alive and u.acted),
                    flashing=(u.alive and u.flash > 0),
                )
                bx_spr = int(round(cx - ax))
                by_spr = int(round(cy + sp_set.foot_offset_y - ay))
                self.canvas.blit(surf, (bx_spr, by_spr))
                if not u.alive:
                    continue
                top_y = min(by_spr - 8, cy - 38)
            else:
                r = 20
                body = u.color if not u.acted else shade(u.color, 0.62)
                if u.flash > 0:
                    k = u.flash / 0.35
                    body = tuple(int(lerp(body[i], 255, k * 0.8)) for i in range(3))
                pygame.draw.circle(self.canvas, body, (int(cx), int(cy)), r)
                pygame.draw.circle(self.canvas, shade(u.dark, 0.9), (int(cx), int(cy)), r, 3)
                self.draw_icon(u.type.icon, cx, cy, (238, 233, 218) if not u.acted else (170, 166, 155))
                top_y = cy - r - 12

            # здоровье
            bw, bh = 44, 6
            bx, by = cx - bw / 2, top_y
            pygame.draw.rect(self.canvas, (20, 19, 17), (bx - 1, by - 1, bw + 2, bh + 2), border_radius=3)
            pygame.draw.rect(self.canvas, (58, 55, 50), (bx, by, bw, bh), border_radius=2)
            pygame.draw.rect(self.canvas, hp_color(u.hp_frac), (bx, by, bw * u.hp_frac, bh), border_radius=2)

            # значок боевого духа
            if u.morale != 0:
                mc = morale_color(u.morale)
                mx, my = int(cx + 24), int(top_y + 3)
                pygame.draw.circle(self.canvas, (22, 20, 18), (mx, my), 7)
                pygame.draw.circle(self.canvas, mc, (mx, my), 6)
                if u.morale == -3:
                    pygame.draw.line(self.canvas, (25, 25, 25), (mx - 2, my - 4), (mx - 2, my + 4), 2)
                    pygame.draw.polygon(self.canvas, (25, 25, 25), [(mx - 1, my - 4), (mx + 4, my - 2), (mx - 1, my)])
                elif u.morale >= 1:
                    pygame.draw.lines(self.canvas, (25, 25, 25), False,
                                      [(mx - 3, my + 2), (mx, my - 2), (mx + 3, my + 2)], 2)
                else:
                    pygame.draw.line(self.canvas, (25, 25, 25), (mx, my - 3), (mx, my + 1), 2)
                    pygame.draw.circle(self.canvas, (25, 25, 25), (mx, my + 3), 1)

            if u.defending:
                pygame.draw.circle(self.canvas, C.C_MOVE, (int(cx + 17), int(cy + 14)), 7)
                pygame.draw.circle(self.canvas, (20, 30, 45), (int(cx + 17), int(cy + 14)), 7, 2)
            if u.acted:
                pygame.draw.circle(self.canvas, (60, 58, 54), (int(cx - 17), int(cy + 14)), 6)
                pygame.draw.line(self.canvas, (150, 148, 140), (cx - 20, cy + 14), (cx - 14, cy + 14), 2)

            if hover_hex == u.pos:
                tag = f"{u.name} · {morale.label(u.morale)}" if u.morale != 0 else u.name
                img = self.font(18, True).render(tag, True, C.C_TEXT)
                box = img.get_rect(center=(int(cx), int(top_y - 14)))
                pygame.draw.rect(self.canvas, (18, 17, 15), box.inflate(10, 4), border_radius=4)
                pygame.draw.rect(self.canvas, shade(u.color, 1.2), box.inflate(10, 4), 1, border_radius=4)
                self.canvas.blit(img, box)

        # стрела в полёте
        a = battle.anim
        if a is not None and getattr(a, "projectile", False) and 0.12 <= a.t <= a.impact_t:
            ax, ay = center(a.att.pos)
            bx, by = center(a.dfn.pos)
            t = (a.t - 0.12) / max(0.01, a.impact_t - 0.12)
            x, y = lerp(ax, bx, t), lerp(ay, by, t) - 18 * math.sin(math.pi * t)
            ang = math.atan2(by - ay, bx - ax)
            pygame.draw.line(self.canvas, (235, 225, 200),
                             (x - 9 * math.cos(ang), y - 9 * math.sin(ang)),
                             (x + 9 * math.cos(ang), y + 9 * math.sin(ang)), 3)


    def draw_icon(self, kind, cx, cy, col):
        c = self.canvas
        if kind == "sword":
            pygame.draw.line(c, col, (cx, cy - 11), (cx, cy + 9), 3)
            pygame.draw.line(c, col, (cx - 7, cy - 3), (cx + 7, cy - 3), 3)
            pygame.draw.circle(c, col, (int(cx), int(cy + 11)), 2)
        elif kind == "hammer":
            pygame.draw.line(c, col, (cx, cy - 4), (cx, cy + 11), 3)
            pygame.draw.rect(c, col, (cx - 10, cy - 11, 20, 9), border_radius=2)
            pygame.draw.line(c, shade(col, 0.55), (cx, cy - 11), (cx, cy - 2), 2)
        elif kind == "cleaver":
            pygame.draw.line(c, col, (cx - 6, cy + 11), (cx - 2, cy + 3), 3)
            pygame.draw.polygon(c, col, [(cx - 4, cy + 3), (cx + 8, cy - 10),
                                         (cx + 10, cy - 3), (cx + 1, cy + 6)])
        elif kind == "shield":
            pygame.draw.polygon(c, col, [(cx - 9, cy - 10), (cx + 9, cy - 10), (cx + 9, cy + 2),
                                         (cx, cy + 11), (cx - 9, cy + 2)], 2)
            pygame.draw.line(c, col, (cx, cy - 8), (cx, cy + 7), 2)
        elif kind == "bow":
            pygame.draw.arc(c, col, (cx - 10, cy - 11, 18, 22), -1.2, 1.2, 3)
            pygame.draw.line(c, col, (cx - 4, cy - 10), (cx - 4, cy + 10), 2)
            pygame.draw.line(c, col, (cx - 4, cy), (cx + 9, cy), 2)
        elif kind == "crown":
            pygame.draw.polygon(c, col, [(cx - 10, cy + 7), (cx - 10, cy - 7), (cx - 5, cy - 1),
                                         (cx, cy - 9), (cx + 5, cy - 1), (cx + 10, cy - 7),
                                         (cx + 10, cy + 7)], 2)

    def draw_effects(self, battle):
        for e in battle.effects:
            alpha = max(0, min(255, int(255 * (e.ttl / e.life) ** 0.6)))
            img = self.font(e.size, True).render(e.text, True, e.color)
            img.set_alpha(alpha)
            self.canvas.blit(img, img.get_rect(center=(int(e.x), int(e.y))))

    # --- шапка и низ --------------------------------------------------------
    def draw_header(self, battle):
        pygame.draw.rect(self.canvas, C.C_HEADER, (0, 0, C.WINDOW_W, C.HEADER_H))
        pygame.draw.line(self.canvas, C.C_PANEL_EDGE, (0, C.HEADER_H), (C.WINDOW_W, C.HEADER_H), 2)
        self.text("НАЁМНИКИ", 16, 14, 30, C.C_GOLD, True)
        self.text(f"v{C.VERSION} · тактический прототип", 168, 24, 18, C.C_MUTED)

        phase_txt = {"player": "ход братьев", "enemy": "ход бандитов", "over": "бой окончен"}[battle.phase]
        phase_col = {"player": C.C_PLAYER, "enemy": C.C_ENEMY, "over": C.C_MUTED}[battle.phase]
        self.text(f"РАУНД {battle.round}", 430, 12, 24, C.C_TEXT, True)
        pygame.draw.rect(self.canvas, shade(phase_col, 0.45), (430, 34, 172, 18), border_radius=9)
        self.text(phase_txt, 516, 43, 16, shade(phase_col, 1.6), True, "center")

        p, e = len(battle.alive("player")), len(battle.alive("enemy"))
        self.text(f"Братья {p}", C.WINDOW_W - 150, 12, 22, C.C_PLAYER, True)
        self.text(f"Бандиты {e}", C.WINDOW_W - 150, 34, 22, C.C_ENEMY, True)
        if battle.auto_player:
            self.text("ДЕМО: ИИ ведёт обе стороны", 640, 22, 18, C.C_GOLD, True)

    def draw_bottom_bar(self, battle):
        self.text("ЛКМ — выбрать / идти / атаковать     ПКМ или D — стойка     Tab — следующий боец",
                  16, C.WINDOW_H - 48, 18, C.C_MUTED)
        self.text("Пробел — конец хода     R — новый бой     H — правила     A — демо     Esc — выход",
                  16, C.WINDOW_H - 26, 18, shade(C.C_MUTED, 0.85))
        self.text(f"сид {battle.seed}", C.FIELD_W - 16, C.WINDOW_H - 26, 18,
                  shade(C.C_MUTED, 0.7), anchor="topright")

    # --- боковая панель -----------------------------------------------------
    def draw_panel(self, battle, hover_hex):
        x0 = C.FIELD_W
        pygame.draw.rect(self.canvas, C.C_PANEL, (x0, C.HEADER_H, C.PANEL_W, C.WINDOW_H - C.HEADER_H))
        pygame.draw.line(self.canvas, C.C_PANEL_EDGE, (x0, C.HEADER_H), (x0, C.WINDOW_H), 2)
        px = x0 + 16
        w = C.PANEL_W - 32
        y = C.HEADER_H + 12
        y = self.draw_unit_card(battle, px, y, w)
        y = self.draw_target_block(battle, hover_hex, px, y + 10, w)
        y = self.draw_roster(battle, px, y + 10, w)
        self.draw_log(battle, px, y + 10, w)

    def _divider(self, x, y, w):
        pygame.draw.line(self.canvas, C.C_PANEL_EDGE, (x, y), (x + w, y), 1)

    def draw_unit_card(self, battle, x, y, w):
        u = battle.selected
        self.text("БОЕЦ", x, y, 16, C.C_MUTED, True)
        y += 20
        if u is None:
            self.text("никто не выбран", x, y + 6, 20, C.C_MUTED)
            return y + 44
        self.text(u.name, x, y, 28, C.C_TEXT, True)
        self.text(u.type.name, x + w, y + 8, 18, u.color, True, "topright")
        y += 30
        # HP
        pygame.draw.rect(self.canvas, (52, 49, 44), (x, y, w, 14), border_radius=4)
        pygame.draw.rect(self.canvas, hp_color(u.hp_frac), (x, y, w * u.hp_frac, 14), border_radius=4)
        self.text(f"{u.hp} / {u.max_hp}", x + w / 2, y + 7, 16, (18, 18, 16), True, "center")
        y += 22
        st = u.status_text()
        st_col = C.C_HP_GOOD if st == "готов" else (C.C_GOLD if st == "переместился" else C.C_MUTED)
        pygame.draw.rect(self.canvas, shade(st_col, 0.35), (x, y, 106, 20), border_radius=10)
        self.text(st, x + 53, y + 10, 15, shade(st_col, 1.5), True, "center")

        m_col = morale_color(u.morale)
        pygame.draw.rect(self.canvas, shade(m_col, 0.32), (x + 112, y, 114, 20), border_radius=10)
        self.text(morale.label(u.morale), x + 169, y + 10, 15, shade(m_col, 1.45), True, "center")

        if u.defending:
            pygame.draw.rect(self.canvas, shade(C.C_MOVE, 0.35), (x + 232, y, 66, 20), border_radius=10)
            self.text("стойка", x + 265, y + 10, 15, shade(C.C_MOVE, 1.6), True, "center")
        y += 28
        t = u.type
        eff_rng = combat.attack_range(u, battle)
        rng_str = f"{eff_rng} (+{eff_rng - t.rng})" if eff_rng > t.rng else f"{eff_rng}"
        rows = [("Атака", f"{t.hit}%"), ("Защита", f"{t.defense}"),
                ("Урон", f"{t.dmg[0]}–{t.dmg[1]}"), ("Движение", f"{t.move}"),
                ("Дальность", rng_str), ("Стойкость", f"{t.resolve}%")]
        for i, (k, v) in enumerate(rows):
            col = i % 2
            row = i // 2
            cx = x + col * (w // 2)
            cy = y + row * 20
            self.text(k, cx, cy, 17, C.C_MUTED)
            self.text(v, cx + w // 2 - 12, cy, 17, C.C_TEXT, True, "topright")
        y += 3 * 20 + 4
        for line in self.wrap(t.desc, 16, w)[:2]:
            self.text(line, x, y, 16, shade(C.C_MUTED, 1.05))
            y += 17
        return y

    def draw_target_block(self, battle, hover_hex, x, y, w):
        self._divider(x, y, w)
        y += 8
        sel = battle.selected
        target = battle.unit_at(hover_hex) if hover_hex else None
        if sel and target and target.side != sel.side:
            chance = combat.hit_chance(sel, target, battle)
            can = combat.in_range(sel, target, battle) and sel.can_act
            los_blocked = (sel.ranged
                           and distance(sel.pos, target.pos) <= combat.attack_range(sel, battle)
                           and not battle.map.has_line_of_sight(sel.pos, target.pos))
            reason = "" if can else ("  (скала мешает)" if los_blocked else "  (не достать)")
            self.text("ЦЕЛЬ: " + target.name, x, y, 18, C.C_ENEMY, True)
            self.text(f"{target.hp}/{target.max_hp} HP", x + w, y, 17, C.C_MUTED, anchor="topright")
            y += 24
            col = C.C_HP_GOOD if chance >= 65 else (C.C_HP_MID if chance >= 40 else C.C_HP_BAD)
            self.text(f"{chance}%", x, y, 40, col, True)
            self.text("шанс попадания", x + 92, y + 6, 16, C.C_MUTED)
            lo, hi = sel.type.dmg
            self.text(f"урон {lo}–{hi}" + reason, x + 92, y + 24, 17,
                      C.C_TEXT if can else C.C_MUTED)
            y += 48
            for name, val in combat.modifiers(sel, target, battle)[:5]:
                self.text(name, x, y, 16, C.C_MUTED)
                self.text(f"{val:+d}", x + w, y, 16,
                          C.C_HP_GOOD if val > 0 else C.C_HP_BAD, True, "topright")
                y += 17
            y += 3
            if combat.in_range(target, sel, battle) and not target.fleeing:
                lo2, hi2 = target.type.dmg
                back = combat.hit_chance(target, sel, battle)
                self.text(f"Ответный удар: {lo2}–{hi2} при {back}%", x, y, 16, shade(C.C_ENEMY, 1.25))
            else:
                self.text("В панике / не достаёт", x, y, 16, C.C_MUTED)
            y += 17
            return y
        # иначе — подсказка по местности / общий хинт
        self.text("ПОДСКАЗКА", x, y, 16, C.C_MUTED, True)
        y += 20
        if hover_hex:
            t = battle.map.at(hover_hex)
            self.text(t.name, x, y, 22, C.C_TEXT, True)
            y += 26
            info = [("Стоимость входа", str(t.move_cost) if t.passable else "непроходимо"),
                    ("Защита стоящего", f"{t.def_bonus:+d}"),
                    ("Атака отсюда", f"{t.atk_bonus:+d}")]
            if t.key == "hill":
                info.append(("Дальность лука", f"+{C.HILL_RANGE_BONUS} (до 4)"))
            elif t.blocks_sight:
                info.append(("Прострел", "перекрывает"))
            for k, v in info:
                self.text(k, x, y, 17, C.C_MUTED)
                self.text(v, x + w, y, 17, C.C_TEXT, True, "topright")
                y += 19
            y += 4
        hints = ["Гибель и раны союзников рядом бьют по боевому духу.",
                 "Выход из зоны контроля (ZoC) врага провоцирует перехват.",
                 "Лес и холм укрывают, топь подставляет."]
        for hnt in hints:
            for line in self.wrap(hnt, 16, w):
                self.text(line, x, y, 16, shade(C.C_MUTED, 0.95))
                y += 17
        return y

    def draw_roster(self, battle, x, y, w):
        self._divider(x, y, w)
        y += 8
        self.text("ОТРЯД", x, y, 16, C.C_MUTED, True)
        y += 20
        for u in [u for u in battle.units if u.side == "player"]:
            col = u.color if u.alive else (70, 68, 64)
            pygame.draw.circle(self.canvas, col, (x + 6, y + 8), 6)
            name_col = C.C_TEXT if u.alive else (100, 97, 92)
            self.text(u.name, x + 18, y, 18, name_col, battle.selected is u)
            bw = 74
            bx = x + w - bw - 48
            pygame.draw.rect(self.canvas, (52, 49, 44), (bx, y + 5, bw, 7), border_radius=3)
            if u.alive:
                pygame.draw.rect(self.canvas, hp_color(u.hp_frac), (bx, y + 5, bw * u.hp_frac, 7), border_radius=3)
            st = u.status_text()
            if u.fleeing:
                st_col = C.C_HP_BAD
            elif st == "готов":
                st_col = C.C_HP_GOOD
            elif st == "переместился":
                st_col = C.C_GOLD
            else:
                st_col = C.C_MUTED
            self.text(st, x + w, y, 15, st_col, anchor="topright")
            y += 22
        return y

    def draw_log(self, battle, x, y, w):
        self._divider(x, y, w)
        y += 8
        self.text("ЖУРНАЛ БОЯ", x, y, 16, C.C_MUTED, True)
        y += 20
        bottom = C.WINDOW_H - 12
        key = (battle.log_seq, w, y)
        if key != self._log_cache_key:
            lines = []
            for txt, col in battle.log[-14:]:
                for ln in self.wrap(txt, 16, w):
                    lines.append((ln, col))
            self._log_lines = lines
            self._log_cache_key = key
        max_lines = max(1, (bottom - y) // 17)
        for txt, col in self._log_lines[-max_lines:]:
            self.text(txt, x, y, 16, col)
            y += 17

    # --- оверлеи ------------------------------------------------------------
    def draw_result(self, battle):
        veil = pygame.Surface((C.WINDOW_W, C.WINDOW_H), pygame.SRCALPHA)
        veil.fill((10, 9, 8, 190))
        self.canvas.blit(veil, (0, 0))
        win = battle.result == "win"
        title = "ПОБЕДА" if win else "ПОРАЖЕНИЕ"
        col = C.C_GOLD if win else C.C_HP_BAD
        cx = C.WINDOW_W // 2
        box = pygame.Rect(0, 0, 560, 320)
        box.center = (cx, C.WINDOW_H // 2)
        pygame.draw.rect(self.canvas, C.C_PANEL, box, border_radius=10)
        pygame.draw.rect(self.canvas, shade(col, 0.7), box, 2, border_radius=10)
        self.text(title, cx, box.y + 46, 56, col, True, "center")
        sub = "Банда разбита. Тракт свободен." if win else "Отряд разгромлен или бежал с поля боя."
        self.text(sub, cx, box.y + 92, 20, C.C_MUTED, anchor="center")
        s = battle.stats
        rows = [("Раундов", s["rounds"]), ("Убито бандитов", s["kills"]),
                ("Потеряно братьев", s["losses"]), ("Нанесено урона", s["dealt"]),
                ("Получено урона", s["taken"])]
        y = box.y + 130
        for k, v in rows:
            self.text(k, box.x + 60, y, 20, C.C_MUTED)
            self.text(str(v), box.right - 60, y, 20, C.C_TEXT, True, "topright")
            y += 26
        self.text("R — новый бой    Esc — выход", cx, box.bottom - 28, 20, C.C_GOLD, True, "center")

    def draw_help(self):
        veil = pygame.Surface((C.WINDOW_W, C.WINDOW_H), pygame.SRCALPHA)
        veil.fill((10, 9, 8, 210))
        self.canvas.blit(veil, (0, 0))
        box = pygame.Rect(0, 0, 740, 560)
        box.center = (C.WINDOW_W // 2, C.WINDOW_H // 2)
        pygame.draw.rect(self.canvas, C.C_PANEL, box, border_radius=10)
        pygame.draw.rect(self.canvas, C.C_PANEL_EDGE, box, 2, border_radius=10)
        self.text("ПРАВИЛА ЗА 30 СЕКУНД", box.centerx, box.y + 34, 34, C.C_GOLD, True, "center")
        lines = [
            "Ход стороны: сначала все братья, потом все бандиты.",
            "Каждый боец за ход: один раз переместиться и один раз действовать.",
            "Действие — атака или стойка. Атака/стойка завершает ход бойца.",
            "",
            "Атака: шанс = атака − защита цели − укрытие − стойка + окружение + дух.",
            "Боевой дух: гибель или тяжёлая рана союзника рядом снижают мораль (чем ближе, тем сильнее).",
            "Уровни духа: воодушевлён (+10% атк / +5 защ), спокоен, встревожен, сломлен, бежит.",
            "Паникующий боец (бежит) теряет контроль, не держит ZoC и бежит к краю карты.",
            "Зона контроля (ZoC): выход из соседнего с врагом гекса даёт ему свободный удар (+10%).",
            "Лучник бьёт на 3 гекса (с холма — на 4), не стреляет сквозь скалы; вплотную −25%.",
            "Бросок 1–5 — крит (урон ×1.5). Шанс всегда в пределах 10–95%.",
            "",
            "Местность: лес +15 защ., холм +10 защ. / +5 атк. / +1 дальн. лука, топь −10 защ.",
            "Победа — перебить банду или обратить остатки в бегство.",
        ]
        y = box.y + 72
        for ln in lines:
            if ln:
                self.text(ln, box.x + 36, y, 18, C.C_TEXT)
            y += 25
        self.text("H — закрыть", box.centerx, box.bottom - 28, 20, C.C_GOLD, True, "center")
