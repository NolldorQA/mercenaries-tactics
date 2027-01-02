extends Node3D
## Original painted-tabletop presentation, aligned to the authoritative odd-r hex map.
const R := 0.94
const W := sqrt(3.0) * R
const HEIGHT := {"plain":0.0, "forest":0.10, "hill":0.48, "swamp":-0.08, "rock":0.32}
const COLORS := {"plain":Color("#6f8052"), "forest":Color("#4a6041"), "hill":Color("#967f59"), "swamp":Color("#496f68"), "rock":Color("#767268")}
const BIOME := {"plain":0,"forest":1,"hill":2,"swamp":3,"rock":4}
const TerrainShader = preload("res://shaders/terrain.gdshader")
const MarkShader = preload("res://shaders/tactical_mark.gdshader")

var tiles: Dictionary = {}
var highlights: Dictionary = {}
var terrain: Dictionary = {}
var board_size := Vector2i(15,11)
var terrain_root: Node3D
var highlight_root: Node3D
var route_root: Node3D
var materials: Dictionary = {}
var terrain_materials: Dictionary = {}
var mark_materials: Dictionary = {}
var terrain_meshes: Dictionary = {}
var decor_batches: Dictionary = {}
var decor_transforms: Dictionary = {}
var decor_colors: Dictionary = {}
var route_signature := ""
var overlay_mesh: ArrayMesh
var route_label: Label3D

static func cell(raw: Array) -> Vector2i:
	return Vector2i(int(raw[0]), int(raw[1]))

static func center(h: Vector2i) -> Vector3:
	return Vector3(W*(float(h.x)+0.5*float(h.y&1)),0.0,1.5*R*float(h.y))

static func axial(h: Vector2i) -> Vector2i:
	return Vector2i(h.x-(h.y>>1),h.y)

static func distance(a: Vector2i,b: Vector2i) -> int:
	var q := axial(a)-axial(b)
	return (absi(q.x)+absi(q.y)+absi(q.x+q.y))>>1

func height_at(h: Vector2i) -> float:
	return float(HEIGHT.get(terrain.get(h,"plain"),0.0))

func position_for(h: Vector2i) -> Vector3:
	var p := center(h)
	p.y = height_at(h) + 0.025
	return p

func board_center() -> Vector3:
	return (center(Vector2i.ZERO)+center(board_size-Vector2i.ONE))*0.5

func material(color: Color) -> StandardMaterial3D:
	if not materials.has(color):
		var m := StandardMaterial3D.new()
		m.albedo_color=color
		m.roughness=.94
		materials[color]=m
	return materials[color]

func mesh_at(parent: Node3D, mesh: Mesh, pos: Vector3, mat: Material) -> MeshInstance3D:
	var item := MeshInstance3D.new()
	item.mesh=mesh
	item.material_override=mat
	item.position=pos
	parent.add_child(item)
	return item

func surface_material(kind: String) -> ShaderMaterial:
	if not terrain_materials.has(kind):
		var m := ShaderMaterial.new()
		m.shader=TerrainShader
		m.set_shader_parameter("base_color",COLORS[kind])
		m.set_shader_parameter("biome",BIOME[kind])
		terrain_materials[kind]=m
	return terrain_materials[kind]

func tactical_material(color: Color) -> ShaderMaterial:
	if not mark_materials.has(color):
		var m := ShaderMaterial.new()
		m.shader=MarkShader
		m.set_shader_parameter("tint",color)
		mark_materials[color]=m
	return mark_materials[color]

func corner(i: int, radius: float, y: float) -> Vector3:
	var a := float(i)*TAU/6.0
	return Vector3(sin(a)*radius,y,cos(a)*radius)

func triangle(s: SurfaceTool, a: Vector3,b: Vector3,c: Vector3, normal: Vector3, color: Color) -> void:
	for v in [a,b,c]:
		s.set_color(color)
		s.set_normal(normal)
		s.add_vertex(v)

