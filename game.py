# -*- coding: utf-8 -*-
"""Состояние боя: ходы, действия, Зоны Контроля, боевой дух, анимации, журнал.

Модель отделена от отрисовки и от ввода — можно гонять бой без окна
(см. selftest.py) или отдать обе стороны ИИ (демо-режим).
"""
from __future__ import annotations

import random
from dataclasses import dataclass

import ai
import combat
import config as C
from hexmap import HexMap, center, distance, neighbors
import morale
import units as U
from units import Unit, make_side


# --------------------------------------------------------------------------- анимации
@dataclass
class MoveAnim:
    unit: Unit
    path: list
    idx: int = 1
    t: float = 0.0
    step: float = C.ANIM_MOVE_STEP

    def update(self, dt: float, battle) -> bool:
        self.t += dt / self.step
        while self.t >= 1.0 and self.idx < len(self.path):
            prev_hex = self.path[self.idx - 1]
            if battle.trigger_zoc_opportunity(self.unit, prev_hex):
                self.unit.pos = battle.resolve_stop_hex(self.unit, self.path, self.idx - 1)
                self.unit.offset = (0.0, 0.0)
                return True
            self.unit.pos = self.path[self.idx]
            self.idx += 1
            self.t -= 1.0
        if self.idx >= len(self.path):
            self.unit.pos = battle.resolve_stop_hex(self.unit, self.path, len(self.path) - 1)
            self.unit.offset = (0.0, 0.0)
            return True
        ax, ay = center(self.path[self.idx - 1])
        bx, by = center(self.path[self.idx])
        self.unit.offset = ((bx - ax) * self.t, (by - ay) * self.t)
        if abs(bx - ax) > 0.1:
            self.unit.facing = 1 if bx > ax else -1
        return False


@dataclass
class AttackAnim:
    att: Unit
    dfn: Unit
    impact_t: float
    dur: float = C.ANIM_ATTACK
    t: float = 0.0
    applied: bool = False
    projectile: bool = False

    def update(self, dt: float, battle) -> bool:
        self.t += dt / self.dur
        if not self.applied and self.t >= self.impact_t:
            self.applied = True
            battle.apply_attack(self.att, self.dfn)
        if not self.projectile:
            ax, ay = center(self.att.pos)
            bx, by = center(self.dfn.pos)
            dx, dy = bx - ax, by - ay
            n = max(1.0, (dx * dx + dy * dy) ** 0.5)
            k = 14.0 * max(0.0, 1.0 - abs(self.t - self.impact_t) / self.impact_t)
            self.att.offset = (dx / n * k, dy / n * k)
            self.att.facing = 1 if dx >= 0 else -1
        if self.t >= 1.0:
            self.att.offset = (0.0, 0.0)
            return True
        return False


@dataclass
class Effect:
    text: str
    x: float
    y: float
    color: tuple
    ttl: float = C.EFFECT_TTL
    size: int = 22
    life: float = C.EFFECT_TTL

    def update(self, dt: float):
        self.ttl -= dt
        self.y -= 26 * dt


