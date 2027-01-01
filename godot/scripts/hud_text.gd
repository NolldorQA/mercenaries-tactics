extends RefCounted
## Format domain integers at the display boundary. JSON.parse_string()
## decodes numbers as floats, even when the authoritative core sent integers.

static func release_title(name: String, version: String) -> String:
	return "%s  v%s" % [name, version]

static func phase_line(state: Dictionary) -> String:
	var phase := "Братья" if state["phase"]=="player" else "Бандиты" if state["phase"]=="enemy" else "Бой завершён"
	return "Раунд %d  ·  %s%s  ·  карта %d" % [
		int(state["round"]), phase, "  /  ДЕМО" if state["auto"] else "", int(state["seed"])]

static func unit_card(u: Dictionary) -> String:
	if u.is_empty():
		return "Никто не выбран"
	return "%s  /  %s\nHP %d/%d   •   Броня %d/%d\nШлем %d/%d   •   %s\nХод %d   •   Дальн. %d\nУрон %d–%d   •   Проб. %d%%" % [
		u["name"], u["class_name"], int(u["hp"]), int(u["max_hp"]), int(u["armor"]), int(u["armor_max"]),
		int(u["helmet"]), int(u["helmet_max"]), u["mood"], int(u["move"]), int(u["reach"]),
		int(u["damage"][0]), int(u["damage"][1]), int(u["pierce"])]

static func attack_preview(enemy: Dictionary, t: Dictionary) -> String:
	return "%s · %d%%\nHP −%d…%d  •  %s" % [
		enemy["name"], int(t["chance"]), int(t["damage"][0]), int(t["damage"][1]), enemy["mood"]]

static func unavailable_target(enemy: Dictionary) -> String:
	return "%s  ·  HP %d/%d\n%s  /  вне доступной атаки" % [
		enemy["name"], int(enemy["hp"]), int(enemy["max_hp"]), enemy["mood"]]

static func route_cost(cost: Variant) -> String:
	return "Маршрут · %d ОД" % int(cost)

static func result_line(state: Dictionary) -> String:
	if state["result"] == null:
		return ""
	return "%s  ·  %d раундов" % ["ПОБЕДА" if state["result"]=="win" else "ПОРАЖЕНИЕ", int(state["round"])]