func tile_mesh(kind: String) -> ArrayMesh:
	if terrain_meshes.has(kind):
		return terrain_meshes[kind]
	var s := SurfaceTool.new()
	s.begin(Mesh.PRIMITIVE_TRIANGLES)
	var top := R*.955
	var edge := R*.991
	var bottom := -.46-float(HEIGHT[kind])
	for i in 6:
		var a := corner(i,top,0)
		var b := corner(i+1,top,0)
		var c := corner(i,edge,-.06)
		var d := corner(i+1,edge,-.06)
		var e := corner(i,edge,bottom)
		var f := corner(i+1,edge,bottom)
		triangle(s,Vector3.ZERO,b,a,Vector3.UP,Color.WHITE)
		var outward := Vector3(a.x+b.x,0,a.z+b.z).normalized()
		var bevel := (outward+Vector3.UP).normalized()
		triangle(s,a,b,c,bevel,Color(.83,.82,.75))
		triangle(s,b,d,c,bevel,Color(.83,.82,.75))
		triangle(s,c,d,e,outward,Color(.56,.49,.37))
		triangle(s,d,f,e,outward,Color(.56,.49,.37))
	terrain_meshes[kind]=s.commit()
	return terrain_meshes[kind]

func make_overlay() -> ArrayMesh:
	var s := SurfaceTool.new()
	s.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in 6:
		var a := corner(i,R*.915,0)
		var b := corner(i+1,R*.915,0)
		var c := corner(i,R*.845,0)
		var d := corner(i+1,R*.845,0)
		triangle(s,Vector3.ZERO,d,c,Vector3.UP,Color(1,1,1,.16))
		triangle(s,c,b,a,Vector3.UP,Color(1,1,1,.90))
		triangle(s,c,d,b,Vector3.UP,Color(1,1,1,.90))
	return s.commit()

func build(entries: Array, dimensions: Array, seed_value: int) -> void:
	for old: Node3D in [terrain_root,highlight_root,route_root]:
		if is_instance_valid(old):
			remove_child(old)
			old.queue_free()
	terrain_root=Node3D.new()
	terrain_root.name="Terrain"
	add_child(terrain_root)
	highlight_root=Node3D.new()
	highlight_root.name="TacticalMarks"
	add_child(highlight_root)
	route_root=Node3D.new()
	route_root.name="RoutePreview"
	add_child(route_root)
	route_signature=""
	route_label=null
	tiles.clear()
	highlights.clear()
	terrain.clear()
	decor_batches.clear()
	decor_transforms.clear()
	decor_colors.clear()
	board_size=cell(dimensions)
	if overlay_mesh==null:
		overlay_mesh=make_overlay()
	var rng := RandomNumberGenerator.new()
	rng.seed=seed_value
	for entry in entries:
		var h := cell(entry["hex"])
		var kind := str(entry["terrain"])
		terrain[h]=kind
		var p := center(h)
		p.y=height_at(h)
		var base := mesh_at(terrain_root,tile_mesh(kind),p,surface_material(kind))
		tiles[h]=base
		var cap := mesh_at(highlight_root,overlay_mesh,p+Vector3(0,.035,0),tactical_material(Color("#d1a34d")))
		cap.visible=false
		cap.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		highlights[h]=cap
		populate_tile(p,kind,rng)
	finish_decor()
	# A dark earth base frames the interactive tiles like a miniature battlefield.
	var ground := BoxMesh.new()
	ground.size=Vector3(W*float(board_size.x)+1.45,.24,1.5*R*float(board_size.y)+1.25)
	mesh_at(terrain_root,ground,board_center()+Vector3(0,-.62,0),material(Color("#443c2f")))
	var plinth := BoxMesh.new()
	plinth.size=ground.size+Vector3(.28,.07,.28)
	mesh_at(terrain_root,plinth,board_center()+Vector3(0,-.85,0),material(Color("#272b25")))

