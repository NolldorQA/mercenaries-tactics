extends Node3D
const Client = preload("res://scripts/core_client.gd")
const World = preload("res://scripts/hex_world.gd")
const CameraRig = preload("res://scripts/orbit_camera.gd")
const Fighter = preload("res://scripts/fighter.gd")
const HudText = preload("res://scripts/hud_text.gd")
const WorkshopUI = preload("res://scripts/workshop_ui.gd")
const CombatAudio = preload("res://scripts/combat_audio.gd")
const CombatFX = preload("res://scripts/combat_fx.gd")
var workshop_ui
var audio
var fx
var workshop_smoke_stage := 0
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
var header_panel: PanelContainer
var header_title: Label
var sidebar_panel: PanelContainer
var game_version: String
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
var projectile: Node3D

func _ready() -> void:
	game_version = str(ProjectSettings.get_setting("application/config/version"))
	get_window().title = HudText.release_title(str(ProjectSettings.get_setting("application/config/name")), game_version)
	var env := WorldEnvironment.new()
	var environment := Environment.new()
	environment.background_mode=Environment.BG_COLOR
	environment.background_color=Color("#1b2825")
	environment.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
	environment.ambient_light_color=Color("#bec9c4")
	environment.ambient_light_energy=.56
	env.environment=environment
	add_child(env)
	var sun := DirectionalLight3D.new()
	sun.light_color=Color("#ffe1b2")
	sun.light_energy=1.0
	sun.shadow_enabled=true
	sun.rotation_degrees=Vector3(-44,-38,0)
	sun.directional_shadow_max_distance=55.0
	add_child(sun)
	world=World.new()
	add_child(world)
	map_units=Node3D.new()
	add_child(map_units)
	fx=CombatFX.new()
	add_child(fx)
	camera=CameraRig.new()
	add_child(camera)
	camera.initialize(Vector3(12,0,7))
	camera.set_process(false)
	projectile=Node3D.new()
	add_child(projectile)
	var shaft := BoxMesh.new()
	shaft.size=Vector3(.027,.027,.42)
	arrow_piece(shaft,Vector3.ZERO,Color("#ab8955"))
	var point := CylinderMesh.new()
	point.radial_segments=4
	point.top_radius=0.0
	point.bottom_radius=.033
	point.height=.12
	var head := arrow_piece(point,Vector3(0,0,-.25),Color("#e4e4d0"))
	head.rotation.x=-PI/2
	var fletch := BoxMesh.new()
	fletch.size=Vector3(.065,.025,.12)
	for i in 2:
		var feather := arrow_piece(fletch,Vector3(0,0,.16),Color("#e1c492"))
		feather.rotation.z=float(i)*PI/2
	projectile.hide()
	make_ui()
	audio=CombatAudio.new()
	add_child(audio)
	client=Client.new()
	add_child(client)
	client.received.connect(on_state)
	client.failed.connect(on_error)
	smoke="--smoke" in OS.get_cmdline_user_args()
	if smoke:
		smoke_deadline=Time.get_ticks_msec()+135000
		open_workshop(true)

func arrow_piece(shape: Mesh, p: Vector3, tint: Color) -> MeshInstance3D:
	var item := MeshInstance3D.new()
	item.mesh=shape
	var material := StandardMaterial3D.new()
	material.albedo_color=tint
	material.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
	item.material_override=material
	item.position=p
	item.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	projectile.add_child(item)
	return item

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

