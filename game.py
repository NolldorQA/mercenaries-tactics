# -*- coding: utf-8 -*-
"""Состояние боя: ходы, действия, анимации, журнал, условия победы.

Модель отделена от отрисовки и от ввода — можно гонять бой без окна
(см. selftest.py) или отдать обе стороны ИИ (демо-режим).
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

import ai
import morale
import combat
import config as C
from hexmap import Hex, HexMap, center, distance, neighbors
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
    checked_idx: int = 0

    def update(self, dt: float, battle) -> bool:
        self.t += dt / self.step
        while self.idx < len(self.path):
            # Проверяем перехват один раз перед началом каждого шага, включая большой dt.
            if self.checked_idx != self.idx:
                self.checked_idx = self.idx
                stop = battle.free_stop(self.unit, self.path[:self.idx])
                if battle.trigger_zoc(self.unit, stop):
                    self.unit.pos = stop
                    self.unit.offset = (0.0, 0.0)
                    if battle.script_actor is self.unit and battle.result is None:
                        if self.unit.active:
                            battle.queue_actor(self.unit)
                        else:
                            battle.clear_script()
                    return True
            if self.t < 1:
                break
            self.unit.pos = self.path[self.idx]
            self.idx += 1
            self.t -= 1.0
        if self.idx >= len(self.path):
            self.unit.pos = self.path[-1]
            self.unit.offset = (0.0, 0.0)
            return True
        ax, ay = center(self.path[self.idx - 1])
        bx, by = center(self.path[self.idx])
        self.unit.offset = ((bx - ax) * self.t, (by - ay) * self.t)
        if abs(bx - ax) > 1:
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
            battle._apply_attack(self.att, self.dfn)
        # Направление обновляется и для выстрела.
        self.att.facing = 1 if center(self.dfn.pos)[0] >= center(self.att.pos)[0] else -1
        if not self.projectile:
            # замах-выпад в сторону цели и возврат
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
    def __init__(self, seed: int | None = None, auto_player: bool = False, speed: float = 1.0, looks: dict | None = None):
        self.seed = seed if seed is not None else random.randrange(1 << 30)
        self.rng = random.Random(self.seed)
        self.morale_rng = random.Random(self.seed ^ 0x4D4F52414C45)
        self.speed = speed
        self.auto_player = auto_player

        self.map = HexMap.generate(self.rng)
        self.units: list[Unit] = []
        self.units += make_side("player", U.PLAYER_ROSTER,
                                self._spawn(len(U.PLAYER_ROSTER), left=True), self.rng, 0, self.seed, looks)
        self.units += make_side("enemy", U.ENEMY_ROSTER,
                                self._spawn(len(U.ENEMY_ROSTER), left=False), self.rng, 100, self.seed, looks)

        self.round = 1
        self.phase = "player"          # player | enemy | over
        self.result: str | None = None  # win | lose
        self.end_reason: str | None = None
        self.selected: Unit | None = None
        self.log_seq = 0
        self.visual_time = 0.0
        self.log: list[tuple[str, tuple]] = []
        self.effects: list[Effect] = []
        self.corpses: list[tuple] = []
        self.anim = None
        self.script: list = []
        self.script_actor: Unit | None = None
        self.timer = 0.35
        self.shake = 0.0
        self._pending_end = False
        self.stats = {"kills": 0, "losses": 0, "dealt": 0, "taken": 0, "rounds": 1, "armor_dealt": 0, "armor_taken": 0,
                      "fled_player": 0, "fled_enemy": 0}
        self.on_event = None            # подписчик на звуки (см. sfx.py)

        self.add_log("Бой начался. Банда перекрыла тракт.", C.C_GOLD)
        self.add_log("— Раунд 1: ход братьев —", C.C_PLAYER)
        self.select_next_ready()

    # --- расстановка --------------------------------------------------------
    @staticmethod
    def _spawn(n: int, left: bool) -> list[tuple[int, int]]:
        if not 0 <= n <= 2 * C.MAP_ROWS:
            raise ValueError("Состав не помещается в зоне высадки")
        cols = (1, 0) if left else (C.MAP_COLS - 2, C.MAP_COLS - 1)
        out = []
        for i in range(n):
            r = int((i + 0.5) * C.MAP_ROWS / n)
            out.append((cols[i % 2], min(C.MAP_ROWS - 1, r)))
        return out

    # --- запросы ------------------------------------------------------------
    def alive(self, side: str) -> list[Unit]:
        """Бойцы на поле, не включая ушедших живыми."""
        return [u for u in self.units if u.active and u.side == side]

    def unit_at(self, h) -> Unit | None:
        return next((u for u in self.units if u.active and u.pos == h), None)

    def pass_blocked(self, unit: Unit) -> set:
        return {u.pos for u in self.units if u.active and u.side != unit.side}

    def end_blocked(self, unit: Unit) -> set:
        return {u.pos for u in self.units if u.active and u is not unit}

    def reachable_for(self, unit: Unit, fleeing=False) -> dict:
        if not (unit.can_flee_move if fleeing else unit.can_move):
            return {unit.pos: 0}
        return self.map.reachable(unit.pos, unit.loadout.move,
                                  self.pass_blocked(unit), self.end_blocked(unit), self.enemy_zoc_hexes(unit.side))

    def targets_for(self, unit: Unit) -> list[Unit]:
        if not unit.can_act:
            return []
        return [e for e in self.units
                if e.active and e.side != unit.side and combat.in_range(unit, e, self)]

    def enemy_zoc_hexes(self, side: str) -> set[Hex]:
        return {h for u in self.units if u.active and not u.fleeing and u.side != side and not u.ranged
                for h in neighbors(u.pos)}

    def zoc_holders_at(self, h: Hex, side: str) -> list[Unit]:
        return [u for u in self.units if u.active and not u.fleeing and u.side != side and not u.ranged
                and distance(u.pos, h) == 1]

    def find_path(self, unit: Unit, goal: Hex) -> list[Hex]:
        return self.map.path(unit.pos, goal, unit.loadout.move, self.pass_blocked(unit),
                             self.enemy_zoc_hexes(unit.side))

    def free_stop(self, unit: Unit, traversed: list[Hex]) -> Hex:
        # Союзника разрешено пройти, но при перехвате откатываемся к свободной клетке.
        occupied = self.end_blocked(unit)
        return next(h for h in reversed(traversed) if h not in occupied)

    def trigger_zoc(self, mover: Unit, stop_hex: Hex) -> bool:
        """Свободные удары врагов с текущего гекса; не расходуют их ход."""
        stopped = False
        for attacker in self.zoc_holders_at(mover.pos, mover.side):
            if not mover.active or self.result is not None:
                break
            if not attacker.active or attacker.fleeing:
                continue
            attacker.reaction_t = C.ANIM_ATTACK
            attacker.facing = 1 if center(mover.pos)[0] >= center(attacker.pos)[0] else -1
            # Расчёт укрытия и окружения — в атакуемой клетке, труп — на свободной.
            res = combat.resolve(attacker, mover, self, self.rng, C.ZOC_HIT_BONUS)
            self._report_attack(attacker, mover, res, reaction=True, stop_hex=stop_hex)
            stopped |= res.hit
        if stopped:
            self._maybe_auto_end()
        return stopped

    def pending_flee(self):
        if self.result is not None:
            return None
        return next((u for u in self.alive(self.phase) if u.fleeing and not u.acted), None)

    @property
    def busy(self) -> bool:
        return (self.anim is not None or self.timer > 0 or bool(self.script)
                or self.pending_flee() is not None)

    def clear_script(self):
        self.script = []
        self.script_actor = None

    def queue_actor(self, unit):
        self.script_actor = unit
        self.script = ai.plan(unit, self) + [("pause", C.AI_PAUSE)]

    @property
    def player_turn(self) -> bool:
        return self.phase == "player" and not self.auto_player

    # --- журнал и эффекты ---------------------------------------------------
    def emit(self, name: str, **kw):
        if self.on_event:
            self.on_event(name, **kw)

    def add_log(self, text: str, color: tuple = C.C_TEXT):
        self.log_seq += 1
        self.log.append((text, color))
        if len(self.log) > 120:
            del self.log[:-120]

    def pop_text(self, h, text: str, color: tuple, size: int = 22):
        x, y = center(h)
        self.effects.append(Effect(text, x, y - 26, color, size=size))

    # --- действия -----------------------------------------------------------
    def select(self, unit: Unit | None):
        if self.player_turn and not self.busy and unit in self.units and unit.side == "player" and unit.active and not unit.fleeing:
            self.selected = unit
            self.emit("click")

    def select_next_ready(self):
        ready = [u for u in self.alive("player") if not u.acted and not u.fleeing]
        if not ready:
            self.selected = next((u for u in self.alive("player") if not u.fleeing), None)
            return
        cur = self.selected
        if cur in ready:
            i = ready.index(cur)
            self.selected = ready[(i + 1) % len(ready)]
        else:
            self.selected = ready[0]

    def _can_command(self, unit: Unit) -> bool:
        """Единый шлюз для действий игрока и ИИ; очередь ИИ может быть непустой."""
        return (self.result is None and unit in self.units and unit.active
                and unit.side == self.phase and self.anim is None
                and self.timer <= 0 and not self._pending_end)

    def can_move_path(self, unit: Unit, path: list[Hex], fleeing=False) -> bool:
        if not self._can_command(unit) or not (unit.can_flee_move if fleeing else unit.can_move) or len(path) < 2:
            return False
        if path[0] != unit.pos or path[-1] == unit.pos or path[-1] in self.end_blocked(unit):
            return False
        blocked = self.pass_blocked(unit)
        cost = 0
        zoc = self.enemy_zoc_hexes(unit.side)
        for previous, h in zip(path, path[1:]):
            if not self.map.passable(h) or h in blocked or distance(previous, h) != 1:
                return False
            cost += self.map.step_cost(previous, h, zoc)
            if cost > unit.loadout.move:
                return False
        return True

    def can_attack(self, att: Unit, dfn: Unit) -> bool:
        return (self._can_command(att) and att.can_act and dfn in self.units
                and dfn.active and dfn.side != att.side and combat.in_range(att, dfn, self))

    def can_defend(self, unit: Unit) -> bool:
        return self._can_command(unit) and unit.can_act

    def do_move(self, unit: Unit, path: list[Hex]) -> bool:
        return self._move(unit, path, fleeing=False)

    def _move(self, unit: Unit, path: list[Hex], fleeing: bool) -> bool:
        if not self.can_move_path(unit, path, fleeing=fleeing):
            return False
        unit.moved = True
        unit.defending = False
        self.anim = MoveAnim(unit, list(path))
        self.emit("step", actor=unit.uid, hex=list(unit.pos), fleeing=fleeing)
        return True

    def do_attack(self, att: Unit, dfn: Unit) -> bool:
        if not self.can_attack(att, dfn):
            return False
        att.acted = True
        att.moved = True
        att.defending = False
        ranged = att.ranged
        self.anim = AttackAnim(att, dfn, impact_t=0.60 if ranged else 0.45, projectile=ranged)
        self.emit("bow" if ranged else "swing", actor=att.uid, target=dfn.uid, hex=list(att.pos), weapon=att.look.equipment.weapon)
        return True

    def do_defend(self, unit: Unit) -> bool:
        if not self.can_defend(unit):
            return False
        unit.defending = True
        unit.acted = True
        unit.moved = True
        self.pop_text(unit.pos, "стойка", C.C_MOVE, 18)
        self.emit("guard", actor=unit.uid, hex=list(unit.pos), shield=unit.look.equipment.shield)
        self.add_log(f"{unit.name} встаёт в стойку (+{unit.loadout.guard} защиты).", C.C_MUTED)
        self._maybe_auto_end()
        return True

    def _apply_attack(self, att: Unit, dfn: Unit):
        if not att.active or not dfn.active or att.fleeing:
            return
        res = combat.resolve(att, dfn, self, self.rng)
        self._report_attack(att, dfn, res)

    def _report_attack(self, att, dfn, res, reaction=False, stop_hex=None):
        verb = "перехватывает" if reaction else "стреляет в" if att.ranged else "бьёт"
        who = f"{att.name} ({att.type.name})"
        # Structured presentation metadata; the same resolved result is still
        # the sole authority. 2D sound subscribers accept and ignore kwargs.
        impact = dict(actor=att.uid, target=dfn.uid, hex=list(dfn.pos),
                      weapon=att.look.equipment.weapon, reaction=reaction,
                      damage=res.damage, armor_damage=res.armor_damage,
                      location=res.location, critical=res.crit, killed=res.killed,
                      armor_broken=bool(res.armor_damage and
                                        (dfn.head_armor if res.location == "head" else dfn.body_armor) == 0))
        if not res.hit:
            self.emit("miss", **impact)
            self.pop_text(dfn.pos, "промах", (190, 190, 180), 18)
            self.add_log(f"{who} {verb} {dfn.name}: промах ({res.chance}%).", C.C_MUTED)
            if not reaction:
                self._maybe_auto_end()
            return
        self.emit("crit" if res.crit else "hit", **impact)
        color = C.C_GOLD if res.crit else (240, 210, 190)
        self.pop_text(dfn.pos, ("ПЕРЕХВАТ " if reaction else "") + f"-{res.damage}" + (" КРИТ" if res.crit else ""), color,
                      26 if res.crit else 22)
        self.shake = 0.22 if res.crit else 0.10
        side_color = C.C_PLAYER if att.side == "player" else C.C_ENEMY
        location = "шлем" if res.location == "head" else "броня"
        self.add_log(f"{who} {verb} {dfn.name}: −{res.damage} HP"
                     f"{', '+location+' −'+str(res.armor_damage) if res.armor_damage else ''}"
                     f"{' — КРИТ!' if res.crit else ''} ({res.chance}%).", side_color)
        if res.armor_damage:
            self.add_log(f"{dfn.name}: {location} поглотил(а) {res.armor_damage} урона.", C.C_MUTED)
            if (dfn.head_armor if res.location=="head" else dfn.body_armor)==0:
                self.add_log(f"{dfn.name}: {location} разрушен(а)!", C.C_GOLD)
        if att.side == "player":
            self.stats["dealt"] += res.damage
            self.stats["armor_dealt"] += res.armor_damage
        else:
            self.stats["taken"] += res.damage
            self.stats["armor_taken"] += res.armor_damage
        if res.killed:
            self.emit("death", actor=dfn.uid, hex=list(stop_hex if stop_hex is not None else dfn.pos))
            if stop_hex is not None:
                dfn.pos = stop_hex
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
        else:
            morale.on_heavy_wound(self, dfn, res.damage)
        self.check_end()
        if not reaction:
            self._maybe_auto_end()

    def _maybe_auto_end(self):
        if self.phase == "player" and not self.auto_player and self.result is None:
            if all(u.acted for u in self.alive("player")):
                if self._pending_end:
                    return
                # Не оставляем хвост паузы после последнего автоматического бегства.
                self.clear_script()
                self._pending_end = True
                self.timer = max(self.timer, 0.45)
            elif self.selected is None or self.selected.acted or self.selected.fleeing or not self.selected.active:
                self.select_next_ready()

    def _finish_flee(self, unit: Unit) -> bool:
        """Панический ход расходует действие, а на своём краю боец уходит живым."""
        if not self._can_command(unit) or not unit.fleeing or unit.acted:
            return False
        unit.acted = unit.moved = True
        unit.defending = False
        if unit.pos[0] == morale.home_edge(unit):
            unit.escaped = True
            self.stats["fled_"+unit.side] += 1
            self.add_log(f"{unit.name} покидает поле боя живым.", C.C_GOLD)
            if self.selected is unit:
                self.selected = None
            self.check_end()
        else:
            self.add_log(f"{unit.name} отступает в панике.", C.C_MUTED)
        self._maybe_auto_end()
        return True

    # --- ходы ---------------------------------------------------------------
    def _begin_phase(self, side: str, delay: float):
        for unit in self.alive(side):
            unit.reset_turn()
        self.phase = side
        self.clear_script()
        self._pending_end = False
        self.timer = delay
        morale.on_phase_start(self, side)
        self.check_end()

    def end_player_phase(self) -> bool:
        if self.phase != "player" or self.result is not None or self.busy:
            return False
        self.selected = None
        self.add_log(f"— Раунд {self.round}: ход бандитов —", C.C_ENEMY)
        self._begin_phase("enemy", 0.25)
        return True

    def _end_enemy_phase(self):
        self.round += 1
        self.stats["rounds"] = self.round
        self.add_log(f"— Раунд {self.round}: ход братьев —", C.C_PLAYER)
        self._begin_phase("player", 0.15)
        if self.result is None:
            self.select_next_ready()

    def check_end(self):
        if self.result is not None:
            return
        players, enemies = self.alive("player"), self.alive("enemy")
        if not enemies:
            self.result = "win"
            self.end_reason = "escape" if self.stats["fled_enemy"] else "elimination"
        elif not players:
            self.result = "lose"
            self.end_reason = "escape" if self.stats["fled_player"] else "elimination"
        elif all(u.fleeing for u in players):
            self.result, self.end_reason = "lose", "rout"
        elif all(u.fleeing for u in enemies):
            self.result, self.end_reason = "win", "rout"
        if self.result:
            self.phase = "over"
            self.clear_script()
            self.timer = 0.0
            self._pending_end = False
            self.stats["rounds"] = self.round
            self.emit("win" if self.result == "win" else "lose")
            if self.end_reason != "elimination":
                msg = "Банда разбита, противник бежит." if self.result=="win" else "Отряд потерял боевой дух и отступает."
            else:
                msg = "Банда разбита. Тракт свободен." if self.result=="win" else "Отряд перебит."
            self.add_log(msg, C.C_GOLD if self.result=="win" else C.C_HP_BAD)

    # --- главный тик --------------------------------------------------------
    def update(self, dt: float):
        dt *= self.speed
        self.visual_time = (self.visual_time + dt) % 3600
        for e in self.effects:
            e.update(dt)
        self.effects = [e for e in self.effects if e.ttl > 0]
        for u in self.units:
            u.reaction_t = max(0.0, u.reaction_t - dt)
            if u.flash > 0:
                u.flash = max(0.0, u.flash - dt)
            if not u.alive and u.death_t < 1.0:
                u.death_t = min(1.0, u.death_t + dt / C.ANIM_DEATH)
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
                if self.pending_flee() is None:
                    self.end_player_phase()
            return
        if self.script:
            self._run_step()
            return

        side = self.phase
        # Паника выполняется до ручного ввода и перед обычными ИИ-актёрами.
        fleeing = self.pending_flee()
        if fleeing:
            self.queue_actor(fleeing)
            return
        if side == "player" and not self.auto_player:
            self._maybe_auto_end()
            return
        actor = next((u for u in self.alive(side) if not u.acted), None)
        if actor is None:
            if side == "enemy":
                self._end_enemy_phase()
            else:
                self.end_player_phase()
            return
        self.queue_actor(actor)

    def _run_step(self):
        kind, arg = self.script.pop(0)
        unit = self.script_actor
        if kind == "pause":
            self.timer = arg
            if not self.script:
                self.script_actor = None
            return
        if unit is None or not unit.active or unit.side != self.phase or unit.acted:
            self.clear_script()
            return
        if unit.fleeing and kind not in ("flee_move", "flee_finish"):
            self.queue_actor(unit)
            return
        if kind == "flee_move":
            if not self._move(unit, arg, fleeing=True):
                self._finish_flee(unit)
                self.clear_script()
        elif kind == "flee_finish":
            self._finish_flee(unit)
        elif kind == "move":
            if not self.do_move(unit, arg):
                self.queue_actor(unit)
        elif kind == "attack":
            if not self.do_attack(unit, arg):
                self.queue_actor(unit)
        elif kind == "defend":
            self.do_defend(unit)

    # --- ввод игрока --------------------------------------------------------
    def click_hex(self, h):
        if not self.player_turn or self.busy or h is None:
            return
        target = self.unit_at(h)
        sel = self.selected
        if target and target.side == "player":
            self.select(target)
            return
        if sel is None or not sel.active or sel.fleeing:
            return
        if target and target.side == "enemy":
            if not sel.can_act:
                self.pop_text(sel.pos, "уже походил", C.C_MUTED, 18)
            elif combat.in_range(sel, target, self):
                self.do_attack(sel, target)
            else:
                blocked = distance(sel.pos, target.pos) <= combat.attack_range(sel, self) and not self.map.has_line_of_sight(sel.pos, target.pos)
                self.pop_text(h, "скала мешает" if blocked else "не достать", C.C_MUTED, 18)
            return
        if sel.can_move:
            reach = self.reachable_for(sel)
            if h in reach and h != sel.pos:
                path = self.find_path(sel, h)
                if path and self.unit_at(path[-1]) is None:
                    self.do_move(sel, path)
            elif h != sel.pos:
                self.pop_text(h, "не дойти", C.C_MUTED, 18)
        elif h != sel.pos:
            self.pop_text(sel.pos, "уже переместился", C.C_MUTED, 18)