func add_decor(key: String, p: Vector3, scale_value: Vector3, yaw: float, color: Color) -> void:
	if not decor_transforms.has(key):
		decor_transforms[key]=[]
		decor_colors[key]=[]
	decor_transforms[key].append(Transform3D(Basis(Vector3.UP,yaw).scaled(scale_value),p))
	decor_colors[key].append(color)

func populate_tile(p: Vector3,kind: String,rng: RandomNumberGenerator) -> void:
	# Keep the playable center open. Small accents and trunks stay at edges.
	var grass_count := 4 if kind=="plain" or kind=="hill" else 2
	for i in grass_count:
		var a := rng.randf_range(0,TAU)
		var at := p+Vector3(sin(a)*.68,0,cos(a)*.68)
		var sc := rng.randf_range(.65,1.3)
		var tint := Color("#a6a36b") if kind=="hill" else Color("#748d51")
		if kind=="swamp":
			tint=Color("#829176")
		add_decor("grass",at,Vector3.ONE*sc,rng.randf_range(0,TAU),tint.lightened(rng.randf_range(0,.19)))
	if kind=="forest":
		for i in 2:
			var a := (float(i)*PI)+rng.randf_range(-.35,.35)
			var at := p+Vector3(cos(a)*.61,0,sin(a)*.61)
			var size := rng.randf_range(.78,1.02)
			add_decor("trunk",at+Vector3(0,.30*size,0),Vector3.ONE*size,a,Color("#74533b"))
			if rng.randf()>.48:
				add_decor("pine",at+Vector3(0,.70*size,0),Vector3.ONE*size,a,Color("#466742"))
				add_decor("pine",at+Vector3(0,1.02*size,0),Vector3(.70,.72,.70)*size,a,Color("#607b4b"))
			else:
				add_decor("crown",at+Vector3(0,.79*size,0),Vector3.ONE*size,a,Color("#496942"))
				add_decor("crown",at+Vector3(.15,.93,-.09)*size,Vector3.ONE*size*.68,a,Color("#6a8450"))
	elif kind=="rock":
		for i in 3:
			var a := float(i)*TAU/3.0+rng.randf_range(-.20,.20)
			var at := p+Vector3(sin(a)*.32,.24,cos(a)*.32)
			add_decor("rock",at,Vector3(rng.randf_range(.75,1.22),rng.randf_range(.78,1.35),.92),a,Color("#aaa69a").darkened(rng.randf_range(0,.22)))
	elif kind=="swamp":
		for i in 3:
			var a := float(i)*TAU/3.0+rng.randf_range(-.25,.25)
			add_decor("reed",p+Vector3(sin(a)*.64,.16,cos(a)*.64),Vector3.ONE*rng.randf_range(.65,1.08),a,Color("#80915b"))
	else:
		var a := rng.randf_range(0,TAU)
		add_decor("pebble",p+Vector3(sin(a)*.57,.035,cos(a)*.57),Vector3.ONE*rng.randf_range(.7,1.2),a,Color("#a49e87"))
		if kind=="plain" and rng.randf()<.28:
			add_decor("flower",p+Vector3(cos(a)*.60,.12,sin(a)*.60),Vector3.ONE,a,Color("#d8c58c"))

func tuft_mesh() -> ArrayMesh:
	# Four crossed tapered grass blades in one very small static mesh.
	var s := SurfaceTool.new()
	s.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in 4:
		var a := float(i)*TAU/4.0
		var root := Vector3(cos(a)*.05,0,sin(a)*.05)
		var side := Vector3(-sin(a),0,cos(a))*.026
		var tip := root+Vector3(cos(a)*.065,.20+float(i%2)*.065,sin(a)*.065)
		triangle(s,root-side,tip,root+side,Vector3.UP,Color.WHITE)
	return s.commit()

