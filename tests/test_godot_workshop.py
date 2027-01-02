from godot_bridge import Session


def command(s, op, **kwargs):
    return s.command({"protocol": 1, "op": op, **kwargs})


def test_workshop_equipment_changes_real_stats_only_after_apply():
    s = Session()
    w = command(s, "workshop_open", seed=42)["workshop"]
    assert len(w["slots"]) == 10 and not w["locked"]
    original = w["unit"]
    assert original["armor"] == 20
    w = command(s, "workshop_set", field="armor", value="plate")["workshop"]
    assert w["unit"]["armor"] == 30 and w["unit"]["weight"] > original["weight"]
    assert s.battle is None
    command(s, "workshop_set", field="weapon", value="sword")
    command(s, "workshop_set", field="skin", value="deep")
    command(s, "workshop_apply")
    u = command(s, "new", seed=42)["state"]["units"][0]
    assert u["armor"] == 30 and u["look"]["equipment"]["weapon"] == "sword"
    assert u["look"]["appearance"]["skin"] == "deep"
    assert s.battle.units[0].loadout.body == 30


def test_workshop_cancel_and_role_restrictions():
    s = Session()
    command(s, "workshop_open")
    w = command(s, "workshop_select", index=2.0)["workshop"]
    assert w["unit"]["role"] == "archer"
    fields = {f["key"]: f for f in w["fields"]}
    assert [v["key"] for v in fields["weapon"]["choices"]] == ["bow", "crossbow"]
    assert [v["key"] for v in fields["shield"]["choices"]] == ["none"]
    assert not command(s, "workshop_set", field="weapon", value="axe")["ok"]
    assert not command(s, "workshop_set", field="shield", value="kite")["ok"]
    command(s, "workshop_set", field="weapon", value="crossbow")
    assert not command(s, "new")["ok"]  # modal transaction
    command(s, "workshop_cancel")
    assert command(s, "new")["state"]["units"][2]["look"]["equipment"]["weapon"] == "bow"


def test_live_cosmetics_preserve_damage_and_combat_state():
    s = Session()
    command(s, "new", seed=42)
    u = s.battle.units[0]
    u.body_armor = 3
    u.head_armor = 1
    u.hp -= 7
    snapshot = (u.body_armor, u.head_armor, u.hp, u.look.equipment, s.battle.round)
    w = command(s, "workshop_open")["workshop"]
    assert w["locked"] and w["unit"]["armor"] == 3
    assert not command(s, "workshop_set", field="armor", value="plate")["ok"]
    assert not command(s, "tick")["ok"]
    command(s, "workshop_randomize")
    command(s, "workshop_set", field="beard", value="braided")
    command(s, "workshop_apply")
    assert (u.body_armor, u.head_armor, u.hp, u.look.equipment, s.battle.round) == snapshot
    assert u.look.appearance.beard == "braided"


def test_next_battle_editor_does_not_change_active_fight():
    s = Session()
    command(s, "new")
    u = s.battle.units[0]
    assert command(s, "workshop_open", next_battle=True)["workshop"]["locked"] is False
    command(s, "workshop_set", field="armor", value="plate")
    command(s, "workshop_apply")
    assert u.look.equipment.armor == "mail"
    assert command(s, "new")["state"]["units"][0]["look"]["equipment"]["armor"] == "plate"
    # Cosmetic changes on an existing fighter must not overwrite gear
    # previously configured for the next battle.
    command(s, "workshop_open", next_battle=True)
    command(s, "workshop_set", field="armor", value="cloth")
    command(s, "workshop_apply")
    command(s, "workshop_open")
    command(s, "workshop_set", field="hair", value="bald")
    command(s, "workshop_apply")
    assert command(s, "new")["state"]["units"][0]["look"]["equipment"]["armor"] == "cloth"


def test_sound_events_are_not_replayed_on_state_poll():
    s = Session()
    command(s, "new")
    for _ in range(20):
        if command(s, "tick")["state"]["ready"]:
            break
    assert "guard" in command(s, "defend")["state"]["events"]
    assert command(s, "state")["state"]["events"] == []
