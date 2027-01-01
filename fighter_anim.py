"""Дискретные кадры скелетной позы для модульной 2,5D геометрии.

Визуальные таймеры не влияют на броски, правила или RNG боя.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import config as C

FRAME_COUNT = {"idle": 8, "run": 8, "melee": 9, "ranged": 9, "guard": 6, "hurt": 6, "death": 9}


@dataclass(frozen=True)
class Pose:
    bob: float = 0
    lean: float = 0
    left_arm: float = 0
    right_arm: float = 0
    wrist: float = 0
    left_leg: float = 0
    right_leg: float = 0
    left_lift: float = 0
    right_lift: float = 0
    fall: float = 0


def pose_for(state: str, frame: int, weapon: str = "sword") -> Pose:
    count = FRAME_COUNT[state]
    t = frame / (count - 1)
    wave = math.sin(2 * math.pi * frame / count)
    if state == "idle":
        return Pose(bob=-2.5 * (1 + wave), lean=wave * 1.2,
                    left_arm=wave * 2, right_arm=-wave * 2)
    if state == "run":
        return Pose(bob=-8 * abs(wave), lean=7,
                    left_arm=wave * 18, right_arm=-wave * 18,
                    wrist=wave * 12, left_leg=wave * 23, right_leg=-wave * 23,
                    left_lift=max(0, -wave)*13, right_lift=max(0, wave)*13)
    if state in ("melee", "ranged"):
        # Поза достигает пика примерно в момент нанесения урона; затем возврат.
        wind = max(0.0, 1 - abs(t - .25) / .25)
        impact = .625 if state == "ranged" else .5
        swing = max(0.0, 1 - abs(t - impact) / (.375 if state == "ranged" else .5))
        if state == "ranged":
            return Pose(bob=-2*swing, lean=3*swing, left_arm=-38*swing,
                        right_arm=-40*swing, wrist=30*swing, right_leg=8*swing)
        if weapon == "spear":
            return Pose(bob=5*swing, lean=10*swing, left_arm=-12*swing,
                        right_arm=15*wind-38*swing, wrist=88*swing, right_leg=13*swing)
        return Pose(bob=3*swing, lean=11*swing-3*wind, left_arm=-15*swing,
                    right_arm=24*wind-52*swing, wrist=-26*wind+104*swing,
                    left_leg=-9*swing, right_leg=15*swing)
    if state == "guard":
        return Pose(bob=5+wave, lean=-2, left_arm=-34+wave*2, right_arm=12, left_leg=-7, right_leg=8)
    if state == "hurt":
        recoil = math.sin(math.pi*t)
        return Pose(bob=6*recoil, lean=-12*recoil, right_arm=22*recoil,
                    left_arm=15*recoil, left_leg=-8*recoil)
    return Pose(fall=t*t*(3-2*t), left_arm=20*t, right_arm=-24*t,
                left_leg=-12*t, right_leg=12*t)


def frame_for(unit, battle) -> tuple[str, int]:
    anim = battle.anim
    if not unit.alive:
        state, progress = "death", unit.death_t
    elif getattr(anim, "att", None) is unit:
        state, progress = ("ranged" if anim.projectile else "melee"), anim.t
    elif getattr(anim, "unit", None) is unit:
        # Две фазы шага по пути; не зависит от абсолютного системного времени.
        return "run", int((anim.idx - 1 + anim.t) * 4) % FRAME_COUNT["run"]
    elif unit.reaction_t > 0:
        state, progress = "melee", 1 - unit.reaction_t / C.ANIM_ATTACK
    elif unit.flash > 0:
        state, progress = "hurt", 1 - unit.flash / .35
    elif unit.defending:
        return "guard", int(battle.visual_time * 5 + unit.uid) % FRAME_COUNT["guard"]
    else:
        return "idle", int(battle.visual_time * 6 + unit.uid * 3) % FRAME_COUNT["idle"]
    return state, min(FRAME_COUNT[state]-1, max(0, round(progress * (FRAME_COUNT[state]-1))))
