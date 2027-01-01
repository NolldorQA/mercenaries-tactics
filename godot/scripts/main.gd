extends Node3D
const Client = preload("res://scripts/core_client.gd")
const World = preload("res://scripts/hex_world.gd")
const CameraRig = preload("res://scripts/orbit_camera.gd")
const Fighter = preload("res://scripts/fighter.gd")
var client
var world
var camera
var fighters: Dictionary={}
var state: Dictionary={}
var reach: Dictionary={}
var targets: Dictionary={}
var by_id: Dictionary={}
var last_seed := -1
var map_ready := false
var paused := true
var tick_timer := 0.0
var map_units: Node3D
var hud: CanvasLayer
var status: Label
var selected_text: Label
var target_text: Label
var log_text: Label
var guide: Label
var result_text: Label
var menu_layer: ColorRect
var menu_panel: PanelContainer
var menu_title: Label
var resume_button: Button
var menu_message: Label
var action_buttons: Array[Button]=[]
var next_seed := 42
var hover := Vector2i(-1,-1)
var error_text := ""
var smoke := false
var smoke_stage := 0
var smoke_deadline := 0
var smoke_goal: Array=[]
var projectile: MeshInstance3D

func _ready() -> void:
	var env := WorldEnvironment.new()
	var environment := Environment.new()
	environment.background_mode=Environment.BG_COLOR
	environment.background_color=Color("#202c2c")
	environment.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
	environment.ambient_light_color=Color("#c6d3d0")
	environment.ambient_light_energy=.69
	env.environment=environment
	add_child(env)
	var sun := DirectionalLight3D.new()
	sun.light_color=Color("#ffe1b2")
	sun.light_energy=1.4
	sun.shadow_enabled=true
	sun.rotation_degrees=Vector3(-55,-34,0)
	add_child(sun)
	world=World.new()
	add_child(world)
	map_units=Node3D.new()
	add_child(map_units)
	camera=CameraRig.new()
	add_child(camera)
	camera.initialize(Vector3(12,0,7))
	camera.set_process(false)
	var arrow := BoxMesh.new()
	arrow.size=Vector3(.035,.035,.32)
	projectile=MeshInstance3D.new()
	projectile.mesh=arrow
	var arrow_mat := StandardMaterial3D.new()
	arrow_mat.albedo_color=Color("#f3da9e")
	projectile.material_override=arrow_mat
	add_child(projectile)
	projectile.visible=false
	make_ui()
	client=Client.new()
	add_child(client)
	client.received.connect(on_state)
	client.failed.connect(on_error)
	smoke="--smoke" in OS.get_cmdline_user_args()
	if smoke:
		smoke_deadline=Time.get_ticks_msec()+45000
		start_battle(false)

func style(bg: Color,border: Color=Color("#424a43"),radius: int=8) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color=bg
	s.border_color=border
	s.set_border_width_all(1)
	s.set_corner_radius_all(radius)
	s.content_margin_left=14
	s.content_margin_right=14
	s.content_margin_top=10
	s.content_margin_bottom=10
	return s

func txt(parent: Control, value: String, size: int=16, color: Color=Color("#dfded0")) -> Label:
	var l := Label.new()
	l.text=value
	l.add_theme_font_size_override("font_size",size)
	l.add_theme_color_override("font_color",color)
	l.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
	l.mouse_filter=Control.MOUSE_FILTER_IGNORE
	parent.add_child(l)
	return l

func button(parent: Control,value: String,action: Callable) -> Button:
	var b := Button.new()
	b.text=value
	b.custom_minimum_size=Vector2(0,38)
	b.focus_mode=Control.FOCUS_NONE
	b.add_theme_stylebox_override("normal",style(Color("#303a35")))
	b.add_theme_stylebox_override("hover",style(Color("#475747"),Color("#a69d73")))
	b.add_theme_stylebox_override("pressed",style(Color("#5a6851"),Color("#d1b574")))
	b.add_theme_stylebox_override("disabled",style(Color("#232a27")))
	b.add_theme_color_override("font_color",Color("#e6e0ce"))
	b.pressed.connect(action)
	parent.add_child(b)
	return b

