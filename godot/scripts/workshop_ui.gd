extends Control
## The preview has its own 3D world, but uses the exact combat Fighter class.
const Fighter = preload("res://scripts/fighter.gd")
const HudText = preload("res://scripts/hud_text.gd")
signal action(op: String, values: Dictionary)
var roster: ItemList
var fields: VBoxContainer
var controls: Dictionary={}
var detail: Label
var notice: Label
var viewport: SubViewport
var stage: Node3D
var model
var panel: VBoxContainer
var current: Dictionary={}
var preview_mode := "idle"
var yaw := .30
var actions: Array[Button]=[]
var waiting := false

func title(parent: Control, value: String, size: int=16, color: Color=Color("#e7e0cf")) -> Label:
	var item := Label.new()
	item.text=value
	item.add_theme_font_size_override("font_size",size)
	item.add_theme_color_override("font_color",color)
	parent.add_child(item)
	return item

func box_style(color: Color) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color=color
	s.border_color=Color("#76694d")
	s.set_border_width_all(1)
	s.set_corner_radius_all(8)
	s.content_margin_left=12
	s.content_margin_right=12
	s.content_margin_top=12
	s.content_margin_bottom=12
	return s

func column(parent: Control, min_width: float=0.0) -> VBoxContainer:
	var outer := PanelContainer.new()
	outer.custom_minimum_size.x=min_width
	outer.add_theme_stylebox_override("panel",box_style(Color("#242d29")))
	parent.add_child(outer)
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation",10)
	outer.add_child(col)
	return col

func button(parent: Control, value: String, call: Callable, tracked: bool=false) -> Button:
	var item := Button.new()
	item.text=value
	item.custom_minimum_size.y=34
	item.size_flags_horizontal=Control.SIZE_EXPAND_FILL
	item.pressed.connect(call)
	parent.add_child(item)
	if tracked:
		actions.append(item)
	return item

func request(op: String, values: Dictionary={}) -> void:
	if waiting:
		return
	set_waiting(true)
	action.emit(op,values)

func set_waiting(value: bool) -> void:
	waiting=value
	for btn: Button in actions:
		btn.disabled=value
	for key: String in controls:
		var field: Dictionary=controls[key]
		field["control"].disabled=value or not bool(field["editable"])
	roster.mouse_filter=Control.MOUSE_FILTER_IGNORE if value else Control.MOUSE_FILTER_STOP

func _ready() -> void:
	var bg := ColorRect.new()
	bg.color=Color("#151d1b")
	add_child(bg)
	bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var margin := MarginContainer.new()
	add_child(margin)
	margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	for edge: String in ["left","right","top","bottom"]:
		margin.add_theme_constant_override("margin_"+edge,18)
	var root := VBoxContainer.new()
	root.add_theme_constant_override("separation",12)
	margin.add_child(root)
	var heading := HBoxContainer.new()
	root.add_child(heading)
	var headline := title(heading,"РЕДАКТОР БОЙЦОВ",30,Color("#e4c27a"))
	headline.size_flags_horizontal=Control.SIZE_EXPAND_FILL
	button(heading,"Отмена [Esc]",func(): request("workshop_cancel"),true).size_flags_horizontal=Control.SIZE_SHRINK_END
	button(heading,"Применить",func(): request("workshop_apply"),true).size_flags_horizontal=Control.SIZE_SHRINK_END
	var row := HBoxContainer.new()
	row.size_flags_vertical=Control.SIZE_EXPAND_FILL
	row.add_theme_constant_override("separation",12)
	root.add_child(row)
	var left := column(row,245)
	title(left,"ОТРЯДЫ",15,Color("#c6af7c"))
	roster=ItemList.new()
	roster.size_flags_vertical=Control.SIZE_EXPAND_FILL
	roster.add_theme_constant_override("v_separation",10)
	roster.item_selected.connect(func(index: int): request("workshop_select",{"index":index}))
	left.add_child(roster)
	notice=title(left,"",14,Color("#cabd9b"))
	notice.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
	var middle := column(row,360)
	middle.get_parent().size_flags_horizontal=Control.SIZE_EXPAND_FILL
	var viewport_box := SubViewportContainer.new()
	viewport_box.stretch=true
	viewport_box.custom_minimum_size=Vector2(320,340)
	viewport_box.size_flags_vertical=Control.SIZE_EXPAND_FILL
	middle.add_child(viewport_box)
	viewport=SubViewport.new()
	viewport.own_world_3d=true
	viewport.size=Vector2i(560,620)
	viewport.render_target_update_mode=SubViewport.UPDATE_DISABLED
	viewport_box.add_child(viewport)
	stage=Node3D.new()
	viewport.add_child(stage)
	var environment := WorldEnvironment.new()
	environment.environment=Environment.new()
	environment.environment.background_mode=Environment.BG_COLOR
	environment.environment.background_color=Color("#303b35")
	environment.environment.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
	environment.environment.ambient_light_color=Color("#d6e3e1")
	environment.environment.ambient_light_energy=.62
	stage.add_child(environment)
	var sun := DirectionalLight3D.new()
	sun.light_color=Color("#ffe0b0")
	sun.light_energy=1.05
	sun.rotation_degrees=Vector3(-38,-28,0)
	sun.shadow_enabled=true
	stage.add_child(sun)
	var rim := DirectionalLight3D.new()
	rim.light_color=Color("#b4d1df")
	rim.light_energy=.42
	rim.rotation_degrees=Vector3(-22,135,0)
	stage.add_child(rim)
	var pedestal := MeshInstance3D.new()
	var cylinder := CylinderMesh.new()
	cylinder.top_radius=.86
	cylinder.bottom_radius=.98
	cylinder.height=.14
	cylinder.radial_segments=12
	pedestal.mesh=cylinder
	var material := StandardMaterial3D.new()
	material.albedo_color=Color("#625d4d")
	material.roughness=.95
	pedestal.material_override=material
	pedestal.position.y=-.07
	stage.add_child(pedestal)
	var cam := Camera3D.new()
	stage.add_child(cam)
	cam.position=Vector3(0,1.6,4.8)
	cam.look_at(Vector3(0,1.03,0))
	cam.projection=Camera3D.PROJECTION_ORTHOGONAL
	cam.size=2.65
	cam.current=true
	var rotate := HBoxContainer.new()
	middle.add_child(rotate)
	button(rotate,"↶ Повернуть",func(): rotate_model(-.45))
	button(rotate,"Повернуть ↷",func(): rotate_model(.45))
	var modes := HBoxContainer.new()
	middle.add_child(modes)
	button(modes,"Покой",func(): change_mode("idle"))
	button(modes,"Бег",func(): change_mode("walk"))
	button(modes,"Атака",func(): change_mode("attack"))
	button(modes,"Стойка",func(): change_mode("guard"))
	detail=title(middle,"",16)
	detail.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
	var right := column(row,365)
	title(right,"ВНЕШНОСТЬ И ЭКИПИРОВКА",15,Color("#c6af7c"))
	var scroll := ScrollContainer.new()
	scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
	scroll.size_flags_vertical=Control.SIZE_EXPAND_FILL
	right.add_child(scroll)
	fields=VBoxContainer.new()
	fields.add_theme_constant_override("separation",7)
	fields.size_flags_horizontal=Control.SIZE_EXPAND_FILL
	scroll.add_child(fields)
	var tools := HBoxContainer.new()
	right.add_child(tools)
	button(tools,"Случайно",func(): request("workshop_randomize"),true)
	button(tools,"Сбросить",func(): request("workshop_reset"),true)
	hide()

