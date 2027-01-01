extends Node3D
## Presentation only: odd-r coordinates match hexmap.py, with Z pointing south.
const R := 0.94
const W := sqrt(3.0) * R
const HEIGHT := {"plain":0.0, "forest":0.10, "hill":0.48, "swamp":-0.08, "rock":0.32}
const COLORS := {"plain":Color("#65764b"), "forest":Color("#465b3b"), "hill":Color("#9a8660"), "swamp":Color("#3d6560"), "rock":Color("#77766d")}
var tiles: Dictionary = {}
var highlights: Dictionary = {}
var terrain: Dictionary = {}
var board_size := Vector2i(15,11)
var terrain_root: Node3D
var highlight_root: Node3D
var materials: Dictionary = {}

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
		m.albedo_color = color
		m.roughness = 0.94
		materials[color]=m
	return materials[color]

func mesh_at(parent: Node3D, mesh: Mesh, pos: Vector3, color: Color) -> MeshInstance3D:
	var item := MeshInstance3D.new()
	item.mesh = mesh
	item.material_override = material(color)
	item.position = pos
	parent.add_child(item)
	return item

func hex_mesh(radius: float, height: float) -> CylinderMesh:
	var mesh := CylinderMesh.new()
	mesh.radial_segments=6
	mesh.top_radius=radius
	mesh.bottom_radius=radius
	mesh.height=height
	return mesh

func build(entries: Array, dimensions: Array, seed_value: int) -> void:
	if terrain_root != null:
		remove_child(terrain_root)
		terrain_root.queue_free()
		highlight_root.queue_free()
	terrain_root=Node3D.new()
	add_child(terrain_root)
	highlight_root=Node3D.new()
	add_child(highlight_root)
	tiles.clear()
	highlights.clear()
	terrain.clear()
	board_size=cell(dimensions)
	var rng := RandomNumberGenerator.new()
	rng.seed=seed_value
	for entry in entries:
		var h := cell(entry["hex"])
		var kind := str(entry["terrain"])
		terrain[h]=kind
		var top := float(HEIGHT[kind])
		var p := center(h)
		var tint: Color = COLORS[kind]
		var shade := rng.randf_range(-0.045,0.065)
		tint=tint.lightened(shade) if shade>=0.0 else tint.darkened(-shade)
		var base := mesh_at(terrain_root,hex_mesh(R*0.985,top+0.62),Vector3(p.x,(top-0.62)*0.5,p.z),tint)
		tiles[h]=base
		var cap := mesh_at(highlight_root,hex_mesh(R*0.89,0.025),Vector3(p.x,top+0.025,p.z),Color("#d1a34d"))
		cap.visible=false
		cap.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		highlights[h]=cap
		if kind=="forest":
			_tree(p+Vector3(-0.55,top,0.23),rng)
			_tree(p+Vector3(0.55,top,-0.26),rng)
		elif kind=="rock":
			_rock(p+Vector3(-0.25,top,0.03),rng)
			_rock(p+Vector3(0.38,top,0.23),rng)
		elif kind=="swamp":
			var water := hex_mesh(R*0.69,0.025)
			mesh_at(terrain_root,water,p+Vector3(0,top+0.018,0),Color("#426f70"))
	# broad ground slab for map silhouette
	var ground := BoxMesh.new()
	ground.size=Vector3(W*float(board_size.x)+3.5,0.4,1.5*R*float(board_size.y)+3.5)
	mesh_at(terrain_root,ground,board_center()+Vector3(0,-0.83,0),Color("#303b2e"))

func _tree(p: Vector3, rng: RandomNumberGenerator) -> void:
	var trunk := CylinderMesh.new()
	trunk.top_radius=.10
	trunk.bottom_radius=.15
	trunk.height=.64
	trunk.radial_segments=5
	mesh_at(terrain_root,trunk,p+Vector3(0,.32,0),Color("#62513b"))
	for i in 2:
		var crown := CylinderMesh.new()
		crown.top_radius=.04
		crown.bottom_radius=.39-.08*i
		crown.height=.72
		crown.radial_segments=6
		mesh_at(terrain_root,crown,p+Vector3(0,.64+.34*i,0),Color("#2f4935").lightened(rng.randf_range(0.0,.12)))

func _rock(p: Vector3,rng: RandomNumberGenerator) -> void:
	var rock := SphereMesh.new()
	rock.radial_segments=5
	rock.rings=3
	rock.radius=.45
	rock.height=.95
	var item := mesh_at(terrain_root,rock,p+Vector3(0,.30,0),Color("#99968b"))
	item.scale=Vector3(1.15,.86,1)
	item.rotation.y=rng.randf_range(0,TAU)

func clear_marks() -> void:
	for mark: MeshInstance3D in highlights.values():
		mark.visible=false

func mark(h: Vector2i,color: Color) -> void:
	if highlights.has(h):
		var item: MeshInstance3D=highlights[h]
		item.material_override=material(color)
		item.visible=true

func pick(camera: Camera3D, point: Vector2) -> Vector2i:
	# Intersect each actual tile top, including elevated hills. Nearest top wins.
	# No physics-frame race; a gap between distinct caps isn't a legal target.
	var origin := camera.project_ray_origin(point)
	var direction := camera.project_ray_normal(point)
	if absf(direction.y)<0.00001:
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