func txt(parent: Control, value: String, size: int=16, color: Color=Color("#dfded0"), wrap: bool=true) -> Label:
	var l := Label.new()
	l.text=value
	l.add_theme_font_size_override("font_size",size)
	l.add_theme_color_override("font_color",color)
	l.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART if wrap else TextServer.AUTOWRAP_OFF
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
	hud.add_child(root)
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter=Control.MOUSE_FILTER_IGNORE
	# Do not autowrap labels in a horizontal toolbar. A wrapped Label in a
	# container reports a tiny minimum width and can collapse to one glyph.
	header_panel=PanelContainer.new()
	root.add_child(header_panel)
	header_panel.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
	header_panel.offset_left=18
	header_panel.offset_right=-18
	header_panel.offset_top=12
	header_panel.offset_bottom=92
	var header_style := style(Color("#202824ec"))
	header_style.content_margin_top=5
	header_style.content_margin_bottom=5
	header_panel.add_theme_stylebox_override("panel",header_style)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation",18)
	header_panel.add_child(row)
	header_title=txt(row,HudText.release_title("НАЁМНИКИ / 3D",game_version),21,Color("#dfc17b"),false)
	header_title.vertical_alignment=VERTICAL_ALIGNMENT_CENTER
	status=txt(row,"Подготовка боя",17,Color("#dfded0"),false)
	status.size_flags_horizontal=Control.SIZE_EXPAND_FILL
	status.vertical_alignment=VERTICAL_ALIGNMENT_CENTER
	status.text_overrun_behavior=TextServer.OVERRUN_TRIM_ELLIPSIS
	button(row,"Меню [Esc]",open_menu)
	sidebar_panel=PanelContainer.new()
	root.add_child(sidebar_panel)
	sidebar_panel.set_anchors_and_offsets_preset(Control.PRESET_RIGHT_WIDE)
	sidebar_panel.offset_left=-324
	sidebar_panel.offset_right=-18
	sidebar_panel.offset_top=104
	sidebar_panel.offset_bottom=-66
	sidebar_panel.add_theme_stylebox_override("panel",style(Color("#202824ee")))
	# Keep the sidebar inside the viewport even when log/card text wraps.
	var scroll := ScrollContainer.new()
	scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
	scroll.vertical_scroll_mode=ScrollContainer.SCROLL_MODE_AUTO
	sidebar_panel.add_child(scroll)
	var col := VBoxContainer.new()
	col.size_flags_horizontal=Control.SIZE_EXPAND_FILL
	col.size_flags_vertical=Control.SIZE_EXPAND_FILL
	col.add_theme_constant_override("separation",9)
	scroll.add_child(col)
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
	root.add_child(bottom)
	bottom.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
	bottom.offset_left=18
	bottom.offset_right=-18
	bottom.offset_top=-57
	bottom.offset_bottom=-12
	bottom.add_theme_stylebox_override("panel",style(Color("#202824ee")))
	guide=txt(bottom,"ЛКМ — выбор / движение / атака    •    WASD — камера    •    Колесо — масштаб    •    Shift+СКМ / Q E — поворот     Home — всё поле",15)
	# Modal main menu. Mouse input on this overlay never reaches the battlefield.
	menu_layer=ColorRect.new()
	menu_layer.color=Color(0.045,0.065,0.06,.88)
	root.add_child(menu_layer)
	menu_layer.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var center := CenterContainer.new()
	menu_layer.add_child(center)
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	menu_panel=PanelContainer.new()
	menu_panel.custom_minimum_size=Vector2(440,0)
	menu_panel.add_theme_stylebox_override("panel",style(Color("#222b26"),Color("#756d53"),12))
	center.add_child(menu_panel)
	var items := VBoxContainer.new()
	items.add_theme_constant_override("separation",13)
	menu_panel.add_child(items)
	menu_title=txt(items,HudText.release_title("НАЁМНИКИ",game_version),34,Color("#e2c17d"),false)
	menu_title.horizontal_alignment=HORIZONTAL_ALIGNMENT_CENTER
	var subtitle := txt(items,"Mercenaries Tactics · 3D",17,Color("#a5ad9d"))
	subtitle.horizontal_alignment=HORIZONTAL_ALIGNMENT_CENTER
	resume_button=button(items,"Продолжить",resume)
	resume_button.disabled=true
	button(items,"Новый бой",func(): start_battle(false))
	button(items,"Демо: ИИ против ИИ",func(): start_battle(true))
	button(items,"Редактор бойцов · новый бой",func(): open_workshop(true))
	button(items,"Внешность текущего отряда",func(): open_workshop(false))
	var sound_button := button(items,"Звук: вкл.",toggle_sound)
	sound_button.name="SoundToggle"
	button(items,"Выход",func(): get_tree().quit())
	menu_message=txt(items,"",15,Color("#e99c7b"))
	workshop_ui=WorkshopUI.new()
	root.add_child(workshop_ui)
	workshop_ui.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	workshop_ui.action.connect(workshop_command)