func make_ui() -> void:
	hud=CanvasLayer.new()
	add_child(hud)
	var root := Control.new()
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter=Control.MOUSE_FILTER_IGNORE
	hud.add_child(root)
	var top := PanelContainer.new()
	top.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
	top.offset_left=18
	top.offset_right=-18
	top.offset_top=12
	top.offset_bottom=64
	top.add_theme_stylebox_override("panel",style(Color("#202824ec")))
	root.add_child(top)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation",18)
	top.add_child(row)
	txt(row,"НАЁМНИКИ  /  3D",23,Color("#dfc17b"))
	status=txt(row,"Подготовка боя",18)
	status.size_flags_horizontal=Control.SIZE_EXPAND_FILL
	button(row,"Меню  [Esc]",open_menu)
	var panel := PanelContainer.new()
	panel.set_anchors_and_offsets_preset(Control.PRESET_RIGHT_WIDE)
	panel.offset_left=-324
	panel.offset_right=-18
	panel.offset_top=78
	panel.offset_bottom=-66
	panel.add_theme_stylebox_override("panel",style(Color("#202824ee")))
	root.add_child(panel)
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation",9)
	panel.add_child(col)
	txt(col,"ВЫБРАННЫЙ БОЕЦ",13,Color("#b7ac87"))
	selected_text=txt(col,"—",18)
	txt(col,"ЦЕЛЬ",13,Color("#b7ac87"))
	target_text=txt(col,"Наведи на противника",15)
	var actions := HBoxContainer.new()
	col.add_child(actions)
	var guard := button(actions,"Стойка [F]",func(): command("defend"))
	guard.size_flags_horizontal=Control.SIZE_EXPAND_FILL
	action_buttons.append(guard)
	var end_turn := button(actions,"Ход [Space]",func(): command("end_turn"))
	end_turn.size_flags_horizontal=Control.SIZE_EXPAND_FILL
	action_buttons.append(end_turn)
	action_buttons.append(button(col,"Следующий боец [Tab]",func(): command("next")))
	action_buttons.append(button(col,"Демо / ручной режим [T]",func(): command("auto")))
	result_text=txt(col,"",18,Color("#e1c277"))
	txt(col,"ЖУРНАЛ",13,Color("#b7ac87"))
	log_text=txt(col,"",14,Color("#c8c9ba"))
	log_text.size_flags_vertical=Control.SIZE_EXPAND_FILL
	var bottom := PanelContainer.new()
	bottom.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
	bottom.offset_left=18
	bottom.offset_right=-18
	bottom.offset_top=-57
	bottom.offset_bottom=-12
	bottom.add_theme_stylebox_override("panel",style(Color("#202824ee")))
	root.add_child(bottom)
	guide=txt(bottom,"ЛКМ — выбор / движение / атака    •    WASD — камера    •    Колесо — масштаб    •    Shift+СКМ / Q E — поворот",15)
	# Modal main menu. Mouse input on this overlay never reaches the battlefield.
	menu_layer=ColorRect.new()
	menu_layer.color=Color(0.045,0.065,0.06,.88)
	menu_layer.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root.add_child(menu_layer)
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	menu_layer.add_child(center)
	menu_panel=PanelContainer.new()
	menu_panel.custom_minimum_size=Vector2(440,0)
	menu_panel.add_theme_stylebox_override("panel",style(Color("#222b26"),Color("#756d53"),12))
	center.add_child(menu_panel)
	var items := VBoxContainer.new()
	items.add_theme_constant_override("separation",13)
	menu_panel.add_child(items)
	menu_title=txt(items,"НАЁМНИКИ",42,Color("#e2c17d"))
	menu_title.horizontal_alignment=HORIZONTAL_ALIGNMENT_CENTER
	var subtitle := txt(items,"Mercenaries Tactics · 3D",17,Color("#a5ad9d"))
	subtitle.horizontal_alignment=HORIZONTAL_ALIGNMENT_CENTER
	resume_button=button(items,"Продолжить",resume)
	resume_button.disabled=true
	button(items,"Новый бой",func(): start_battle(false))
	button(items,"Демо: ИИ против ИИ",func(): start_battle(true))
	button(items,"Выход",func(): get_tree().quit())
	txt(items,"Первый 3D-этап. Правила боя — из существующего Python-ядра.",14,Color("#aab4a3"))
	menu_message=txt(items,"",15,Color("#e99c7b"))

