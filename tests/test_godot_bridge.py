import json
import subprocess
import sys
from pathlib import Path

import pytest

from game import Battle
from godot_bridge import Session, PROTOCOL


def cmd(session, op, **kwargs):
    return session.command({"protocol": PROTOCOL, "op": op, **kwargs})


def until_ready(s):
    for _ in range(3000):
        state = cmd(s, "state")["state"]
        if state["ready"] or state["result"]:
            return state
        cmd(s, "tick")
    pytest.fail("bridge did not return control")


def test_bridge_matches_authoritative_battle():
    s = Session()
    state = cmd(s, "new", seed=42)["state"]
    reference = Battle(seed=42)
    assert state["map"] == [{"hex": list(h), "terrain": kind} for h, kind in sorted(reference.map.terrain.items())]
    assert state["units"][0]["armor"] == reference.units[0].body_armor
    assert state["units"][0]["look"]["equipment"]["weapon"] == reference.units[0].look.equipment.weapon
    state = until_ready(s)
    unit=s.battle.selected
    assert {tuple(h["hex"]): h["cost"] for h in state["reachable"]} == {
        h:c for h,c in s.battle.reachable_for(unit).items() if h!=unit.pos}
    goal=state["reachable"][0]["hex"]
    assert cmd(s, "move", hex=goal)["ok"]
    assert not cmd(s, "defend")["ok"]  # animation lock is authoritative
    state=until_ready(s)
    assert next(u for u in state["units"] if u["uid"]==unit.uid)["hex"]==goal
    assert cmd(s,"defend")["ok"]
    assert cmd(s,"end_turn")["ok"]
    state=until_ready(s)
    assert state["round"] == 2 or state["result"] is not None


def test_protocol_rejects_illegal_and_foreign_commands():
    s=Session()
    cmd(s,"new",seed=42)
    before=until_ready(s)
    assert not cmd(s,"move",hex=[-100,9])["ok"]
    assert not cmd(s,"select",uid=100)["ok"]
    assert not cmd(s,"attack",uid=1)["ok"]
    assert not cmd(s,"move",hex=["3","4"])["ok"]
    assert not cmd(s,"move",hex=[1.25,4.0])["ok"]
    assert cmd(s,"state")["state"] == before
    with pytest.raises(ValueError):
        s.command({"protocol":999,"op":"new"})
    with pytest.raises(ValueError):
        cmd(s,"new",seed=-1)
    with pytest.raises(ValueError):
        cmd(s,"arbitrary")


def test_ndjson_transport_utf8_and_exit():
    path=Path(__file__).resolve().parents[1]/"godot_bridge.py"
    requests=[{"protocol":1,"id":1,"op":"new","seed":42},
              {"protocol":1,"id":2,"op":"tick"},
              {"protocol":1,"id":3,"op":"quit"}]
    process=subprocess.run([sys.executable,"-u",str(path)],input="\n".join(map(json.dumps,requests))+"\n",
                           encoding="utf-8",capture_output=True,timeout=10)
    assert process.returncode==0,process.stderr
    replies=[json.loads(line) for line in process.stdout.splitlines()]
    assert [r["id"] for r in replies]==[1,2]
    assert replies[0]["state"]["units"][0]["class_name"]=="Ветеран"
    assert len(replies[0]["state"]["map"])==165


def test_bridge_attack_and_morale_armor_state():
    s=Session()
    cmd(s,"new",seed=42)
    b=s.battle
    p=b.units[0]
    e=b.units[5]
    p.pos=(6,4)
    e.pos=(7,4)
    b.selected=p
    b.timer=0
    b.rng.randint=lambda lo,hi:lo
    before=s.snapshot()
    assert any(t["uid"]==e.uid for t in before["targets"])
    assert cmd(s,"attack",uid=e.uid)["ok"]
    state=until_ready(s)
    changed=next(u for u in state["units"] if u["uid"]==e.uid)
    assert changed["hp"]<e.max_hp
    assert changed["helmet"]<changed["helmet_max"]
    assert state["stats"]["dealt"]==e.max_hp-e.hp
    assert state["stats"]["armor_dealt"]>0


def test_integral_json_doubles_are_valid_coordinates():
    s=Session()
    cmd(s,"new",seed=42.0)
    state=until_ready(s)
    goal=state["reachable"][0]["hex"]
    assert cmd(s,"move",hex=[float(v) for v in goal])["ok"]
    state=until_ready(s)
    assert next(u for u in state["units"] if u["uid"]==state["selected"])["hex"]==goal
