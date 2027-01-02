"""Versioned NDJSON adapter for the Godot 3D frontend.

The authoritative Battle is unchanged. No Pygame, network listener, shell,
serialization of Python objects, or arbitrary code execution is needed.
"""
from __future__ import annotations

import json
import math
import sys
from dataclasses import asdict, replace

import combat
import config as C
import morale
from game import Battle, AttackAnim, MoveAnim
from appearance import SKIN, HAIR_COLOR, FIELDS, Equipment, label, options
from units import Unit, TYPES
from workshop import Workshop
from hexmap import TERRAINS

PROTOCOL = 1
DT = 0.075


def wire_int(value):
    # Godot JSON represents numbers as doubles. Accept only integral finite
    # values, never booleans, strings, fractions or non-finite numbers.
    if type(value) is int:
        return value
    if type(value) is float and math.isfinite(value) and value.is_integer():
        return int(value)
    return None


class Session:
    def __init__(self):
        self.battle: Battle | None = None
        self.custom_looks = {}
        self.workshop: Workshop | None = None
        self.events = []
        self.fx = []
        self.event_seq = 0

    def on_event(self, name, **metadata):
        self.events.append(name)
        if "hex" in metadata:
            self.event_seq += 1
            self.fx.append({"seq": self.event_seq, "kind": name, **metadata})

    def unit_data(self, u):
        return {
                "uid": u.uid, "role": u.type.key, "class_name": u.type.name,
                "name": u.name, "side": u.side, "hex": list(u.pos),
                "hp": u.hp, "max_hp": u.max_hp, "alive": u.alive, "active": u.active,
                "escaped": u.escaped, "moved": u.moved, "acted": u.acted,
                "defending": u.defending, "morale": u.morale, "mood": morale.label(u.morale),
                "leader": u.leader, "resolve": u.type.resolve, "fleeing": u.fleeing,
                "armor": u.body_armor, "armor_max": u.loadout.body,
                "helmet": u.head_armor, "helmet_max": u.loadout.head,
                "move": u.loadout.move, "hit": u.loadout.hit, "defense": u.loadout.defense,
                "damage": list(u.loadout.damage), "reach": combat.attack_range(u, self.battle) if self.battle and u in self.battle.units else u.loadout.reach,
                "pierce": u.loadout.pierce, "weight": u.loadout.weight,
                "look": asdict(u.look), "skin_rgb": list(SKIN[u.look.appearance.skin][1]),
                "hair_rgb": list(HAIR_COLOR[u.look.appearance.hair_color][1]),
                "flash": u.flash, "death_t": u.death_t, "reaction_t": u.reaction_t,
                "facing": u.facing,
        }

    def workshop_data(self):
        w = self.workshop
        slot = w.slot
        current = w.current.get(slot.key)
        preview = Unit(slot.uid, TYPES[slot.role], slot.side, (0, 0), slot.name, look=w.look)
        if current is not None:
            preview.hp = current.hp
            preview.body_armor = current.body_armor
            preview.head_armor = current.head_armor
        return {
            "locked": w.locked, "selected": w.selected,
            "slots": [asdict(s) for s in w.slots],
            "unit": self.unit_data(preview),
            "fields": [
                {"key": k, "name": name, "value": w.look.value(k),
                 "editable": not (w.locked and k in Equipment.__dataclass_fields__),
                 "choices": [{"key": v, "label": label(k, v)} for v in options(k, slot.role)]}
                for k, name, _ in FIELDS
            ],
            "edited": len(w.edited),
        }

    def workshop_command(self, op, request):
        if op == "workshop_open":
            if self.workshop is None:
                seed = wire_int(request.get("seed", 42))
                if seed is None or not 0 <= seed < 2**31:
                    raise ValueError("Некорректный seed")
                b = self.battle if not request.get("next_battle", False) else None
                self.workshop = Workshop(b.seed if b else seed, self.custom_looks, b.units if b else None)
        w = self.workshop
        if w is None:
            raise ValueError("Сначала откройте редактор")
        message = ""
        if op == "workshop_select":
            index = wire_int(request.get("index"))
            if index is not None and 0 <= index < len(w.slots):
                w.selected = index
            else:
                message = "Боец не найден"
        elif op == "workshop_set":
            field, value = request.get("field"), request.get("value")
            if field not in [k for k, _, _ in FIELDS] or value not in options(field, w.slot.role):
                message = "Недопустимый вариант"
            elif w.locked and field in Equipment.__dataclass_fields__:
                message = "Экипировка заблокирована до нового боя"
            else:
                w.set_look(w.look.with_value(field, value, w.slot.role))
        elif op == "workshop_randomize":
            w.randomize()
        elif op == "workshop_reset":
            w.reset()
        elif op in ("workshop_apply", "workshop_cancel"):
            if op == "workshop_apply":
                for key, look in w.edited.items():
                    if w.locked:
                        w.current[key].set_cosmetic(look)
                        if key in self.custom_looks:
                            look = replace(look, equipment=self.custom_looks[key].equipment)
                    self.custom_looks[key] = look
            self.workshop = None
            return {"ok": True, "workshop": None, "state": self.snapshot() if self.battle else None}
        elif op != "workshop_open":
            raise ValueError("Неизвестная команда редактора")
        return {"ok": not message, "message": message, "workshop": self.workshop_data()}


    def snapshot(self) -> dict:
        b = self.battle
        assert b is not None
        units = [self.unit_data(u) for u in b.units]
        animation = None
        if isinstance(b.anim, MoveAnim):
            a = b.anim
            animation = {"kind":"move", "uid":a.unit.uid, "from":list(a.path[a.idx-1]),
                         "to":list(a.path[a.idx]), "progress":max(0., min(1., a.t))}
        elif isinstance(b.anim, AttackAnim):
            a = b.anim
            animation = {"kind":"attack", "uid":a.att.uid, "target":a.dfn.uid,
                         "progress":max(0.,min(1.,a.t)), "projectile":a.projectile}
        selected = b.selected
        ready = b.player_turn and not b.busy and b.result is None
        reach, targets = [], []
        if ready and selected is not None and selected.active:
            costs, prev = b.map.movement_field(selected.pos, selected.loadout.move,
                                               b.pass_blocked(selected), b.enemy_zoc_hexes(selected.side))
            if selected.can_move:
                blocked = b.end_blocked(selected)
                for h,cost in costs.items():
                    if h == selected.pos or h in blocked:
                        continue
                    path=[h]
                    while path[-1] != selected.pos:
                        path.append(prev[path[-1]])
                    reach.append({"hex":list(h),"cost":cost,"path":list(reversed(path))})
            for e in b.targets_for(selected):
                lo,hi=combat.damage_preview(selected,e)
                targets.append({"uid":e.uid, "chance":combat.hit_chance(selected,e,b),
                                "damage":[lo,hi], "hex":list(e.pos)})
        return {
            "protocol":PROTOCOL, "seed":b.seed, "round":b.round, "phase":b.phase,
            "result":b.result, "end_reason":b.end_reason, "auto":b.auto_player,
            "busy":b.busy, "ready":ready,
            "needs_tick":b.anim is not None or (b.result is None and (b.busy or b.phase=="enemy" or b.auto_player)),
            "selected":selected.uid if selected is not None else -1,
            "map":[{"hex":list(h),"terrain":kind} for h,kind in sorted(b.map.terrain.items())],
            "size":[C.MAP_COLS,C.MAP_ROWS], "units":units, "reachable":reach, "targets":targets,
            "animation":animation, "stats":b.stats.copy(),
            "log":[t for t,_ in b.log[-7:]], "events": self.events.copy(),
            "fx": self.fx.copy(),
            "terrain_rules": {
                k: {"name": t.name, "cost": t.move_cost, "defense": t.def_bonus,
                    "attack": t.atk_bonus, "passable": t.passable,
                    "blocks_sight": t.blocks_sight}
                for k, t in TERRAINS.items()
            },
        }

    def command(self, request: dict) -> dict:
        if not isinstance(request, dict) or request.get("protocol") != PROTOCOL:
            raise ValueError("Неподдерживаемая версия протокола")
        op = request.get("op")
        self.events = []
        self.fx = []
        if isinstance(op, str) and op.startswith("workshop_"):
            return self.workshop_command(op, request)
        if self.workshop is not None:
            return {"ok": False, "message": "Сначала закройте редактор", "workshop": self.workshop_data()}
        if op == "new":
            seed = wire_int(request.get("seed", 42))
            if seed is None or not 0 <= seed < 2**31:
                raise ValueError("Некорректный seed")
            self.battle = Battle(seed=seed, auto_player=bool(request.get("auto",False)), looks=self.custom_looks)
            self.battle.on_event = self.on_event
            return {"ok":True,"state":self.snapshot()}
        if self.battle is None:
            raise ValueError("Сначала создайте бой")
        b=self.battle
        ok=False
        if op == "tick":
            b.update(DT)
            ok=True
        elif op == "select":
            u=next((u for u in b.units if u.uid==request.get("uid")),None)
            if u is not None and b.player_turn and not b.busy and u.side=="player" and u.active and not u.fleeing:
                b.select(u); ok=True
        elif op == "move":
            u=b.selected
            h=request.get("hex")
            if isinstance(h,list) and len(h)==2 and all(wire_int(v) is not None for v in h) and u and b.player_turn and not b.busy:
                h=tuple(wire_int(v) for v in h)
                if h in b.reachable_for(u) and h!=u.pos:
                    ok=b.do_move(u,b.find_path(u,h))
        elif op == "attack":
            e=next((e for e in b.units if e.uid==request.get("uid")),None)
            if e is not None and b.selected and b.player_turn and not b.busy:
                ok=b.do_attack(b.selected,e)
        elif op == "defend":
            if b.selected and b.player_turn and not b.busy:
                ok=b.do_defend(b.selected)
        elif op == "end_turn":
            if b.player_turn:
                ok=b.end_player_phase()
        elif op == "next":
            if b.player_turn and not b.busy and b.result is None:
                b.select_next_ready(); ok=True
        elif op == "auto":
            if b.result is None and b.anim is None:
                b.auto_player=not b.auto_player
                b.clear_script()
                b._pending_end=False
                if b.player_turn:
                    b.select_next_ready()
                ok=True
        elif op == "state":
            ok=True
        else:
            raise ValueError("Неизвестная команда")
        return {"ok":ok,"state":self.snapshot()}


def main():
    # UTF-8 independent of Windows console encoding; stdout is protocol only.
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    session=Session()
    for line in sys.stdin:
        request=None
        try:
            request=json.loads(line)
            if isinstance(request,dict) and request.get("op")=="quit" and request.get("protocol")==PROTOCOL:
                break
            result=session.command(request)
        except (ValueError,TypeError,KeyError,OverflowError) as exc:
            result={"ok":False,"error":str(exc)}
        result["id"]=request.get("id") if isinstance(request,dict) else None
        print(json.dumps(result,ensure_ascii=False,separators=(",",":")),flush=True)


if __name__=="__main__":
    main()