func decor_mesh(key: String) -> Mesh:
	match key:
		"grass":
			return tuft_mesh()
		"trunk","pine","reed":
			var cone := CylinderMesh.new()
			cone.radial_segments=5 if key!="pine" else 7
			if key=="trunk":
				cone.top_radius=.07
				cone.bottom_radius=.12
				cone.height=.60
			elif key=="pine":
				cone.top_radius=.022
				cone.bottom_radius=.34
				cone.height=.64
			else:
				cone.top_radius=.012
				cone.bottom_radius=.023
				cone.height=.34
			return cone
		_:
			var sphere := SphereMesh.new()
			sphere.radial_segments=6
			sphere.rings=3
			match key:
				"crown":
					sphere.radius=.35
					sphere.height=.57
				"rock":
					sphere.radius=.36
					sphere.height=.80
				"pebble":
					sphere.radius=.085
					sphere.height=.08
				"flower":
					sphere.radius=.045
					sphere.height=.07
			return sphere

func finish_decor() -> void:
	# One MultiMesh draw batch per type, not hundreds of separate grass nodes.
	for key: String in decor_transforms:
		var batch := MultiMesh.new()
		batch.transform_format=MultiMesh.TRANSFORM_3D
		batch.use_colors=true
		batch.mesh=decor_mesh(key)
		batch.instance_count=decor_transforms[key].size()
		for i in batch.instance_count:
			batch.set_instance_transform(i,decor_transforms[key][i])
			batch.set_instance_color(i,decor_colors[key][i])
		var item := MultiMeshInstance3D.new()
		item.name="Decor_"+key
		item.multimesh=batch
		var m := StandardMaterial3D.new()
		m.vertex_color_use_as_albedo=true
		m.cull_mode=BaseMaterial3D.CULL_DISABLED
		m.roughness=.94
		item.material_override=m
		if key in ["grass","reed","flower","pebble"]:
			item.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		terrain_root.add_child(item)
		decor_batches[key]=item

func clear_marks() -> void:
	for mark_item: MeshInstance3D in highlights.values():
		mark_item.visible=false

func mark(h: Vector2i,color: Color) -> void:
	if highlights.has(h):
		var item: MeshInstance3D=highlights[h]
		item.material_override=tactical_material(color)
		item.visible=true

func show_route(path: Array, cost: int) -> void:
	var signature := str(path)+":"+str(cost)
	if signature==route_signature:
		return
	route_signature=signature
	for old: Node in route_root.get_children():
		route_root.remove_child(old)
		old.queue_free()
	route_label=null
	if path.size()<2:
		return
	var dot := CylinderMesh.new()
	dot.radial_segments=8
	dot.top_radius=.073
	dot.bottom_radius=.073
	dot.height=.018
	var gold := material(Color("#e8ca83")).duplicate() as StandardMaterial3D
	gold.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
	for i in range(1,path.size()):
		var a := position_for(cell(path[i-1]))+Vector3(0,.045,0)
		var b := position_for(cell(path[i]))+Vector3(0,.045,0)
		for j in 3:
			var t := float(j+1)/4.0
			var item := mesh_at(route_root,dot,a.lerp(b,t),gold)
			item.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	route_label=Label3D.new()
	route_label.text="%d ОД"%cost
	route_label.position=position_for(cell(path[-1]))+Vector3(0,.30,0)
	route_label.billboard=BaseMaterial3D.BILLBOARD_ENABLED
	route_label.font_size=30
	route_label.pixel_size=.011
	route_label.outline_size=7
	route_label.modulate=Color("#f9dd9b")
	route_root.add_child(route_label)

func pick(camera: Camera3D, point: Vector2) -> Vector2i:
	# Selection still intersects the authoritative tile top, including raised hills.
	var origin := camera.project_ray_origin(point)
	var direction := camera.project_ray_normal(point)
	if absf(direction.y)<.00001:
		return Vector2i(-1,-1)
	var best := Vector2i(-1,-1)
	var best_t := INF
	for h: Vector2i in tiles:
		var t := (height_at(h)-origin.y)/direction.y
		if t<0.0 or t>=best_t:
			continue
		var p := origin+direction*t-center(h)
		var x := absf(p.x)
		var z := absf(p.z)
		if x<=W*.5 and z<=R and z+x/sqrt(3.0)<=R:
			best=h
			best_t=t
	return best
