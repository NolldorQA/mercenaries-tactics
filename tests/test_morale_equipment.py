from dataclasses import replace

import pytest

import combat
import morale
import config as C
from appearance import ARMOR, HELMET, SHIELD, WEAPON, DEFAULT_GEAR, FIELDS, default_look
from equipment_rules import BODY_ARMOR, HELMETS, SHIELDS, WEAPONS, split_damage, stats_for
from game import Battle
from hexmap import HexMap
from units import TYPES, Unit
from workshop import Workshop


def fighter(role, uid, side, pos, **gear):
    look = default_look(uid, role, 42)
    for field, value in gear.items():
        look = look.with_value(field, value, role)
    return Unit(uid, TYPES[role], side, pos, role, look=look)


def scenario(*units):
    b = Battle(seed=42, speed=500)
    b.units = list(units)
    b.map = HexMap({h:"plain" for h in b.map.all_hexes()})
    b.timer = 0
    b.selected = next((u for u in units if u.side=="player"), None)
    return b


def rolls(*values):
    class RNG:
        def randint(self, lo, hi):
            value = next(it)
            assert lo <= value <= hi
            return value
    it = iter(values)
    return RNG()


def test_catalogs_cover_all_visual_items_and_preserve_class_baselines():
    assert set(WEAPONS) == set(WEAPON)
    assert set(BODY_ARMOR) == set(ARMOR)
    assert set(HELMETS) == set(HELMET)
    assert set(SHIELDS) == set(SHIELD)
    for key, t in TYPES.items():
        s = stats_for(t, DEFAULT_GEAR[key])
        assert (s.hit, s.defense, s.damage, s.move, s.reach, s.guard) == (
            t.hit,t.defense,t.dmg,t.move,t.rng,t.defend_bonus)


def test_equipment_changes_stats_and_legal_range():
    light = fighter("recruit",0,"player",(2,4),armor="cloth",helmet="none",shield="none",weapon="dagger")
    heavy = fighter("recruit",1,"player",(2,4),armor="plate",helmet="closed",shield="kite",weapon="spear")
    target = fighter("bandit",100,"enemy",(4,4))
    b = scenario(heavy,target)
    assert heavy.loadout.move < light.loadout.move
    assert heavy.body_armor==30 and heavy.head_armor==20
    assert heavy.loadout.defense > light.loadout.defense
    assert heavy.loadout.guard > light.loadout.guard
    assert combat.in_range(heavy,target,b) and not combat.in_range(light,target,b)
    b.map.terrain[(3,4)]="rock"
    assert not b.can_attack(heavy,target)
    b.map.terrain[(3,4)]="plain"
    b.map.terrain[heavy.pos]="hill"
    assert combat.attack_range(heavy,b)==2
    bow = fighter("archer",2,"player",(2,4))
    crossbow = fighter("archer",3,"player",(2,4),weapon="crossbow")
    assert combat.attack_range(bow,b)==4 and combat.attack_range(crossbow,b)==5
    assert crossbow.loadout.pierce > bow.loadout.pierce
    with pytest.raises(ValueError):
        fighter("archer",4,"player",(1,4),shield="round")


@pytest.mark.parametrize(("raw","pierce","pool","expected"), [
    (0,0,50,(0,0)), (20,25,100,(5,15)), (20,25,3,(17,3)),
    (21,25,100,(6,15)), (5,0,10,(1,4)), (8,100,50,(8,0))])
def test_damage_split(raw,pierce,pool,expected):
    assert split_damage(raw,pierce,pool)==expected


def test_separate_armor_crit_break_and_miss():
    att = fighter("recruit",0,"player",(2,4))
    target = fighter("chief",100,"enemy",(3,4),armor="plate",helmet="leather")
    b = scenario(att,target)
    old_hp=target.hp
    body=combat.resolve(att,target,b,rolls(10,20,80))
    assert body.location=="body" and not body.crit
    assert (body.damage,body.armor_damage)==(5,15)
    assert (target.body_armor,target.head_armor)==(15,6)
    head=combat.resolve(att,target,b,rolls(1,20))
    assert head.crit and head.location=="head" and head.raw_damage==30
    assert (head.damage,head.armor_damage)==(24,6)
    assert target.hp==old_hp-29 and target.body_armor==15 and target.head_armor==0
    assert combat.damage_preview(att,target)==(4,22)
    before=(target.hp,target.body_armor,target.head_armor)
    miss=combat.resolve(att,target,b,rolls(100))
    assert not miss.hit and before==(target.hp,target.body_armor,target.head_armor)
    target.hp=1
    killed=combat.resolve(att,target,b,rolls(1,14))
    assert killed.killed and killed.damage==1 and not target.alive and att.kills==1