func rotate_model(amount: float) -> void:
	yaw+=amount
	if is_instance_valid(model):
		model.angle=yaw

func change_mode(mode: String) -> void:
	preview_mode=mode
	if is_instance_valid(model):
		model.set_preview_mode(mode)

func show_data(data: Dictionary, message: String="") -> void:
	current=data
	show()
	viewport.render_target_update_mode=SubViewport.UPDATE_ALWAYS
	roster.clear()
	for slot: Dictionary in data["slots"]:
		var side := "Союзник · " if slot["side"]=="player" else "Враг · "
		roster.add_item(side+str(slot["name"]))
		roster.set_item_custom_fg_color(roster.item_count-1,Color("#9fbfdd") if slot["side"]=="player" else Color("#dfa08c"))
	roster.select(int(data["selected"]))
	for child: Node in fields.get_children():
		fields.remove_child(child)
		child.queue_free()
	controls.clear()
	for field: Dictionary in data["fields"]:
		var key := str(field["key"])
		var field_title := title(fields,str(field["name"]),14,Color("#c6c9b8"))
		if not field["editable"]:
			field_title.text+="  •  заблокировано"
		var option := OptionButton.new()
		option.size_flags_horizontal=Control.SIZE_EXPAND_FILL
		option.custom_minimum_size.y=32
		fields.add_child(option)
		for choice: Dictionary in field["choices"]:
			option.add_item(str(choice["label"]))
			var index := option.item_count-1
			option.set_item_metadata(index,str(choice["key"]))
			if choice["key"]==field["value"]:
				option.select(index)
		option.item_selected.connect(func(index: int): request("workshop_set",{"field":key,"value":option.get_item_metadata(index)}))
		controls[key]={"control":option,"editable":field["editable"]}
	var unit: Dictionary=data["unit"]
	if is_instance_valid(model):
		stage.remove_child(model)
		model.queue_free()
	model=Fighter.new()
	stage.add_child(model)
	model.build(unit,true)
	model.angle=yaw
	model.rig.rotation.y=yaw
	model.set_preview_mode(preview_mode)
	detail.text=HudText.unit_card(unit)+"\nВес: %d   •   Атака: %d%%"%[int(unit["weight"]),int(unit["hit"])]
	notice.text=("Только внешность: экипировка и прочность сохранены." if data["locked"] else "Комплекты для следующего нового боя.")+"\nИзменено бойцов: %d"%int(data["edited"])
	if not message.is_empty():
		notice.text+="\n"+message
	set_waiting(false)

func close_editor() -> void:
	hide()
	viewport.render_target_update_mode=SubViewport.UPDATE_DISABLED
	if is_instance_valid(model):
		stage.remove_child(model)
		model.queue_free()
		model=null
	current.clear()
	set_waiting(false)

func _unhandled_input(event: InputEvent) -> void:
	if visible and event is InputEventKey and event.pressed and event.keycode==KEY_ESCAPE and not event.echo:
		request("workshop_cancel")
		get_viewport().set_input_as_handled()