# --------------------------------------------------------------------------- бой
class Battle:
    def __init__(self, seed: int | None = None, auto_player: bool = False, speed: float = 1.0):
        self.seed = seed if seed is not None else random.randrange(1 << 30)
        self.rng = random.Random(self.seed)
        self.speed = speed
        self.auto_player = auto_player

        self.map = HexMap.generate(self.rng)
        self.units: list[Unit] = []
        self.units += make_side("player", U.PLAYER_ROSTER,
                                self._spawn(len(U.PLAYER_ROSTER), left=True), self.rng, 0)
        self.units += make_side("enemy", U.ENEMY_ROSTER,
                                self._spawn(len(U.ENEMY_ROSTER), left=False), self.rng, 100)

        self.round = 1
        self.phase = "player"          # player | enemy | over
        self.result: str | None = None  # win | lose
        self.selected: Unit | None = None
        self.log: list[tuple[str, tuple]] = []
        self.log_seq = 0
        self.effects: list[Effect] = []
        self.corpses: list[tuple] = []
        self.anim = None
        self.script: list = []
        self.timer = 0.35
        self.shake = 0.0
        self._pending_end = False
        self.stats = {"kills": 0, "losses": 0, "dealt": 0, "taken": 0, "rounds": 1}
        self.on_event = None            # подписчик на звуки (см. sfx.py)

        self.add_log("Бой начался. Банда перекрыла тракт.", C.C_GOLD)
        self.add_log("— Раунд 1: ход братьев —", C.C_PLAYER)
        self.select_next_ready()

    # --- расстановка --------------------------------------------------------
    @staticmethod
    def _spawn(n: int, left: bool) -> list[tuple[int, int]]:
        cols = (1, 0) if left else (C.MAP_COLS - 2, C.MAP_COLS - 1)
        out = []
        for i in range(n):
            r = int((i + 0.5) * C.MAP_ROWS / n)
            out.append((cols[i % 2], min(C.MAP_ROWS - 1, r)))
        return out

    # --- запросы ------------------------------------------------------------
    def alive(self, side: str) -> list[Unit]:
        return [u for u in self.units if u.alive and u.side == side]

    def unit_at(self, h) -> Unit | None:
        return next((u for u in self.units if u.alive and u.pos == h), None)

    def resolve_stop_hex(self, unit: Unit, path: list, stop_idx: int):
        """Ближайший свободный гекс на пройденном участке пути (не допускает наложения бойцов)."""
        if not path:
            return unit.pos
        hi = max(0, min(stop_idx, len(path) - 1))
        for i in range(hi, -1, -1):
            h = path[i]
            occ = self.unit_at(h)
            if occ is None or occ is unit:
                return h
        return path[0]

    def pass_blocked(self, unit: Unit) -> set:
        return {u.pos for u in self.units if u.alive and u.side != unit.side}

    def end_blocked(self, unit: Unit) -> set:
        return {u.pos for u in self.units if u.alive and u is not unit}

    def reachable_for(self, unit: Unit) -> dict:
        if not unit.can_move:
            return {unit.pos: 0}
        return self.map.reachable(
            unit.pos, unit.type.move,
            self.pass_blocked(unit), self.end_blocked(unit),
            self.enemy_zoc_hexes(unit.side),
        )

    def targets_for(self, unit: Unit) -> list[Unit]:
        if not unit.can_act or unit.fleeing:
            return []
        return [e for e in self.units
                if e.alive and e.side != unit.side and combat.in_range(unit, e, self)]

    # --- зоны контроля (ZoC) ------------------------------------------------
    def zoc_holders_at(self, h, for_side: str) -> list[Unit]:
        """Враги ближнего боя (не в панике), контролирующие гекс h."""
        return [u for u in self.units
                if u.alive and u.side != for_side and not u.ranged and not u.fleeing
                and distance(u.pos, h) == 1]

    def enemy_zoc_hexes(self, for_side: str) -> set:
        """Все гексы, находящиеся под зоной контроля врагов."""
        hexes = set()
        for u in self.units:
            if u.alive and u.side != for_side and not u.ranged and not u.fleeing:
                hexes.update(neighbors(u.pos))
        return hexes

    def trigger_zoc_opportunity(self, mover: Unit, from_hex) -> bool:
        """Свободные удары при выходе из from_hex. Возвращает True, если движение прервано."""
        if not mover.alive:
            return True
        holders = self.zoc_holders_at(from_hex, mover.side)
        if not holders:
            return False
        stopped = False
        for att in holders:
            if not att.alive or not mover.alive:
                continue
            res = combat.resolve_zoc(att, mover, self, self.rng)
            if not res.hit:
                self.emit("miss")
                self.pop_text(from_hex, "ушёл из ZoC", (190, 190, 180), 16)
                self.add_log(f"{att.name} пытается перехватить {mover.name}: промах ({res.chance}%).", C.C_MUTED)
                continue
            stopped = True
            self.emit("crit" if res.crit else "hit")
            color = C.C_GOLD if res.crit else (240, 210, 190)
            self.pop_text(from_hex, f"ПЕРЕХВАТ -{res.damage}", color, 22)
            self.shake = 0.22 if res.crit else 0.12
            side_color = C.C_PLAYER if att.side == "player" else C.C_ENEMY
            self.add_log(
                f"Перехват! {att.name} бьёт отходящего {mover.name}: {res.damage} урона"
                f"{' — КРИТ!' if res.crit else ''} ({res.chance}%).", side_color
            )
            if att.side == "player":
                self.stats["dealt"] += res.damage
            else:
                self.stats["taken"] += res.damage
            if res.killed:
                self.emit("death")
                if mover.type.sprite is None:
                    self.corpses.append((from_hex, mover.side, mover.name))
                self.pop_text(from_hex, "погиб", (210, 90, 80), 20)
                if mover.side == "enemy":
                    self.stats["kills"] += 1
                    self.add_log(f"{mover.name} ({mover.type.name}) убит при отступлении.", C.C_GOLD)
                else:
                    self.stats["losses"] += 1
                    self.add_log(f"{mover.name} ({mover.type.name}) погиб при отступлении.", C.C_HP_BAD)
                if self.selected is mover:
                    self.selected = None
                morale.on_ally_killed(self, mover)
                morale.on_enemy_killed(self, att)
                self.check_end()
                break
            else:
                morale.on_heavy_wound(self, mover, res.damage)
                self.check_end()
        if stopped:
            self._maybe_auto_end()
        return stopped

    @property
    def busy(self) -> bool:
        return self.anim is not None or self.timer > 0 or bool(self.script)

    @property
    def player_turn(self) -> bool:
        return self.phase == "player" and not self.auto_player

    # --- журнал и эффекты ---------------------------------------------------
    def emit(self, name: str, **kw):
        if self.on_event:
            self.on_event(name, **kw)

    def add_log(self, text: str, color: tuple = C.C_TEXT):
        self.log.append((text, color))
        self.log_seq += 1
        if len(self.log) > 120:
            del self.log[:-120]

    def pop_text(self, h, text: str, color: tuple, size: int = 22):
        x, y = center(h)
        self.effects.append(Effect(text, x, y - 26, color, size=size))

    # --- действия -----------------------------------------------------------
    def select(self, unit: Unit | None):
        if unit is not None and unit.side == "player" and unit.alive:
            if unit.fleeing:
                self.pop_text(unit.pos, "в панике!", C.C_HP_BAD, 18)
                return
            self.selected = unit
            self.emit("click")

    def select_next_ready(self):
        ready = [u for u in self.alive("player") if not u.acted and not u.fleeing]
        if not ready:
            controllable = [u for u in self.alive("player") if not u.fleeing]
            self.selected = controllable[0] if controllable else None
            return
        cur = self.selected
        if cur in ready:
            i = ready.index(cur)
            self.selected = ready[(i + 1) % len(ready)]
        else:
            self.selected = ready[0]

    def do_move(self, unit: Unit, path: list):
        if len(path) < 2 or not unit.can_move:
            return
        occ = self.unit_at(path[-1])
        if occ is not None and occ is not unit:
            return
        unit.moved = True
        unit.defending = False
        self.anim = MoveAnim(unit, path)
        self.emit("step")

    def do_attack(self, att: Unit, dfn: Unit):
        if not att.can_act or att.fleeing or not dfn.alive or not combat.in_range(att, dfn, self):
            return
        att.acted = True
        att.moved = True
        att.defending = False
        ranged = att.ranged
        self.anim = AttackAnim(att, dfn, impact_t=0.60 if ranged else 0.45, projectile=ranged)
        self.emit("bow" if ranged else "swing")

    def do_defend(self, unit: Unit):
        if not unit.can_act or unit.fleeing:
            return
        unit.defending = True
        unit.acted = True
        unit.moved = True
        self.pop_text(unit.pos, "стойка", C.C_MOVE, 18)
        self.emit("guard")
        self.add_log(f"{unit.name} встаёт в стойку (+{unit.type.defend_bonus} защиты).", C.C_MUTED)
        self._maybe_auto_end()

    def do_pass(self, unit: Unit):
        """Завершить ход бойца без стойки (используется при бегстве)."""
        if not unit.alive:
            return
        unit.acted = True
        unit.moved = True
        unit.defending = False

    def apply_attack(self, att: Unit, dfn: Unit):
        if not att.alive or not dfn.alive:
            return
        res = combat.resolve(att, dfn, self, self.rng)
        verb = "стреляет в" if att.ranged else "бьёт"
        who = f"{att.name} ({att.type.name})"
        if not res.hit:
            self.emit("miss")
            self.pop_text(dfn.pos, "промах", (190, 190, 180), 18)
            self.add_log(f"{who} {verb} {dfn.name}: промах ({res.chance}%).", C.C_MUTED)
            self._maybe_auto_end()
            return
        self.emit("crit" if res.crit else "hit")
        color = C.C_GOLD if res.crit else (240, 210, 190)
        self.pop_text(dfn.pos, f"-{res.damage}" + (" КРИТ" if res.crit else ""), color,
                      26 if res.crit else 22)
        self.shake = 0.22 if res.crit else 0.10
        side_color = C.C_PLAYER if att.side == "player" else C.C_ENEMY
        self.add_log(f"{who} {verb} {dfn.name}: {res.damage} урона"
                     f"{' — КРИТ!' if res.crit else ''} ({res.chance}%).", side_color)
        if att.side == "player":
            self.stats["dealt"] += res.damage
        else:
            self.stats["taken"] += res.damage
        if res.killed:
            self.emit("death")
            if dfn.type.sprite is None:
                self.corpses.append((dfn.pos, dfn.side, dfn.name))
            self.pop_text(dfn.pos, "погиб", (210, 90, 80), 20)
            if dfn.side == "enemy":
                self.stats["kills"] += 1
                self.add_log(f"{dfn.name} ({dfn.type.name}) мёртв.", C.C_GOLD)
            else:
                self.stats["losses"] += 1
                self.add_log(f"{dfn.name} ({dfn.type.name}) погиб. Ему не повезло.", C.C_HP_BAD)
            if self.selected is dfn:
                self.selected = None
            morale.on_ally_killed(self, dfn)
            morale.on_enemy_killed(self, att)
            self.check_end()
        else:
            morale.on_heavy_wound(self, dfn, res.damage)
            self.check_end()
        self._maybe_auto_end()

    def _maybe_auto_end(self):
        if self.phase == "player" and not self.auto_player and self.result is None:
            controllable_ready = [u for u in self.alive("player") if not u.acted and not u.fleeing]
            if not controllable_ready:
                # Если остались только бегущие братья — даём им автоматически пробежать перед сменой фазы
                if any(u.fleeing and not u.acted for u in self.alive("player")):
                    return
                self._pending_end = True
                self.timer = max(self.timer, 0.45)
            elif self.selected is None or self.selected.acted or self.selected.fleeing:
                self.select_next_ready()

    # --- ходы ---------------------------------------------------------------
    def end_player_phase(self):
        if self.phase != "player" or self.result is not None:
            return
        self.phase = "enemy"
        self.selected = None
        self.script = []
        self.timer = 0.25
        self.add_log(f"— Раунд {self.round}: ход бандитов —", C.C_ENEMY)
        morale.on_phase_start(self, "enemy")
        self.check_end()

    def _end_enemy_phase(self):
        self.round += 1
        self.stats["rounds"] = self.round
        for u in self.units:
            u.reset_turn()
        self.phase = "player"
        self.script = []
        self.timer = 0.15
        self.add_log(f"— Раунд {self.round}: ход братьев —", C.C_PLAYER)
        morale.on_phase_start(self, "player")
        self.check_end()
        if self.result is None:
            self.select_next_ready()

    def check_end(self):
        if self.result is not None:
            return
        alive_enemies = self.alive("enemy")
        alive_players = self.alive("player")

        if not alive_enemies:
            self.result = "win"
            msg = "Банда разбита. Тракт свободен."
        elif all(u.fleeing for u in alive_enemies):
            self.result = "win"
            msg = "Остатки банды разбежались в панике! Тракт свободен."
        elif not alive_players:
            self.result = "lose"
            msg = "Отряд перебит. Вороньё слетается."
        elif all(u.fleeing for u in alive_players):
            self.result = "lose"
            msg = "Братья в панике бежали с поля боя."

        if self.result:
            self.phase = "over"
            self.script = []
            self.timer = 0.0
            self._pending_end = False
            self.stats["rounds"] = self.round
            self.emit("win" if self.result == "win" else "lose")
            self.add_log(msg, C.C_GOLD if self.result == "win" else C.C_HP_BAD)

    # --- главный тик --------------------------------------------------------
    def update(self, dt: float):
        dt *= self.speed
        for e in self.effects:
            e.update(dt)
        self.effects = [e for e in self.effects if e.ttl > 0]
        for u in self.units:
            if u.flash > 0:
                u.flash = max(0.0, u.flash - dt)
            if not u.alive and u.death_t < 1.0:
                u.death_t = min(1.0, u.death_t + dt * 1.4)
        if self.shake > 0:
            self.shake = max(0.0, self.shake - dt)

        if self.anim is not None:
            if self.anim.update(dt, self):
                self.anim = None
            return
        if self.result is not None:
            return
        if self.timer > 0:
            self.timer -= dt
            if self.timer <= 0 and self._pending_end:
                self._pending_end = False
                self.end_player_phase()
            return
        if self.script:
            self._run_step()
            return

        side = self.phase
        if side == "player" and not self.auto_player:
            # Если остались непоходившие братья — ждём игрока;
            # если все управляемые братья походили, автоматически прогоняем бегущих
            if any(u.alive and not u.acted and not u.fleeing for u in self.alive("player")):
                return
            fleeing_actor = next((u for u in self.alive("player") if u.fleeing and not u.acted), None)
            if fleeing_actor is None:
                return
            self.script = morale.plan_flee(fleeing_actor, self) + [("pause", C.AI_PAUSE)]
            return

        actor = next((u for u in self.units if u.alive and u.side == side and not u.acted), None)
        if actor is None:
            if side == "enemy":
                self._end_enemy_phase()
            else:
                self.end_player_phase()
            return
        self.script = ai.plan(actor, self) + [("pause", C.AI_PAUSE)]

    def _run_step(self):
        kind, arg = self.script.pop(0)
        if kind == "move":
            unit = self._current_actor()
            if unit:
                self.do_move(unit, arg)
        elif kind == "attack":
            unit = self._current_actor()
            if unit and not unit.fleeing and arg.alive and combat.in_range(unit, arg, self):
                self.do_attack(unit, arg)
            elif unit:
                self.script = ai.plan(unit, self) + [("pause", C.AI_PAUSE)]
        elif kind == "defend":
            unit = self._current_actor()
            if unit:
                if unit.fleeing:
                    self.do_pass(unit)
                else:
                    self.do_defend(unit)
        elif kind == "pass":
            unit = self._current_actor()
            if unit:
                self.do_pass(unit)
                self._maybe_auto_end()
        elif kind == "pause":
            self.timer = arg

    def _current_actor(self) -> Unit | None:
        """Кто сейчас ходит по сценарию: первый непоходивший боец текущей стороны."""
        side = self.phase
        return next((u for u in self.units if u.alive and u.side == side and not u.acted), None)

    # --- ввод игрока --------------------------------------------------------
    def click_hex(self, h):
        if not self.player_turn or self.busy or h is None:
            return
        target = self.unit_at(h)
        sel = self.selected
        if target and target.side == "player":
            self.select(target)
            return
        if sel is None or not sel.alive or sel.fleeing:
            return
        if target and target.side == "enemy":
            if not sel.can_act:
                self.pop_text(sel.pos, "уже походил", C.C_MUTED, 18)
            elif combat.in_range(sel, target, self):
                self.do_attack(sel, target)
            else:
                if (sel.ranged
                        and distance(sel.pos, target.pos) <= combat.attack_range(sel, self)
                        and not self.map.has_line_of_sight(sel.pos, target.pos)):
                    self.pop_text(h, "скала мешает", C.C_MUTED, 18)
                else:
                    self.pop_text(h, "не достать", C.C_MUTED, 18)
            return
        if sel.can_move:
            reach = self.reachable_for(sel)
            if h in reach and h != sel.pos:
                path = self.map.path(
                    sel.pos, h, sel.type.move,
                    self.pass_blocked(sel), self.enemy_zoc_hexes(sel.side)
                )
                if path and self.unit_at(path[-1]) is None:
                    self.do_move(sel, path)
            elif h != sel.pos:
                self.pop_text(h, "не дойти", C.C_MUTED, 18)
        elif h != sel.pos:
            self.pop_text(sel.pos, "уже переместился", C.C_MUTED, 18)
