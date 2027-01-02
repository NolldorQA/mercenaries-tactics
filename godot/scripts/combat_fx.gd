extends Node3D
## One-shot visuals consumed from structured authoritative core events.
## Bounded pool of short-lived MultiMesh bursts, no combat RNG or raycasts.
const MAX_ACTIVE := 26
var active: Array[Dictionary]=[]
var last_seq := -1
var seen: Dictionary={}
var spark_mesh: BoxMesh
var dust_mesh: SphereMesh
var last_label := ""

func _ready() -> void:
	spark_mesh=BoxMesh.new()
	spark_mesh.size=Vector3(.025,.11,.025)
	dust_mesh=SphereMesh.new()
	dust_mesh.radial_segments=5
	dust_mesh.rings=2
	dust_mesh.radius=.085
	dust_mesh.height=.14

func reset() -> void:
	for entry in active:
		entry["node"].queue_free()
	active.clear()
	seen.clear()
	# seq increments across fights, including when the editor is used.
	last_label=""

func accept(events: Array, world, fighters: Dictionary) -> void:
	for event: Dictionary in events:
		var seq := int(event.get("seq",-1))
		if seq<=last_seq:
			continue
		last_seq=seq
		var h: Vector2i=world.cell(event["hex"])
		if not world.tiles.has(h):
			continue
		var p: Vector3=world.position_for(h)
		var kind := str(event["kind"])
		seen[kind]=int(seen.get(kind,0))+1
		if event.get("reaction",false) and fighters.has(int(event.get("actor",-1))):
			fighters[int(event["actor"])].trigger_reaction(p)
		match kind:
			"hit","crit":
				var armor := int(event.get("armor_damage",0))
				var hp := int(event.get("damage",0))
				var text_value := ("КРИТ  " if kind=="crit" else "")+"−%d HP"%hp
				if armor>0:
					text_value+="\n%s −%d"%["Шлем" if event.get("location")=="head" else "Броня",armor]
				if event.get("armor_broken",false):
					text_value+=" · разбит"
				var hit_p := p+Vector3(0,1.33 if event.get("location")=="head" else .92,0)
				burst(hit_p,Color("#f7d58c") if armor>0 else Color("#d9a07e"),12 if kind=="crit" else 8,true,seq)
				text_pop(p+Vector3(0,2.54,0),text_value,Color("#f5d594") if kind=="crit" else Color("#ffb6a1"),1.14)
			"miss":
				text_pop(p+Vector3(0,2.54,0),"Промах",Color("#d5d8cb"),.90)
			"guard":
				burst(p+Vector3(0,.10,0),Color("#b3d7e0"),8,false,seq)
				text_pop(p+Vector3(0,2.54,0),"Стойка",Color("#b4dcea"),.95)
			"step":
				burst(p+Vector3(0,.08,0),Color("#b8ab80"),6,false,seq)
			"panic","waver":
				var text_value := "БЕЖИТ!" if int(event.get("morale",0))==-3 else ("Сломлен" if int(event.get("morale",0))==-2 else "Дрогнул")
				text_pop(p+Vector3(0,2.59,0),text_value,Color("#ffa681"),1.12)
			"rally":
				text_pop(p+Vector3(0,2.59,0),"Боевой дух ↑",Color("#b7d5a0"),1.0)
			"death":
				burst(p+Vector3(0,.24,0),Color("#a39578"),6,false,seq)
			_:
				pass

func track(entry: Dictionary) -> void:
	if active.size()>=MAX_ACTIVE:
		var old: Dictionary=active.pop_front()
		old["node"].queue_free()
	active.append(entry)

func text_pop(p: Vector3,value: String,tint: Color,life: float) -> void:
	var label := Label3D.new()
	label.text=value
	label.font_size=32
	label.pixel_size=.011
	label.billboard=BaseMaterial3D.BILLBOARD_ENABLED
	label.outline_size=8
	label.modulate=tint
	label.no_depth_test=true
	add_child(label)
	label.global_position=p
	last_label=value
	track({"node":label,"kind":"label","p":p,"age":0.0,"life":life,"color":tint})

func burst(p: Vector3,tint: Color,count: int,metal: bool,seed_value: int) -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed=seed_value*7919+17
	var transforms: Array[Vector3]=[]
	var orientations: Array[float]=[]
	for i in count:
		var a := rng.randf_range(0,TAU)
		var speed := rng.randf_range(.45,1.6) if metal else rng.randf_range(.28,.72)
		transforms.append(Vector3(cos(a)*speed,rng.randf_range(.65,1.6) if metal else rng.randf_range(.16,.56),sin(a)*speed))
		orientations.append(a)
	var multi := MultiMesh.new()
	multi.transform_format=MultiMesh.TRANSFORM_3D
	multi.mesh=spark_mesh if metal else dust_mesh
	multi.instance_count=count
	var item := MultiMeshInstance3D.new()
	item.multimesh=multi
	var material := StandardMaterial3D.new()
	material.albedo_color=tint
	material.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
	material.transparency=BaseMaterial3D.TRANSPARENCY_ALPHA
	item.material_override=material
	item.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(item)
	item.global_position=p
	for i in count:
		multi.set_instance_transform(i,Transform3D(Basis.IDENTITY,Vector3.ZERO))
	track({"node":item,"kind":"burst","p":p,"age":0.0,"life":.40 if metal else .55,
		"color":tint,"velocities":transforms,"angles":orientations,"metal":metal})

func _process(delta: float) -> void:
	for i in range(active.size()-1,-1,-1):
		var entry: Dictionary=active[i]
		entry["age"]=float(entry["age"])+delta
		var t := float(entry["age"])/float(entry["life"])
		if t>=1.0:
			entry["node"].queue_free()
			active.remove_at(i)
			continue
		if entry["kind"]=="label":
			var label: Label3D=entry["node"]
			label.global_position=entry["p"]+Vector3(0,.56*t,0)
			var tint: Color=entry["color"]
			tint.a=1.0-smoothstep(.64,1.0,t)
			label.modulate=tint
			label.outline_modulate=Color(0,0,0,tint.a)
		else:
			var item: MultiMeshInstance3D=entry["node"]
			var mat := item.material_override as StandardMaterial3D
			var tint: Color=entry["color"]
			tint.a=1.0-t
			mat.albedo_color=tint
			for j in item.multimesh.instance_count:
				var velocity: Vector3=entry["velocities"][j]
				var secs := float(entry["age"])
				var displacement := velocity*secs
				displacement.y-=secs*secs*(2.8 if entry["metal"] else .32)
				displacement.y=maxf(-.45,displacement.y)
				var scale_value := (1.0-t*.83) if entry["metal"] else (.65+t*.68)
				var basis := Basis(Vector3.UP,float(entry["angles"][j])).scaled(Vector3.ONE*scale_value)
				item.multimesh.set_instance_transform(j,Transform3D(basis,displacement))
