import random

import pytest

import ai
import combat
import config as C
from game import Battle, MoveAnim, AttackAnim
from hexmap import HexMap, neighbors
from units import Unit, TYPES


@pytest.fixture
def battle():
    b=Battle(seed=42)
    b.map=HexMap({h:"plain" for h in b.map.all_hexes()})
    p,ally,archer=b.alive("player")[:3]
    e,other=b.alive("enemy")[:2]
    p.pos,ally.pos,archer.pos=(2,4),(3,4),(2,6)
    e.pos,other.pos=(4,4),(12,8)
    b.units=[p,ally,archer,e,other]
    b.timer=0
    b.selected=p
    return b,p,ally,archer,e,other


def test_rock_blocks_los_hill_improves_range_and_ai(battle):
    b,p,ally,archer,e,other=battle
    archer.pos=(2,6); e.pos=(6,6)
    assert combat.attack_range(archer,b)==3
    assert not combat.in_range(archer,e,b)
    b.map.terrain[archer.pos]="hill"
    assert combat.attack_range(archer,b)==4
    assert b.can_attack(archer,e)
    b.map.terrain[(4,6)]="rock"
    assert not b.map.has_line_of_sight(archer.pos,e.pos)
    assert not b.map.has_line_of_sight(e.pos,archer.pos)
    assert not b.can_attack(archer,e)
    assert e not in b.targets_for(archer)
    archer.moved=True
    assert ai.plan(archer,b)==[("defend",None)]
    b.map.terrain[(4,6)]="plain"
    assert b.can_attack(archer,e)
    assert ai.plan(archer,b)==[("attack",e)]


def test_los_symmetric_on_random_map():
    m=HexMap.generate(random.Random(123))
    for a in m.all_hexes()[::3]:
        for b in m.all_hexes()[::5]:
            assert m.has_line_of_sight(a,b)==m.has_line_of_sight(b,a)


def test_zoc_cost_validator_and_ranged_no_control(battle):
    b,p,ally,archer,e,other=battle
    e.pos=(3,3)
    assert b.enemy_zoc_hexes("player")==set(neighbors(e.pos))|set(neighbors(other.pos))
    p.pos=(3,4); ally.pos=(0,0)
    assert b.reachable_for(p)[(2,4)]==2
    assert b.map.step_cost(p.pos,(2,4),b.enemy_zoc_hexes("player"))==2
    # Four ordinary steps, the first one is an expensive exit.
    assert not b.can_move_path(p,[(3,4),(2,4),(1,4),(0,4),(0,5)])
    b.units[b.units.index(e)]=Unit(e.uid,TYPES["poacher"],e.side,e.pos,e.name)
    assert p.pos not in b.enemy_zoc_hexes("player")


def test_interception_through_ally_stops_at_free_hex(battle,monkeypatch):
    b,p,ally,archer,e,other=battle
    monkeypatch.setattr(b.rng,"randint",lambda lo,hi:lo)
    hp=p.hp
    assert b.do_move(p,[(2,4),(3,4),(2,3)])
    b.update(1)
    assert b.anim is None and p.alive and p.hp<hp
    assert p.pos==(2,4) and p.moved and not p.acted
    assert e.reaction_t>0 and not e.acted and not e.moved
    assert b.stats["taken"]==hp-p.hp
    assert len({u.pos for u in b.units if u.alive})==len([u for u in b.units if u.alive])


def test_missed_intercept_only_one_roll_per_step(battle,monkeypatch):
    b,p,ally,archer,e,other=battle
    calls=[]
    def miss(lo,hi):
        calls.append((lo,hi))
        return 100
    monkeypatch.setattr(b.rng,"randint",miss)
    p.pos=(3,4); ally.pos=(0,0)
    assert b.do_move(p,[(3,4),(2,4)])
    for _ in range(30):
        b.update(.01)
    assert p.pos==(2,4) and p.hp==p.max_hp
    assert calls==[(1,100)]


def test_killed_ai_actor_does_not_transfer_script(battle,monkeypatch):
    b,p,ally,archer,e,other=battle
    b.auto_player=True
    p.pos=(3,4); ally.pos=(0,0); p.hp=1
    monkeypatch.setattr(b.rng,"randint",lambda lo,hi:lo)
    b.script_actor=p
    b.script=[("move",[(3,4),(2,4)]),("attack",e),("pause",.1)]
    b._run_step()
    b.update(1)
    assert not p.alive and not b.script
    assert not ally.acted and not ally.moved
    assert b.stats["losses"]==1