func toggle_sound() -> void:
	audio.enabled=not audio.enabled
	var btn := menu_layer.find_child("SoundToggle",true,false) as Button
	if btn:
		btn.text="Звук: вкл." if audio.enabled else "Звук: выкл."

func open_workshop(next_battle: bool) -> void:
	if client.pending():
		return
	if not next_battle and state.is_empty():
		menu_message.text="Сначала начните бой или откройте редактор нового боя."
		return
	if client.process_id<0:
		fx.last_seq=-1
		if not client.start():
			return
	paused=true
	fx.set_process(false)
	camera.set_process(false)
	client.send("workshop_open",{"seed":next_seed,"next_battle":next_battle})

func workshop_command(op: String, values: Dictionary) -> void:
	if not client.send(op,values):
		workshop_ui.set_waiting(false)

func log_capture_preview(img: Image, tag: String) -> void:
	# Small screenshot previews in CI logs make visual inspection possible
	# even on systems where the artifact zip cannot be previewed inline.
	var thumbnail := img.duplicate() as Image
	thumbnail.resize(800,maxi(1,roundi(800.0*thumbnail.get_height()/thumbnail.get_width())),Image.INTERPOLATE_BILINEAR)
	var encoded := Marshalls.raw_to_base64(thumbnail.save_jpg_to_buffer(.65))
	for i in range(0,encoded.length(),4000):
		print("GODOT_PREVIEW_%s:%s"%[tag,encoded.substr(i,4000)])

func advance_workshop_smoke(data: Dictionary) -> void:
	if workshop_smoke_stage==0:
		var model = workshop_ui.model
		if model.skeleton.get_bone_count()!=15 or model.skinned_meshes.size()!=4:
			push_error("Character skeleton or four skinned limbs missing")
			get_tree().quit(1)
			return
		var arrays: Array=model.skinned_meshes[0].mesh.surface_get_arrays(0)
		if arrays[Mesh.ARRAY_BONES].is_empty() or arrays[Mesh.ARRAY_WEIGHTS].is_empty():
			push_error("Skin weights missing")
			get_tree().quit(1)
			return
		workshop_smoke_stage=1
		workshop_ui.change_mode("walk")
		var elbow := int(model.bones["forearm_R"])
		var before: Quaternion=model.skeleton.get_bone_pose_rotation(elbow)
		await get_tree().process_frame
		await get_tree().process_frame
		if model.skeleton.get_bone_pose_rotation(elbow).is_equal_approx(before):
			# Headless may have near-zero frame delta: exercise pose explicitly.
			model._process(.1)
		if model.skeleton.get_bone_pose_rotation(elbow).is_equal_approx(before):
			push_error("Skeletal animation pose did not change")
			get_tree().quit(1)
			return
		workshop_ui.change_mode("idle")
		workshop_smoke_choose("armor","plate")
	elif workshop_smoke_stage==1:
		if data["unit"]["look"]["equipment"]["armor"]!="plate":
			push_error("Armor did not apply in preview")
			get_tree().quit(1)
			return
		workshop_smoke_stage=2
		workshop_smoke_choose("weapon","sword")
	elif workshop_smoke_stage==2:
		workshop_smoke_stage=3
		workshop_smoke_choose("skin","deep")
	elif workshop_smoke_stage==3:
		if data["unit"]["look"]["appearance"]["skin"]!="deep":
			push_error("Skin edit not reflected in preview")
			get_tree().quit(1)
			return
		workshop_smoke_stage=4
		await get_tree().process_frame
		await get_tree().process_frame
		if "--capture" in OS.get_cmdline_user_args():
			await RenderingServer.frame_post_draw
			var image := get_viewport().get_texture().get_image()
			var path := ProjectSettings.globalize_path("res://../godot-workshop-smoke.png").simplify_path()
			if image.is_empty() or image.save_png(path)!=OK:
				push_error("Workshop screenshot failed")
				get_tree().quit(1)
				return
			log_capture_preview(image,"WORKSHOP")
		workshop_ui.request("workshop_apply")