def test_morale_modifiers_and_leader_check():
    att=fighter("recruit",0,"player",(2,4))
    leader=fighter("veteran",1,"player",(1,4))
    target=fighter("bandit",100,"enemy",(3,4))
    b=scenario(att,leader,target)
    base=combat.hit_chance(att,target,b)
    morale.shift(b,att,-1)
    assert combat.hit_chance(att,target,b)==base-10
    morale.shift(b,target,-1)
    assert combat.hit_chance(att,target,b)==base-5
    assert morale._has_steady_leader_near(att,b)
    morale.shift(b,leader,-1)
    assert not morale._has_steady_leader_near(att,b)
    # Стойкость новобранца 42: без лидера окружение (-10) не выдержит 40.
    assert not morale._roll_check(att,-10,rolls(40))
    assert morale._roll_check(att,-10+C.MORALE_LEADER_BONUS,rolls(40))


def test_death_radius_and_global_leader_loss(monkeypatch):
    victim=fighter("recruit",0,"player",(2,4))
    near=fighter("recruit",1,"player",(3,4))
    far=fighter("recruit",2,"player",(10,4))
    leader=fighter("veteran",3,"player",(1,4))
    enemy=fighter("bandit",100,"enemy",(12,4))
    b=scenario(victim,near,far,leader,enemy)
    monkeypatch.setattr(b.morale_rng,"randint",lambda lo,hi:100)
    victim.take_damage(victim.hp)
    morale.on_ally_killed(b,victim)
    assert near.morale==-1 and far.morale==0
    leader.take_damage(leader.hp)
    morale.on_ally_killed(b,leader)
    assert near.morale==-2 and far.morale==-1


def test_heavy_wound_and_rally(monkeypatch):
    victim=fighter("recruit",0,"player",(2,4))
    near=fighter("recruit",1,"player",(3,4))
    far=fighter("recruit",2,"player",(10,4))
    enemy=fighter("bandit",100,"enemy",(12,4))
    b=scenario(victim,near,far,enemy)
    monkeypatch.setattr(b.morale_rng,"randint",lambda lo,hi:100)
    morale.on_heavy_wound(b,victim,13)
    assert victim.morale==near.morale==0
    morale.on_heavy_wound(b,victim,14)
    assert victim.morale==near.morale==-1 and far.morale==0
    monkeypatch.setattr(b.morale_rng,"randint",lambda lo,hi:1)
    morale.on_enemy_killed(b,victim)
    assert victim.morale==near.morale==0
    morale.shift(b,near,-3)
    morale.on_phase_start(b,"player")
    assert near.morale==-2 and near.can_act


def test_panic_blocks_commands_and_control_then_escapes_alive():
    panic=fighter("recruit",0,"player",(1,4))
    ally=fighter("recruit",1,"player",(2,7))
    enemy=fighter("bandit",100,"enemy",(12,4))
    b=scenario(panic,ally,enemy)
    assert b.zoc_holders_at((1,3),"enemy")==[panic]
    morale.shift(b,panic,-3)
    assert not b.zoc_holders_at((1,3),"enemy")
    assert not b.do_move(panic,[(1,4),(0,4)])
    assert not b.do_defend(panic) and not b.do_attack(panic,enemy)
    assert b.busy and not b.end_player_phase()
    for _ in range(100):
        b.update(.05)
        if panic.escaped and not b.busy:
            break
    assert panic.alive and panic.escaped and not panic.active
    assert b.stats["fled_player"]==1 and b.stats["losses"]==0
    assert b.unit_at(panic.pos) is None and not b.busy
    assert b.selected is ally and b.result is None


def test_full_rout_without_kills():
    ally=fighter("recruit",0,"player",(1,4))
    target=fighter("bandit",100,"enemy",(10,4))
    b=scenario(ally,target)
    morale.shift(b,target,-3)
    b.check_end()
    assert b.result=="win" and b.end_reason=="rout"
    assert target.alive and b.stats["kills"]==0


def test_workshop_gear_applies_only_to_new_battle():
    pre=Workshop(42,{})
    pre.set_look(pre.look.with_value("armor","plate",pre.slot.role).with_value("weapon","spear",pre.slot.role))
    b=Battle(seed=42,looks=pre.edited)
    u=b.units[0]
    assert u.look.equipment==pre.look.equipment and u.body_armor==30 and u.loadout.reach==2
    u.body_armor=4
    paused=Workshop(42,pre.edited,b.units)
    paused.field=next(i for i,f in enumerate(FIELDS) if f[0]=="armor")
    paused.adjust(1)
    assert not paused.edited
    paused.randomize(); paused.reset()
    u.set_cosmetic(paused.edited[paused.slot.key])
    assert u.body_armor==4 and u.look.equipment==pre.look.equipment
    with pytest.raises(ValueError):
        u.set_cosmetic(u.look.with_value("armor","cloth",u.type.key))
