import pytest

from menu import MenuState, ITEMS
from main import parse_args


def test_menu_skips_unavailable_continue_and_wraps():
    menu = MenuState()
    assert menu.activate() == "new"
    menu.move(-1)
    assert menu.activate() == "quit"
    menu.move(1)
    assert menu.activate() == "new"
    assert menu.at((110, 270)) is None
    menu.open(True)
    assert menu.activate() == "continue"
    assert menu.at((110, 270)) == "continue"


def test_menu_mouse_hitboxes():
    menu = MenuState()
    for item in ITEMS[1:]:
        x, y, w, h = item.rect
        pos = (x + w // 2, y + h // 2)
        assert menu.at(pos) == item.action
        menu.hover(pos)
        assert menu.activate() == item.action
    assert menu.at((0, 0)) is None


@pytest.mark.parametrize("args", [["--speed", "0"], ["--speed", "nan"], ["--frames", "0"], ["--auto", "--show-menu"]])
def test_invalid_cli(args):
    with pytest.raises(SystemExit):
        parse_args(args)


def test_headless_menu_start_pause_resume_and_exit(monkeypatch, tmp_path):
    import pygame
    import game
    import main

    created = []
    ticks = []
    original = game.Battle

    def factory(*args, **kwargs):
        battle = original(*args, **kwargs)
        created.append(battle)
        update = battle.update

        def counted_update(dt):
            ticks.append(dt)
            update(dt)

        battle.update = counted_update
        return battle

    # Настоящие события Pygame, по одному экранному действию на кадр.
    event_batches = [
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)],  # новый бой
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)],  # пауза
        [],  # остаёмся в меню
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)],  # продолжить
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)],  # меню
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)],  # выход
    ]
    monkeypatch.setattr(game, "Battle", factory)
    monkeypatch.setattr(pygame.event, "get", lambda: event_batches.pop(0) if event_batches else [])
    shot = tmp_path / "menu.png"
    assert main.main(["--headless", "--show-menu", "--mute", "--seed", "42",
                      "--frames", "10", "--shot", str(shot)]) == 0
    assert len(created) == 1 and created[0].seed == 42
    assert len(ticks) == 2  # старт и продолжение; в меню игровой таймер не идёт
    assert shot.exists() and shot.stat().st_size > 0


def test_headless_menu_demo_click_and_rules(monkeypatch):
    import pygame
    import game
    import main

    created = []
    original = game.Battle

    def factory(*args, **kwargs):
        battle = original(*args, **kwargs)
        created.append(battle)
        return battle

    def item_center(action):
        x, y, w, h = next(i.rect for i in ITEMS if i.action == action)
        return x + w // 2, y + h // 2

    batches = [
        [pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=item_center("help"))],  # правила
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)],  # закрыть
        [pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=item_center("demo"))],  # демо
        [pygame.event.Event(pygame.QUIT)],
    ]
    monkeypatch.setattr(game, "Battle", factory)
    monkeypatch.setattr(pygame.event, "get", lambda: batches.pop(0) if batches else [])
    assert main.main(["--headless", "--show-menu", "--mute", "--frames", "10"]) == 0
    assert len(created) == 1 and created[0].auto_player