func start_battle(auto: bool) -> void:
	error_text=""
	menu_message.text=""
	if client.pending():
		return
	if client.process_id<0 and not client.start():
		return
	paused=false
	camera.set_process(true)
	menu_layer.hide()
	map_ready=false
	last_seed=-1
	client.send("new",{"seed":next_seed,"auto":auto})
	next_seed+=1

func command(op: String, data: Dictionary={}) -> void:
	if paused or state.is_empty() or client.pending():
		return
	if op=="auto" or bool(state.get("ready",false)):
		client.send(op,data)

func on_error(message: String) -> void:
	error_text=message
	paused=true
	menu_title.text="Ошибка запуска"
	menu_message.text=message
	status.text=message
	menu_layer.show()
	resume_button.disabled=true
	push_error(message)
	if smoke:
		get_tree().quit(1)

func open_menu() -> void:
	paused=true
	camera.set_process(false)
	resume_button.disabled=state.is_empty() or state.get("result")!=null or client.process_id<0
	menu_title.text="НАЁМНИКИ"
	menu_layer.show()

func resume() -> void:
	if client.process_id<0 or state.is_empty():
		return
	paused=false
	camera.set_process(true)
	menu_layer.hide()

func on_state(reply: Dictionary) -> void:
	if smoke and not reply.get("ok",false):
		push_error("Core rejected smoke command at stage %s: %s"%[smoke_stage,reply.get("id")])
		get_tree().quit(1)
		return
	state=reply["state"]
	if not map_ready or int(state["seed"])!=last_seed:
		world.build(state["map"],state["size"],int(state["seed"]))
		for f: Node3D in fighters.values():
			map_units.remove_child(f)
			f.queue_free()
		fighters.clear()
		camera.initialize(world.board_center()+Vector3(2.2,0,0))
		last_seed=int(state["seed"])
		map_ready=true
	by_id.clear()
	for u: Dictionary in state["units"]:
		by_id[int(u["uid"])]=u
	for u: Dictionary in state["units"]:
		var uid := int(u["uid"])
		if not fighters.has(uid):
			var new_fighter := Fighter.new()
			map_units.add_child(new_fighter)
			new_fighter.build(u)
			new_fighter.position=world.position_for(world.cell(u["hex"]))
			fighters[uid]=new_fighter
		var anim: Variant=state["animation"]
		var target: Dictionary=by_id.get(int(anim.get("target",-1)),{}) if anim is Dictionary else {}
		fighters[uid].apply(u,world,anim,target,uid==int(state["selected"]))
	update_projectile()
	reach.clear()
	for r: Dictionary in state["reachable"]:
		reach[world.cell(r["hex"])]=r
	targets.clear()
	for t: Dictionary in state["targets"]:
		targets[world.cell(t["hex"])]=t
	update_marks()
	update_hud()
	if smoke:
		advance_smoke()