func workshop_smoke_choose(field: String, value: String) -> void:
	var option: OptionButton=workshop_ui.controls[field]["control"]
	for i in option.item_count:
		if option.get_item_metadata(i)==value:
			option.select(i)
			option.item_selected.emit(i)
			return
	push_error("Workshop option missing: "+field+"/"+value)
	get_tree().quit(1)

func start_battle(auto: bool) -> void:
	error_text=""
	menu_message.text=""
	if client.pending():
		return
	if client.process_id<0:
		fx.last_seq=-1
		if not client.start():
			return
	paused=false
	fx.set_process(true)
	camera.set_process(true)
	menu_layer.hide()
	map_ready=false
	hover=Vector2i(-1,-1)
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
	if is_instance_valid(workshop_ui):
		workshop_ui.close_editor()
	paused=true
	fx.set_process(false)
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
	fx.set_process(false)
	camera.set_process(false)
	resume_button.disabled=state.is_empty() or state.get("result")!=null or client.process_id<0
	menu_title.text=HudText.release_title("НАЁМНИКИ",game_version)
	menu_layer.show()

func resume() -> void:
	if client.process_id<0 or state.is_empty():
		return
	paused=false
	fx.set_process(true)
	camera.set_process(true)
	menu_layer.hide()

func on_state(reply: Dictionary) -> void:
	if smoke and not reply.get("ok",false):
		push_error("Core rejected smoke command at stage %s: %s"%[smoke_stage,reply.get("id")])
		get_tree().quit(1)
		return
	if reply.has("workshop"):
		if reply["workshop"] is Dictionary:
			workshop_ui.show_data(reply["workshop"],str(reply.get("message","")))
			if smoke:
				advance_workshop_smoke(reply["workshop"])
			return
		workshop_ui.close_editor()
		if smoke and workshop_smoke_stage==4:
			workshop_smoke_stage=5
			start_battle(false)
			return
		if reply.get("state")==null:
			return
	state=reply["state"]
	audio.play_events(state.get("events",[]))
	if not map_ready or int(state["seed"])!=last_seed:
		world.build(state["map"],state["size"],int(state["seed"]))
		fx.reset()
		for f: Node3D in fighters.values():
			map_units.remove_child(f)
			f.queue_free()
		fighters.clear()
		camera.initialize(world.board_center())
		fit_board()
		last_seed=int(state["seed"])
		map_ready=true
	by_id.clear()
	for u: Dictionary in state["units"]:
		by_id[int(u["uid"])]=u
	for u: Dictionary in state["units"]:
		var uid := int(u["uid"])
		if fighters.has(uid) and fighters[uid].info["look"]!=u["look"]:
			var old: Node3D=fighters[uid]
			map_units.remove_child(old)
			old.queue_free()
			fighters.erase(uid)
		if not fighters.has(uid):
			var new_fighter := Fighter.new()
			map_units.add_child(new_fighter)
			new_fighter.build(u)
			new_fighter.position=world.position_for(world.cell(u["hex"]))
			fighters[uid]=new_fighter
		var anim: Variant=state["animation"]
		var target: Dictionary=by_id.get(int(anim.get("target",-1)),{}) if anim is Dictionary else {}
		fighters[uid].apply(u,world,anim,target,uid==int(state["selected"]))
	fx.accept(state.get("fx",[]),world,fighters)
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

func playable_screen() -> Rect2:
	var view := get_viewport().get_visible_rect()
	var right := minf(view.size.x-324.0,sidebar_panel.get_global_rect().position.x)
	return Rect2(Vector2(18,100),Vector2(maxf(200,right-28.0),maxf(200,view.size.y-170.0)))

func projected_board() -> Rect2:
	var first := true
	var bounds := Rect2()
	for h: Vector2i in world.tiles:
		var p: Vector3=world.position_for(h)
		for x: float in [-.94,.94]:
			for z: float in [-.94,.94]:
				for height: float in [0.0,2.30]:
					var screen: Vector2=camera.unproject_position(p+Vector3(x,height,z))
					if first:
						bounds=Rect2(screen,Vector2.ZERO)
						first=false
					else:
						bounds=bounds.expand(screen)
	return bounds

