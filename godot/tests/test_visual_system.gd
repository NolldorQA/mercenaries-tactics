extends SceneTree
## Headless resource/FX checks. The integration smoke also renders
## the actual Godot game and exercises the real Python protocol.
const World = preload("res://scripts/hex_world.gd")
const Motion = preload("res://scripts/weapon_motion.gd")
const Gear = preload("res://scripts/equipment_visuals.gd")
const FX = preload("res://scripts/combat_fx.gd")

func _initialize() -> void:
	run.call_deferred()

func fail(message: String) -> void:
	push_error(message)
	quit(1)

func run() -> void:
	var stage := Node3D.new()
	root.add_child(stage)
	var world := World.new()
	stage.add_child(world)
	var entries: Array=[]
	var kinds: Array=["plain","forest","hill","swamp","rock"]
	for i in kinds.size():
		entries.append({"hex":[i,0],"terrain":kinds[i]})
	world.build(entries,[5,1],42)
	if world.tiles.size()!=5 or world.decor_batches.size()<5:
		fail("Visual terrain missing tiles/batches")
		return
	for i in 5:
		var h := Vector2i(i,0)
		var tile: MeshInstance3D=world.tiles[h]
		if not tile.material_override is ShaderMaterial or tile.mesh.get_surface_count()!=1:
			fail("Tile does not use shared painted terrain shader/mesh")
			return
		if not is_equal_approx(tile.position.y,world.height_at(h)):
			fail("Visual height diverged from picking height")
			return
	var grass_transform: Transform3D=world.decor_batches["grass"].multimesh.get_instance_transform(0)
	world.build(entries,[5,1],42)
	if world.decor_batches["grass"].multimesh.get_instance_transform(0)!=grass_transform:
		fail("Decoration seed is not deterministic")
		return
	world.show_route([[0,0],[1,0],[2,0]],4)
	if not is_instance_valid(world.route_label) or world.route_label.text!="4 ОД":
		fail("Route label missing")
		return
	world.show_route([],0)
	if world.route_root.get_child_count()!=0:
		fail("Stale path preview")
		return
	var profiles: Dictionary={}
	for key: String in Motion.PROFILES:
		var t := .60 if key in ["bow","crossbow"] else .45
		var p := Motion.sample(key,t)
		var signature := str(p["right"])+str(p["spine"])+str(p["hand"])
		if profiles.has(signature) or Motion.sample(key,1.0)["right"]!=Motion.REST_R:
			fail("Weapon profile not distinct or fails to recover: "+key)
			return
		profiles[signature]=key
	if float(Motion.sample("bow",.43)["draw"])<=.50 or float(Motion.sample("bow",.60)["draw"])!=0.0:
		fail("Bow string release not synchronized")
		return
	for key: String in ["sword","axe","spear","dagger","cleaver"]:
		if Gear.prism(Gear.blade_outline(key),.05).get_surface_count()!=1:
			fail("Missing blade mesh: "+key)
			return
	for key: String in ["round","kite","heater"]:
		if Gear.prism(Gear.shield_outline(key),.06).get_surface_count()!=1:
			fail("Missing shield mesh: "+key)
			return
	for key: String in ["cloth","mail","leather","plate","padded"]:
		var tex := Gear.material_texture(key)
		if tex.get_width()!=64 or tex.get_height()!=64 or Gear.material_texture(key)!=tex:
			fail("Texture cache failed")
			return
	var fx := FX.new()
	stage.add_child(fx)
	var hit: Dictionary={"seq":1,"kind":"crit","hex":[2,0],"actor":0,"target":100,"damage":14,"armor_damage":7,"location":"head","armor_broken":true}
	fx.accept([hit],world,{})
	if fx.active.size()!=2 or "−14 HP" not in fx.last_label or "Шлем −7" not in fx.last_label:
		fail("Impact does not present exact structured core values")
		return
	fx.accept([hit],world,{})
	if fx.active.size()!=2 or int(fx.seen["crit"])!=1:
		fail("FX duplicate not suppressed")
		return
	fx.accept([{"seq":2,"kind":"miss","hex":[2,0]}],world,{})
	if fx.last_label!="Промах" or fx.active.size()!=3:
		fail("Miss feedback incorrect")
		return
	fx._process(2.0)
	if not fx.active.is_empty():
		fail("Expired effects are not released")
		return
	print("GODOT_VISUAL_SYSTEM_OK: deterministic terrain, route, 8 profiles, 8 silhouettes, cached textures, one-shot combat FX")
	stage.queue_free()
	await process_frame
	quit(0)