func update_projectile() -> void:
	var a: Variant=state.get("animation")
	projectile.visible=false
	if a is Dictionary and a["kind"]=="attack" and a["projectile"]:
		var attacker: Dictionary=by_id[int(a["uid"])]
		var target: Dictionary=by_id[int(a["target"])]
		var p: Vector3=world.position_for(world.cell(attacker["hex"]))+Vector3(0,1.25,0)
		var q: Vector3=world.position_for(world.cell(target["hex"]))+Vector3(0,1.0,0)
		var t := clampf((float(a["progress"])-.2)/.40,0,1)
		if t>0.0 and t<1.0:
			projectile.visible=true
			projectile.position=p.lerp(q,t)+Vector3(0,sin(t*PI)*.30,0)
			if projectile.position.distance_to(q)>.01:
				projectile.look_at(q,Vector3.UP)

func update_marks() -> void:
	world.clear_marks()
	for h: Vector2i in reach:
		world.mark(h,Color("#698faf"))
	for h: Vector2i in targets:
		world.mark(h,Color("#b45c4a"))
	if reach.has(hover):
		for raw: Array in reach[hover]["path"]:
			world.mark(world.cell(raw),Color("#c1aa6f"))
	if by_id.has(int(state.get("selected",-1))):
		world.mark(world.cell(by_id[int(state["selected"])]["hex"]),Color("#d9bd76"))

func unit_at(h: Vector2i) -> Dictionary:
	for u: Dictionary in by_id.values():
		if u["active"] and world.cell(u["hex"])==h:
			return u
	return {}

func update_hud() -> void:
	if state.is_empty():
		return
	var phase := "Братья" if state["phase"]=="player" else "Бандиты" if state["phase"]=="enemy" else "Бой завершён"
	status.text="Раунд %s  ·  %s%s  ·  карта %s"%[state["round"],phase,"  /  ДЕМО" if state["auto"] else "",state["seed"]]
	var u: Dictionary=by_id.get(int(state["selected"]),{})
	if u.is_empty():
		selected_text.text="Никто не выбран"
	else:
		selected_text.text="%s  /  %s\nHP %s/%s   •   Броня %s/%s\nШлем %s/%s   •   %s\nХод %s   •   Дальн. %s\nУрон %s–%s   •   Проб. %s%%"%[
			u["name"],u["class_name"],u["hp"],u["max_hp"],u["armor"],u["armor_max"],u["helmet"],u["helmet_max"],u["mood"],
			u["move"],u["reach"],u["damage"][0],u["damage"][1],u["pierce"]]
	var enemy := unit_at(hover)
	if targets.has(hover):
		var t: Dictionary=targets[hover]
		target_text.text="%s · %s%%\nHP −%s…%s  •  %s"%[enemy["name"],t["chance"],t["damage"][0],t["damage"][1],enemy["mood"]]
	elif not enemy.is_empty() and enemy["side"]=="enemy":
		target_text.text="%s  ·  HP %s/%s\n%s  /  вне доступной атаки"%[enemy["name"],enemy["hp"],enemy["max_hp"],enemy["mood"]]
	elif reach.has(hover):
		target_text.text="Маршрут · %s ОД"%reach[hover]["cost"]
	else:
		target_text.text="Наведи на бойца или гекс"
	log_text.text="\n".join(PackedStringArray(state["log"]))
	for b: Button in action_buttons:
		b.disabled=not bool(state["ready"])
	action_buttons[-1].disabled=state["result"]!=null
	if state["result"]!=null:
		result_text.text="ПОБЕДА" if state["result"]=="win" else "ПОРАЖЕНИЕ"
		result_text.text+="  ·  %s раундов"%state["round"]
	else:
		result_text.text=""
	guide.text="ЛКМ — выбор / путь / атака     WASD — камера     Колесо — масштаб     СКМ — сдвиг     Shift+СКМ / Q E — поворот"

