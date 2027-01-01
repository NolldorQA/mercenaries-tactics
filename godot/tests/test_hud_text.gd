extends SceneTree
## Run with: godot --headless --path godot --script res://tests/test_hud_text.gd
const Text = preload("res://scripts/hud_text.gd")

func _initialize() -> void:
	# Exercise genuine JSON conversion, not only hand-written int values.
	var data: Dictionary=JSON.parse_string('{"round":1,"phase":"player","auto":false,"seed":42,"result":null,"unit":{"name":"Хальдан","class_name":"Ветеран","hp":50,"max_hp":50,"armor":20,"armor_max":20,"helmet":10,"helmet_max":10,"mood":"спокоен","move":4,"reach":1,"damage":[20,31],"pierce":46},"target":{"chance":67,"damage":[5,13]}}')
	var u: Dictionary=data["unit"]
	var tests: Array=[
		[Text.phase_line(data),"Раунд 1  ·  Братья  ·  карта 42"],
		[Text.unit_card(u),"Хальдан  /  Ветеран\nHP 50/50   •   Броня 20/20\nШлем 10/10   •   спокоен\nХод 4   •   Дальн. 1\nУрон 20–31   •   Проб. 46%"],
		[Text.attack_preview(u,data["target"]),"Хальдан · 67%\nHP −5…13  •  спокоен"],
		[Text.unavailable_target(u),"Хальдан  ·  HP 50/50\nспокоен  /  вне доступной атаки"],
		[Text.route_cost(3.0),"Маршрут · 3 ОД"],
		[Text.result_line(data),""],
		[Text.unit_card({}),"Никто не выбран"],
		[Text.release_title("НАЁМНИКИ","0.1.1"),"НАЁМНИКИ  v0.1.1"],
	]
	data["round"]=12.0
	data["result"]="win"
	tests.append([Text.result_line(data),"ПОБЕДА  ·  12 раундов"])
	data["result"]="lose"
	tests.append([Text.result_line(data),"ПОРАЖЕНИЕ  ·  12 раундов"])
	data["auto"]=true
	data["phase"]="enemy"
	tests.append([Text.phase_line(data),"Раунд 12  ·  Бандиты  /  ДЕМО  ·  карта 42"])
	for pair in tests:
		if pair[0]!=pair[1]:
			push_error("HUD formatting: expected %s; actual %s"%[pair[1],pair[0]])
			quit(1)
			return
	print("GODOT_HUD_TEXT_OK: %d cases"%tests.size())
	quit(0)
