# -*- coding: utf-8 -*-
"""Вся отрисовка: гексы, бойцы, панель, журнал, оверлеи.

Никаких внешних ассетов — всё рисуется примитивами pygame,
поэтому прототип запускается сразу после `pip install pygame`.
"""
from __future__ import annotations

import math

import pygame

import combat
import morale
from appearance import label
import config as C
from hexmap import TERRAINS, center, corners, distance, neighbors
from units import Unit
from model_render import sprite, animated_sprite, animation_rect
from fighter_anim import frame_for
from terrain_render import paint_map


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


class Renderer:
    def __init__(self, screen: pygame.Surface):
        self.screen = screen
        self.canvas = pygame.Surface((C.WINDOW_W, C.WINDOW_H))
        self.fx = pygame.Surface((C.WINDOW_W, C.WINDOW_H), pygame.SRCALPHA)
        self._fonts: dict = {}
        self._log_cache_key = None
        self._log_lines: list = []
        self._terrain_key = None
        self._terrain_surface = None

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
        # Статическая геометрия и декор пересобираются лишь при изменении карты.
        key = (battle.map, battle.map.seed, tuple(battle.map.terrain.items()))
        if key != self._terrain_key:
            self._terrain_surface = paint_map(battle.map)
            self._terrain_key = key
        self.canvas.blit(self._terrain_surface, (0, C.HEADER_H), (0, C.HEADER_H, C.FIELD_W, C.WINDOW_H-C.HEADER_H))
        sel = battle.selected
        reach = {}
        targets = set()
        if battle.player_turn and sel and sel.active and not battle.busy:
            reach = battle.reachable_for(sel)
            targets = {u.uid for u in battle.targets_for(sel)}
        for h in reach:
            if h != sel.pos:
                pts = corners(h,.96)
                pygame.draw.polygon(self.fx, (*C.C_MOVE, 42), pts)
                pygame.draw.polygon(self.fx, (*C.C_MOVE, 125), pts, 2)
        for u in battle.units:
            if u.uid in targets:
                pts = corners(u.pos,.96)
                pygame.draw.polygon(self.fx, (*C.C_ATTACK, 55), pts)
                pygame.draw.polygon(self.fx, (*C.C_ATTACK, 180), pts, 2)
        hover = battle.unit_at(hover_hex) if hover_hex is not None else None
        if hover is not None and hover.side == "enemy" and not hover.ranged and not hover.fleeing and battle.player_turn:
            for h in neighbors(hover.pos):
                pygame.draw.polygon(self.fx, (224,147,78,125), corners(h,.94), 2)
        if battle.player_turn and sel and sel.can_move and hover_hex in reach and not battle.busy:
            path = battle.find_path(sel, hover_hex)
            zoc = battle.enemy_zoc_hexes(sel.side)
            for old,h in zip(path,path[1:]):
                x,y=center(h)
                col=C.C_ATTACK if old in zoc else C.C_PATH
                pygame.draw.circle(self.fx,(*col,230),(round(x),round(y)),5 if old in zoc else 3)
            if len(path)>1:
                x,y=center(hover_hex)
                self.text(f"{reach[hover_hex]}/{sel.loadout.move}",x,y+20,16,C.C_PATH,True,"center",self.fx)
        if (hover is not None and sel and hover.side != sel.side
                and distance(sel.pos,hover.pos)<=combat.attack_range(sel,battle)
                and not battle.map.has_line_of_sight(sel.pos,hover.pos)):
            a,b=center(sel.pos),center(hover.pos)
            pygame.draw.line(self.fx, (231,111,74,210),a,b,2)
            for k in range(1,6):
                x=lerp(a[0],b[0],k/6); y=lerp(a[1],b[1],k/6)
                pygame.draw.circle(self.fx,(25,24,21,255),(x,y),4)
        if hover_hex is not None:
            pygame.draw.polygon(self.fx,(255,255,255,145),corners(hover_hex,.985),2)

    # --- бойцы --------------------------------------------------------------
    def draw_units(self, battle, hover_hex):
        sel = battle.selected
        targets = {u.uid for u in battle.targets_for(sel)} if (sel and battle.player_turn) else set()
        ordered = sorted(battle.units, key=lambda u: (u.alive, center(u.pos)[1]+u.offset[1], u.uid))
        for u in ordered:
            if u.escaped:
                continue
            state, frame = frame_for(u, battle)
            height = 73
            if not u.alive:
                cx,cy = center(u.pos)
                image = animated_sprite(u.look,u.color,height,u.facing<0,state,frame)
                image = image.copy()
                image.fill((150,145,137,255),special_flags=pygame.BLEND_RGBA_MULT)
                self.canvas.blit(image,animation_rect(image,height,cx,cy+17))
                continue
            cx, cy = center(u.pos)
            cx += u.offset[0]
            cy += u.offset[1]
            # Мягкая тень + обод фракции на гексе; опора неизменна при смене позы.
            pygame.draw.ellipse(self.canvas, (38,43,31), (cx-25,cy+6,50,22))
            pygame.draw.ellipse(self.canvas, u.dark, (cx-22,cy+8,44,17))
            pygame.draw.ellipse(self.canvas, u.color, (cx-22,cy+8,44,17), 2)
            if sel is u:
                pygame.draw.ellipse(self.canvas, C.C_GOLD, (cx-27, cy+3, 54, 28), 3)
            if u.uid in targets:
                pygame.draw.ellipse(self.canvas, C.C_ATTACK, (cx-26, cy+4, 52, 26), 2)
            model = animated_sprite(u.look, u.color, height, u.facing < 0, state, frame)
            if (u.acted and state not in ("melee","ranged","guard")) or u.flash > 0:
                model = model.copy()
                if u.acted and state not in ("melee","ranged","guard"):
                    model.fill((178, 178, 178, 255), special_flags=pygame.BLEND_RGBA_MULT)
                if u.flash > 0:
                    glow = int(100 * min(1, u.flash / .35))
                    model.fill((glow, glow, glow, 0), special_flags=pygame.BLEND_RGBA_ADD)
            self.canvas.blit(model, animation_rect(model,height,cx,cy+17))

            # здоровье
            bw, bh = 44, 6
            bx, by = cx - bw / 2, cy - 53
            pygame.draw.rect(self.canvas, (20, 19, 17), (bx - 1, by - 1, bw + 2, bh + 2), border_radius=3)
            pygame.draw.rect(self.canvas, (58, 55, 50), (bx, by, bw, bh), border_radius=2)
            pygame.draw.rect(self.canvas, hp_color(u.hp_frac), (bx, by, bw * u.hp_frac, bh), border_radius=2)

            # Две зоны брони: голубая полоса корпуса и светлая полоса головы.
            for i,(current,maximum,col) in enumerate(((u.body_armor,u.loadout.body,(117,165,186)),
                                                     (u.head_armor,u.loadout.head,(208,193,140)))):
                if maximum:
                    xx=bx+i*23
                    pygame.draw.rect(self.canvas,(40,43,42),(xx,by-6,21,4),border_radius=1)
                    pygame.draw.rect(self.canvas,col,(xx,by-6,21*current/maximum,4),border_radius=1)
            if u.morale != 0:
                mood_col = C.C_GOLD if u.morale>0 else C.C_HP_MID if u.morale==-1 else C.C_HP_BAD
                mark = "+" if u.morale>0 else "!" if u.morale==-1 else "!!" if u.morale==-2 else "Б"
                pygame.draw.circle(self.canvas,(32,28,24),(round(cx+24),round(cy-21)),9)
                pygame.draw.circle(self.canvas,mood_col,(round(cx+24),round(cy-21)),9,1)
                self.text(mark,cx+24,cy-21,15,mood_col,True,"center")
            if u.defending:
                pygame.draw.circle(self.canvas, C.C_MOVE, (int(cx + 16), int(cy + 14)), 7)
                pygame.draw.circle(self.canvas, (20, 30, 45), (int(cx + 16), int(cy + 14)), 7, 2)
            if u.acted:
                pygame.draw.circle(self.canvas, (60, 58, 54), (int(cx - 16), int(cy + 14)), 6)
                pygame.draw.line(self.canvas, (150, 148, 140), (cx - 19, cy + 14), (cx - 13, cy + 14), 2)

            if hover_hex == u.pos:
                img = self.font(18, True).render(u.name, True, C.C_TEXT)
                box = img.get_rect(center=(int(cx), int(cy - 66)))
                pygame.draw.rect(self.canvas, (18, 17, 15), box.inflate(10, 4), border_radius=4)
                pygame.draw.rect(self.canvas, shade(u.color, 1.2), box.inflate(10, 4), 1, border_radius=4)
                self.canvas.blit(img, box)

        # Короткая дуга замаха на ударе и стрела/болт после натяжения.
        a = battle.anim
        if a is not None and hasattr(a,"att") and not a.projectile and .34 <= a.t <= .58:
            x,y=center(a.att.pos)
            xx,yy=center(a.dfn.pos)
            angle=math.atan2(yy-y,xx-x)
            points=[(x+30*math.cos(angle+d),y-12+23*math.sin(angle+d)) for d in (-.65,-.3,0,.3,.65)]
            pygame.draw.lines(self.canvas,(237,219,154),False,points,2)
        if a is not None and getattr(a, "projectile", False) and 0.36 <= a.t <= a.impact_t:
            ax, ay = center(a.att.pos)
            bx, by = center(a.dfn.pos)
            t = (a.t - 0.36) / max(0.01, a.impact_t - 0.36)
            x, y = lerp(ax, bx, t), lerp(ay, by, t) - 15 - 18 * math.sin(math.pi * t)
            ang = math.atan2(by - ay, bx - ax)
            pygame.draw.line(self.canvas, (235, 225, 200),
                             (x - 9 * math.cos(ang), y - 9 * math.sin(ang)),
                             (x + 9 * math.cos(ang), y + 9 * math.sin(ang)), 2)
            tip=(x+9*math.cos(ang),y+9*math.sin(ang))
            pygame.draw.polygon(self.canvas,(239,237,209),[tip,(x+3*math.cos(ang+.6),y+3*math.sin(ang+.6)),(x+3*math.cos(ang-.6),y+3*math.sin(ang-.6))])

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
        self.text("тактический прототип", 168, 24, 18, C.C_MUTED)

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
        self.text("Пробел — конец хода     R — новый бой     H — правила     A — демо     Esc — меню",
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
        y+=20
        if u is None:
            self.text("никто не выбран", x, y+6, 20,C.C_MUTED)
            return y+44
        self.text(u.name,x,y,28,C.C_TEXT,True)
        self.text(u.type.name,x+w,y+8,18,u.color,True,"topright")
        y+=30
        top=y
        pygame.draw.rect(self.canvas,(43,45,37),(x,y,76,126),border_radius=5)
        pygame.draw.rect(self.canvas,C.C_PANEL_EDGE,(x,y,76,126),1,border_radius=5)
        pygame.draw.ellipse(self.canvas,u.dark,(x+9,y+103,58,14))
        image=sprite(u.look,u.color,103)
        self.canvas.blit(image,image.get_rect(midbottom=(x+38,y+119)))
        if u.leader:
            self.text("ЛИДЕР",x+38,y+9,15,C.C_GOLD,True,"center")
        x0=x+86; ww=w-86
        def bar(title,val,maximum,col,yy):
            self.text(title,x0,yy+1,15,C.C_MUTED,True)
            left=x0+46; width=ww-46
            pygame.draw.rect(self.canvas,(52,49,44),(left,yy,width,12),border_radius=3)
            if maximum:
                pygame.draw.rect(self.canvas,col,(left,yy,width*val/maximum,12),border_radius=3)
            self.text(f"{val}/{maximum}" if maximum else "нет",left+width/2,yy+6,15,C.C_TEXT,True,"center")
        stats=u.loadout
        bar("HP",u.hp,u.max_hp,hp_color(u.hp_frac),y)
        bar("Броня",u.body_armor,stats.body,(86,133,158),y+17)
        bar("Шлем",u.head_armor,stats.head,(139,125,83),y+34)
        mood_col=C.C_GOLD if u.morale>0 else C.C_HP_GOOD if u.morale==0 else C.C_HP_MID if u.morale==-1 else C.C_HP_BAD
        self.text(morale.label(u.morale)+" · "+str(u.type.resolve)+"%",x0,y+52,17,mood_col,True)
        self.text(u.status_text()+(" · стойка" if u.defending else ""),x0,y+69,16,C.C_MUTED)
        rows=[("Атака",str(stats.hit+morale.hit_mod(u))+"%"),("Защ.",str(stats.defense+morale.def_mod(u))),
              ("Урон",f"{stats.damage[0]}–{stats.damage[1]}"),("Ход",str(stats.move))]
        for i,(k,v) in enumerate(rows):
            col=i%2; row=i//2
            xx=x0+col*(ww//2)+(5 if col else 0); yy=y+86+row*18
            self.text(k,xx,yy,15,C.C_MUTED)
            self.text(v,xx+ww//2-(10 if col else 12),yy,16,C.C_TEXT,True,"topright")
        y=top+132
        self.text(f"{label('weapon',u.look.equipment.weapon)} · дальн. {combat.attack_range(u,battle)} · проб. {stats.pierce}%",x,y,17,C.C_TEXT)
        y+=18
        self.text(f"Вес {stats.weight} · стойка +{stats.guard} · убито {u.kills}",x,y,16,C.C_MUTED)
        return y+17

    def draw_target_block(self, battle, hover_hex, x, y, w):
        self._divider(x, y, w)
        y += 8
        sel = battle.selected
        target = battle.unit_at(hover_hex) if hover_hex else None
        if sel and target and target.side != sel.side:
            chance = combat.hit_chance(sel, target, battle)
            can = combat.in_range(sel, target, battle) and sel.can_act
            self.text("ЦЕЛЬ: " + target.name, x, y, 18, C.C_ENEMY, True)
            self.text(f"{target.hp}/{target.max_hp} HP", x + w, y, 17, C.C_MUTED, anchor="topright")
            y += 24
            col = C.C_HP_GOOD if chance >= 65 else (C.C_HP_MID if chance >= 40 else C.C_HP_BAD)
            self.text(f"{chance}%" if can else "—", x, y, 40, col if can else C.C_MUTED, True)
            self.text("шанс попадания" if can else "атака недоступна", x + 92, y + 6, 16, C.C_MUTED)
            lo, hi = combat.damage_preview(sel, target)
            blocked = distance(sel.pos,target.pos)<=combat.attack_range(sel,battle) and not battle.map.has_line_of_sight(sel.pos,target.pos)
            reason = "скала мешает" if blocked else "не достать" if not combat.in_range(sel,target,battle) else "уже походил"
            self.text(f"HP −{lo}…{hi}" if can else reason, x + 92, y + 24, 16,
                      C.C_TEXT if can else C.C_MUTED)
            y += 48
            self.text(f"Броня {target.body_armor}/{target.loadout.body} · шлем {target.head_armor}/{target.loadout.head}",x,y,16,C.C_MUTED)
            y += 17
            self.text("Дух: "+morale.label(target.morale) + (" · лидер" if target.leader else ""),x,y,16,C.C_MUTED)
            y += 17
            mods = combat.modifiers(sel, target, battle)
            if len(mods) > 6:
                mods = mods[:5] + [("Прочие модификаторы", sum(v for _,v in mods[5:]))]
            for name, val in mods:
                self.text(name, x, y, 16, C.C_MUTED)
                self.text(f"{val:+d}", x + w, y, 16,
                          C.C_HP_GOOD if val > 0 else C.C_HP_BAD, True, "topright")
                y += 17
            y += 3
            if target.fleeing:
                self.text("Цель в панике — не атакует и не держит ZoC",x,y,16,C.C_HP_BAD)
            elif combat.in_range(target, sel, battle):
                lo2, hi2 = combat.damage_preview(target, sel)
                back = combat.hit_chance(target, sel, battle)
                self.text(f"Враг достаёт: {lo2}–{hi2} при {back}%", x, y, 16, shade(C.C_ENEMY, 1.25))
            else:
                self.text("До тебя не достаёт", x, y, 16, C.C_MUTED)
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
            for k, v in info:
                self.text(k, x, y, 17, C.C_MUTED)
                self.text(v, x + w, y, 17, C.C_TEXT, True, "topright")
                y += 19
            y += 4
        hints = ["Наведи на врага — увидишь шанс попадания.",
                 "Красные точки пути — риск перехвата.",
                 "Скалы закрывают выстрел. Холм даёт стрелку +1 к дальности.",
                 "Лидер рядом поддерживает стойкость. Броня изнашивается."]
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
            col = u.color if u.active else (70, 68, 64)
            pygame.draw.circle(self.canvas, col, (x + 6, y + 8), 6)
            name_col = C.C_TEXT if u.active else (100, 97, 92)
            self.text(u.name, x + 18, y, 18, name_col, battle.selected is u)
            bw = 74
            bx = x + w - bw - 90
            pygame.draw.rect(self.canvas, (52, 49, 44), (bx, y + 5, bw, 7), border_radius=3)
            if u.active:
                pygame.draw.rect(self.canvas, hp_color(u.hp_frac), (bx, y + 5, bw * u.hp_frac, 7), border_radius=3)
            st = u.status_text() if not u.active or u.morale==0 else morale.label(u.morale)
            st_col = C.C_HP_BAD if u.fleeing else C.C_HP_MID if u.morale<0 and u.active else C.C_GOLD if u.morale>0 and u.active else C.C_HP_GOOD if st == "готов" else (C.C_GOLD if st == "переместился" else C.C_MUTED)
            self.text(st, x + w, y, 15, st_col, anchor="topright")
            y += 22
        return y

    def draw_log(self, battle, x, y, w):
        self._divider(x, y, w)
        y += 8
        self.text("ЖУРНАЛ БОЯ", x, y, 16, C.C_MUTED, True)
        y += 20
        bottom = C.WINDOW_H - 12
        key = (id(battle), battle.log_seq, w, y)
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
        box = pygame.Rect(0, 0, 560, 409)
        box.center = (cx, C.WINDOW_H // 2)
        pygame.draw.rect(self.canvas, C.C_PANEL, box, border_radius=10)
        pygame.draw.rect(self.canvas, shade(col, 0.7), box, 2, border_radius=10)
        self.text(title, cx, box.y + 46, 56, col, True, "center")
        if battle.end_reason in ("rout","escape"):
            sub = "Противник разгромлен и отступает." if win else "Отряд сломлен и отступает."
        else:
            sub = "Банда разбита. Тракт свободен." if win else "Отряд перебит."
        self.text(sub, cx, box.y + 92, 20, C.C_MUTED, anchor="center")
        s = battle.stats
        rows = [("Раундов", s["rounds"]), ("Убито бандитов", s["kills"]),
                ("Потеряно братьев", s["losses"]), ("Ушли с поля (братья / банда)", f"{s['fled_player']} / {s['fled_enemy']}"),
                ("Нанесено HP / броне", f"{s['dealt']} / {s['armor_dealt']}"),
                ("Получено HP / броне", f"{s['taken']} / {s['armor_taken']}")]
        y = box.y + 130
        for k, v in rows:
            self.text(k, box.x + 60, y, 20, C.C_MUTED)
            self.text(str(v), box.right - 60, y, 20, C.C_TEXT, True, "topright")
            y += 26
        self.text("R — новый бой    Esc — меню", cx, box.bottom - 28, 20, C.C_GOLD, True, "center")

    def draw_help(self):
        veil = pygame.Surface((C.WINDOW_W, C.WINDOW_H), pygame.SRCALPHA)
        veil.fill((10, 9, 8, 210))
        self.canvas.blit(veil, (0, 0))
        box = pygame.Rect(0, 0, 840, 610)
        box.center = (C.WINDOW_W // 2, C.WINDOW_H // 2)
        pygame.draw.rect(self.canvas, C.C_PANEL, box, border_radius=10)
        pygame.draw.rect(self.canvas, C.C_PANEL_EDGE, box, 2, border_radius=10)
        self.text("ПРАВИЛА ЗА 30 СЕКУНД", box.centerx, box.y + 34, 34, C.C_GOLD, True, "center")
        lines = [
            "Ход стороны: по одному перемещению и действию (атака или стойка).",
            "Характеристики зависят от оружия, щита, шлема и веса комплекта.",
            "Лук — 3 гекса, арбалет — 4, копьё — 2; стрелки с холма получают +1.",
            "Скалы блокируют атаки дальше соседнего гекса. Враг рядом мешает стрелять.",
            "",
            "Урон делится на HP и износ брони. Часть урона проходит сквозь защиту.",
            "20% обычных попаданий и каждый критический удар приходятся в голову.",
            "Шлем и доспех теряют прочность отдельно. Разбитая броня не поглощает урон.",
            "",
            "Зона контроля: выход из-под контроля ближнего бойца стоит +1 ОД.",
            "Свободный удар (+10% точности) при попадании прерывает движение.",
            "",
            "Боевой дух падает от тяжёлых ран, потерь и окружения.",
            "Лидер рядом: +15 к проверке стойкости; его смерть влияет на весь отряд.",
            "Убийство врага поднимает дух; в безопасном месте возможно восстановление.",
            "Паника: боец бежит к своему краю, не атакует и не держит зону контроля.",
            "Полный разгром духа стороны завершает бой; ушедшие не считаются погибшими.",
        ]
        y = box.y + 76
        for ln in lines:
            if ln:
                self.text(ln, box.x + 36, y, 20, C.C_TEXT)
            y += 27
        self.text("H / Esc — закрыть", box.centerx, box.bottom - 30, 20, C.C_GOLD, True, "center")