def test_animation_states_from_game(battle):
    from fighter_anim import frame_for,FRAME_COUNT
    b,p,ally,archer,e,other=battle
    assert frame_for(p,b)[0]=="idle"
    assert b.do_move(p,[(2,4),(1,4)])
    assert frame_for(p,b)[0]=="run"
    b.update(.2)
    p.defending=True
    assert frame_for(p,b)[0]=="guard"
    p.flash=.2
    assert frame_for(p,b)[0]=="hurt"
    b.anim=AttackAnim(archer,e,.6,projectile=True,t=.4)
    assert frame_for(archer,b)[0]=="ranged"
    b.anim=AttackAnim(p,e,.45,t=.4)
    assert frame_for(p,b)[0]=="melee"
    p.take_damage(p.hp)
    assert frame_for(p,b)[0]=="death"
    p.death_t=1
    assert frame_for(p,b)==("death",FRAME_COUNT["death"]-1)


def test_all_roles_have_continuous_distinct_animation_frames():
    import pygame
    from appearance import default_look
    from fighter_anim import FRAME_COUNT
    from model_render import animated_sprite,animation_rect
    for role in TYPES:
        look=default_look(1,role,42)
        for state,count in FRAME_COUNT.items():
            frames=[animated_sprite(look,C.C_PLAYER,73,False,state,f) for f in range(count)]
            assert len({pygame.image.tostring(img,"RGBA") for img in frames})>=3
            assert all(img.get_bounding_rect().width>10 for img in frames)
            assert all(img.get_bounding_rect().left>0 and img.get_bounding_rect().right<img.get_width()
                       and img.get_bounding_rect().top>0 and img.get_bounding_rect().bottom<img.get_height() for img in frames)
            img=frames[0]
            assert animated_sprite(look,C.C_PLAYER,73,False,state,0) is img
            assert animation_rect(img,73,200,300)==animation_rect(frames[-1],73,200,300)
    # Даже пользовательская экипировка меняется вместе с анимированной рукой.
    look=default_look(0,"veteran")
    a=animated_sprite(look,C.C_PLAYER,73,False,"melee",4)
    b=animated_sprite(look.with_value("weapon","sword","veteran"),C.C_PLAYER,73,False,"melee",4)
    assert pygame.image.tostring(a,"RGBA")!=pygame.image.tostring(b,"RGBA")


def test_terrain_cache_and_center_alignment(battle,monkeypatch):
    import pygame
    import render
    monkeypatch.setenv("SDL_VIDEODRIVER","dummy")
    pygame.display.init();pygame.font.init()
    try:
        screen=pygame.display.set_mode((C.WINDOW_W,C.WINDOW_H))
        r=render.Renderer(screen);b,*_=battle
        b.timer=.1
        r.draw(b,None)
        img=r._terrain_surface
        from hexmap import center
        x,y=map(round,center((7,5)))
        assert r.canvas.get_at((x,y))==img.get_at((x,y))
        r.draw(b,None)
        assert r._terrain_surface is img
        b.map.terrain[(7,5)]="rock"
        r.draw(b,None)
        assert r._terrain_surface is not img
    finally:
        pygame.quit()


def test_render_live_melee_projectile_and_fallen_unit(battle,monkeypatch):
    import pygame
    from render import Renderer
    from fighter_anim import frame_for
    b,p,ally,archer,e,other=battle
    monkeypatch.setenv("SDL_VIDEODRIVER","dummy")
    monkeypatch.setattr(b.rng,"randint",lambda lo,hi:lo)
    pygame.display.init();pygame.font.init()
    try:
        screen=pygame.display.set_mode((C.WINDOW_W,C.WINDOW_H))
        renderer=Renderer(screen)
        e.pos=(2,3); e.hp=1
        assert b.do_attack(p,e)
        b.update(C.ANIM_ATTACK*.48)
        assert not e.alive and frame_for(e,b)[0]=="death" and frame_for(p,b)[0]=="melee"
        renderer.draw(b,e.pos)
        b.update(C.ANIM_ATTACK)
        assert b.anim is None and e.death_t>0
        other.pos=(5,6)
        assert b.do_attack(archer,other)
        b.update(C.ANIM_ATTACK*.40)
        assert b.anim.projectile and frame_for(archer,b)[0]=="ranged"
        renderer.draw(b,other.pos)
        assert screen.get_width()==C.WINDOW_W
    finally:
        pygame.quit()