func fit_board() -> void:
	# Camera zoom is a vertical world size. Shift the camera pivot so the
	# battlefield fits the *uncovered* canvas rather than the full window.
	camera.pivot=world.board_center()
	camera.zoom_size=23.0
	camera.update_pose()
	var area := playable_screen()
	var b := projected_board()
	var ratio := maxf(b.size.x/area.size.x,b.size.y/area.size.y)
	camera.zoom_size=clampf(camera.zoom_size*ratio*1.018,10.0,37.0)
	camera.update_pose()
	b=projected_board()
	var delta := b.get_center()-area.get_center()
	var step := float(camera.zoom_size)/get_viewport().get_visible_rect().size.y
	var right := Vector3(cos(camera.yaw),0,-sin(camera.yaw))
	var back := Vector3(sin(camera.yaw),0,cos(camera.yaw))
	camera.pivot+=right*delta.x*step+back*delta.y*step/maxf(.1,sin(camera.tilt))
	camera.update_pose()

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
			projectile.scale=Vector3.ONE*(.72 if str(attacker["look"]["equipment"]["weapon"])=="crossbow" else 1.0)
			projectile.position=p.lerp(q,t)+Vector3(0,sin(t*PI)*.30,0)
			if projectile.position.distance_to(q)>.01:
				projectile.look_at(q,Vector3.UP)

func update_marks() -> void:
	world.clear_marks()
	for h: Vector2i in reach:
		world.mark(h,Color("#8cb7d0"))
	for h: Vector2i in targets:
		world.mark(h,Color("#ed9075"))
	if reach.has(hover):
		world.show_route(reach[hover]["path"],int(reach[hover]["cost"]))
		for raw: Array in reach[hover]["path"]:
			world.mark(world.cell(raw),Color("#e2c17e"))
	else:
		world.show_route([],0)
		if world.tiles.has(hover) and not targets.has(hover):
			world.mark(hover,Color("#b8b9a3"))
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
	status.text=HudText.phase_line(state)
	var u: Dictionary=by_id.get(int(state["selected"]),{})
	selected_text.text=HudText.unit_card(u)
	var enemy := unit_at(hover)
	if targets.has(hover):
		target_text.text=HudText.attack_preview(enemy,targets[hover])
	elif not enemy.is_empty() and enemy["side"]=="enemy":
		target_text.text=HudText.unavailable_target(enemy)
	elif reach.has(hover):
		target_text.text=HudText.route_cost(reach[hover]["cost"])
	else:
		target_text.text="Наведи на бойца или гекс"
	if world.terrain.has(hover):
		var kind: String=world.terrain[hover]
		var rule: Dictionary=state.get("terrain_rules",{}).get(kind,{})
		if not rule.is_empty():
			var terrain_text := str(rule["name"])
			if rule["passable"]:
				terrain_text+=" · %d ОД"%int(rule["cost"])
				if int(rule["defense"])!=0:
					terrain_text+=" · защита %+d"%int(rule["defense"])
				if int(rule["attack"])!=0:
					terrain_text+=" · атака %+d"%int(rule["attack"])
			else:
				terrain_text+=" · непроходимо"
			if rule["blocks_sight"]:
				terrain_text+="\nБлокирует линию выстрела"
			target_text.text+="\n"+terrain_text
	log_text.text="\n".join(PackedStringArray(state["log"]))
	for b: Button in action_buttons:
		b.disabled=not bool(state["ready"])
	action_buttons[-1].disabled=state["result"]!=null
	result_text.text=HudText.result_line(state)
	guide.text="ЛКМ — выбор / путь / атака     WASD — камера     Колесо — масштаб     СКМ — сдвиг     Shift+СКМ / Q E — поворот     Home — всё поле"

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
		if workshop_ui.visible:
			workshop_ui.request("workshop_cancel")
		elif paused and not state.is_empty() and client.process_id>=0:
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
			KEY_HOME: fit_board()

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
		var edited: Dictionary=by_id[0]
		if edited["look"]["equipment"]["armor"]!="plate" or edited["look"]["equipment"]["weapon"]!="sword" or edited["look"]["appearance"]["skin"]!="deep":
			push_error("Workshop changes did not transfer to battle")
			get_tree().quit(1)
			return
		print("GODOT_WORKSHOP_OK: weighted skeleton, animation, option selection, apply to battle")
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
		if world.decor_batches.size()<4 or not world.tiles[h].material_override is ShaderMaterial:
			push_error("Terrain texture or batched scenery missing")
			get_tree().quit(1)
			return
		hover=h
		update_marks()
		update_hud()
		if not is_instance_valid(world.route_label) or not world.route_label.text.ends_with(" ОД"):
			push_error("Route preview did not create a cost label")
			get_tree().quit(1)
			return
		smoke_stage=1
		# Container sizes are finalized on the next frame. Verify the
		# exact regression from 0.1.0 before recording the screenshot.
		await get_tree().process_frame
		await get_tree().process_frame
		if not verify_hud_layout():
			get_tree().quit(1)
			return
		var board_rect := projected_board()
		var safe_rect := playable_screen().grow(2.0)
		if not safe_rect.encloses(board_rect):
			push_error("Board framing overlaps HUD: board=%s allowed=%s"%[board_rect,safe_rect])
			get_tree().quit(1)
			return
		if "--capture" in OS.get_cmdline_user_args():
			await RenderingServer.frame_post_draw
			var img := get_viewport().get_texture().get_image()
			var path := ProjectSettings.globalize_path("res://../godot-3d-smoke.png").simplify_path()
			if img.is_empty() or img.save_png(path)!=OK:
				push_error("3D screenshot failed")
				get_tree().quit(1)
				return
			log_capture_preview(img,"BATTLE")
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
		if int(fx.seen.get("step",0))<1 or int(fx.seen.get("guard",0))<1:
			push_error("Missing real movement / stance FX events")
			get_tree().quit(1)
			return
		print("GODOT_VISUAL_SMOKE_OK: terrain shader, batched scenery, route and authoritative FX")
		smoke_stage=3
		if "--capture" in OS.get_cmdline_user_args():
			await RenderingServer.frame_post_draw
			var img := get_viewport().get_texture().get_image()
			var path := ProjectSettings.globalize_path("res://../godot-combat-fx-smoke.png").simplify_path()
			if img.is_empty() or img.save_png(path)!=OK:
				push_error("Combat FX screenshot failed")
				get_tree().quit(1)
				return
			log_capture_preview(img,"FX")
		client.send("end_turn")
	elif smoke_stage==3 and int(state["round"])>=2 and state["ready"]:
		print("GODOT_3D_SMOKE_OK: board, camera pick, move, defense, enemy phase")
		get_tree().quit()