func pick_unit_or_tile(point: Vector2) -> Vector2i:
	# A soldier's visible body can be clicked as well as the floor under it.
	var closest := INF
	var picked := Vector2i(-1,-1)
	for u: Dictionary in by_id.values():
		if not u["active"]:
			continue
		var h: Vector2i=world.cell(u["hex"])
		var p: Vector3=world.position_for(h)+Vector3(0,.77,0)
		var projected: Vector2=camera.unproject_position(p)
		var edge: Vector2=camera.unproject_position(p+camera.global_transform.basis.x*.39)
		var radius := maxf(10.0,projected.distance_to(edge))
		var d := point.distance_to(projected)
		if d<radius and d<closest:
			closest=d
			picked=h
	return picked if picked.x>=0 else world.pick(camera,point)

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo and event.keycode==KEY_ESCAPE:
		if paused and not state.is_empty() and client.process_id>=0:
			resume()
		else:
			open_menu()
		get_viewport().set_input_as_handled()
		return
	if paused or not map_ready:
		return
	if camera.input_event(event):
		get_viewport().set_input_as_handled()
		return
	if event is InputEventMouseMotion:
		var h: Vector2i=pick_unit_or_tile(event.position)
		if h!=hover:
			hover=h
			update_marks()
			update_hud()
	if event is InputEventMouseButton and event.pressed and event.button_index==MOUSE_BUTTON_LEFT:
		var h: Vector2i=pick_unit_or_tile(event.position)
		var u := unit_at(h)
		if not u.is_empty():
			command("select" if u["side"]=="player" else "attack",{"uid":int(u["uid"])})
		elif reach.has(h):
			command("move",{"hex":[h.x,h.y]})
	if event is InputEventKey and event.pressed and not event.echo:
		match event.keycode:
			KEY_SPACE: command("end_turn")
			KEY_F: command("defend")
			KEY_TAB: command("next")
			KEY_T: command("auto")

func _process(delta: float) -> void:
	if smoke and Time.get_ticks_msec()>smoke_deadline:
		push_error("3D smoke timeout at stage %s"%smoke_stage)
		get_tree().quit(1)
		return
	if paused or state.is_empty() or client==null or client.pending():
		return
	tick_timer+=delta
	if bool(state.get("needs_tick",false)) and tick_timer>=.075:
		tick_timer=0.0
		client.send("tick")

func advance_smoke() -> void:
	# Real Godot -> Python -> model/UI round trip, not an isolated script.
	if smoke_stage==0 and state["ready"]:
		if fighters.size()!=10 or world.tiles.size()!=165 or reach.is_empty():
			push_error("3D setup missing tiles, units or reachable cells")
			get_tree().quit(1)
			return
		# Actual camera projection and inverse picking of a tile center.
		var h: Vector2i=reach.keys()[0]
		var screen_point: Vector2=camera.unproject_position(world.position_for(h))
		if world.pick(camera,screen_point)!=h:
			push_error("3D tile picking is inconsistent")
			get_tree().quit(1)
			return
		smoke_goal=[h.x,h.y]
		smoke_stage=1
		if "--capture" in OS.get_cmdline_user_args():
			await RenderingServer.frame_post_draw
			var img := get_viewport().get_texture().get_image()
			var path := ProjectSettings.globalize_path("res://../godot-3d-smoke.png").simplify_path()
			if img.is_empty() or img.save_png(path)!=OK:
				push_error("3D screenshot failed")
				get_tree().quit(1)
				return
		client.send("move",{"hex":smoke_goal})
	elif smoke_stage==1 and state["ready"]:
		var u: Dictionary=by_id[int(state["selected"])]
		if world.cell(u["hex"])!=world.cell(smoke_goal) or not u["moved"]:
			push_error("3D move did not reach the requested hex: goal=%s actual=%s moved=%s"%[smoke_goal,u["hex"],u["moved"]])
			get_tree().quit(1)
			return
		smoke_stage=2
		client.send("defend")
	elif smoke_stage==2 and state["ready"]:
		smoke_stage=3
		client.send("end_turn")
	elif smoke_stage==3 and int(state["round"])>=2 and state["ready"]:
		print("GODOT_3D_SMOKE_OK: board, camera pick, move, defense, enemy phase")
		get_tree().quit()
