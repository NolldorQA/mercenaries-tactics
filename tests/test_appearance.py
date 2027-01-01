import random
import subprocess
import sys
from pathlib import Path

import pytest

from appearance import FIELDS, default_look, options, random_look
from game import Battle
from menu import ITEMS
from units import TYPES
from workshop import Workshop


def test_appearance_is_deterministic_and_role_compatible():
    for role in TYPES:
        look = default_look(3, role, 42)
        assert look == default_look(3, role, 42)
        for candidate in [look, random_look(role, random.Random(9))]:
            for field, _, _ in FIELDS:
                assert candidate.value(field) in options(field, role)
    assert options("shield", "archer") == ("none",)
    with pytest.raises(ValueError):
        default_look(1, "archer").with_value("weapon", "axe", "archer")


def test_workshop_updates_only_selected_and_keeps_battle_stats():
    battle = Battle(seed=42)
    w = Workshop(42, {}, battle.units)
    before = [u.look for u in battle.units]
    rolls = battle.rng.getstate()
    stats = [(u.type, u.hp, u.pos) for u in battle.units]
    w.adjust(1)
    assert w.look != before[0]
    assert w.edited == {w.slot.key: w.look}
    w.select(1)
    assert w.look == before[1]
    w.randomize()
    assert len(w.edited) == 2
    w.reset()
    assert w.look == before[1]
    for u in battle.units:
        u.set_cosmetic(w.edited.get((u.uid, u.type.key), u.look))
    assert battle.rng.getstate() == rolls
    assert [(u.type, u.hp, u.pos) for u in battle.units] == stats


def test_all_variants_render_and_cache():
    import pygame
    from model_render import sprite

    # No display initialization needed to render transparent sprites.
    base = default_look(0, "recruit").with_value("helmet", "none", "recruit").with_value("armor", "cloth", "recruit")
    color = (78, 126, 178)
    for role in ("recruit", "archer"):
        for field, _, _ in FIELDS:
            for value in options(field, role):
                look = (base if role == "recruit" else default_look(0, role)).with_value(field, value, role)
                image = sprite(look, color, 170)
                assert image.get_height() == 170
                assert image.get_bounding_rect().width > 30
                assert sprite(look, color, 170) is image
    for field in ("skin", "hair", "hair_color", "beard", "tattoo", "scar", "helmet", "armor", "weapon", "shield"):
        a, b = options(field, "recruit")[:2]
        # Ensure underlying hair is visible when comparing hair colors.
        look = base.with_value("hair", "long", "recruit")
        im1 = sprite(look.with_value(field, a, "recruit"), color, 170)
        im2 = sprite(look.with_value(field, b, "recruit"), color, 170)
        assert pygame.image.tostring(im1, "RGBA") != pygame.image.tostring(im2, "RGBA"), field
    assert pygame.image.tostring(sprite(base, color, 170, True), "RGBA") == pygame.image.tostring(
        pygame.transform.flip(sprite(base, color, 170), True, False), "RGBA")


def test_editor_to_battle_and_pause(monkeypatch):
    import pygame
    import game
    import main

    created = []
    original = game.Battle

    def factory(*args, **kwargs):
        b = original(*args, **kwargs)
        created.append(b)
        return b

    def click(action):
        x, y, w, h = next(i.rect for i in ITEMS if i.action == action)
        return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(x+w//2, y+h//2))

    def key(k):
        return pygame.event.Event(pygame.KEYDOWN, key=k)

    batches = [[click("workshop")], [key(pygame.K_RIGHT)], [key(pygame.K_RETURN)],
               [click("new")], [key(pygame.K_ESCAPE)], [click("workshop")],
               [key(pygame.K_RIGHT)], [key(pygame.K_RETURN)], [click("continue")],
               [pygame.event.Event(pygame.QUIT)]]
    monkeypatch.setattr(game, "Battle", factory)
    monkeypatch.setattr(pygame.event, "get", lambda: batches.pop(0) if batches else [])
    assert main.main(["--headless", "--show-menu", "--mute", "--seed", "42", "--frames", "20"]) == 0
    assert len(created) == 1
    w = Workshop(42, {})
    w.adjust(2)
    assert created[0].units[0].look == w.look
    assert created[0].units[1].look == default_look(1, created[0].units[1].type.key, 42)


def test_exit_process_with_audio():
    root = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, str(root / "tools" / "smoke_exit.py")],
                   cwd=root, check=True, timeout=20)