func verify_hud_layout() -> bool:
	var header_rect := header_panel.get_global_rect()
	var title_rect := header_title.get_global_rect()
	var status_rect := status.get_global_rect()
	var sidebar_rect := sidebar_panel.get_global_rect()
	var title_width := header_title.get_theme_font("font").get_string_size(
		header_title.text,HORIZONTAL_ALIGNMENT_LEFT,-1,header_title.get_theme_font_size("font_size")).x
	var title_fits := title_rect.size.x + 1.0 >= title_width
	if header_rect.size.y > 84.0 or header_rect.end.y > sidebar_rect.position.y or not title_fits or header_title.get_line_count()!=1 or status.get_line_count()!=1 or title_rect.end.x > status_rect.position.x + 1.0 or title_rect.end.y > header_rect.end.y + 1.0 or sidebar_rect.end.y > get_viewport().get_visible_rect().end.y:
		push_error("HUD layout regression: header=%s title=%s status=%s sidebar=%s text_width=%s lines=%s/%s" % [header_rect,title_rect,status_rect,sidebar_rect,title_width,header_title.get_line_count(),status.get_line_count()])
		return false
	if not ("v"+game_version in header_title.text and "v"+game_version in menu_title.text and "v"+game_version in get_window().title):
		push_error("Version missing from the header, main menu or window title")
		return false
	if not status.text.begins_with("Раунд 1  ·") or not status.text.ends_with("карта 42") or ".0" in selected_text.text or "HP 50/50" not in selected_text.text:
		push_error("HUD number formatting regression: %s / %s" % [status.text,selected_text.text])
		return false
	print("GODOT_HUD_LAYOUT_OK: title %s, header height %d, %s" % [header_title.text,int(header_rect.size.y),status.text])
	return true
