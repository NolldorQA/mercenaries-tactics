extends RefCounted
## Meshes/textures authored procedurally, without external assets.
static var textures: Dictionary={}
static var shapes: Dictionary={}

static func material_texture(kind: String) -> ImageTexture:
	if textures.has(kind):
		return textures[kind]
	# Small, tileable UV patterns: woven/quilted cloth, leather grain, rings
	# of mail, and brushed steel. Generate once, share across all fighters.
	const N := 64
	var img := Image.create(N,N,false,Image.FORMAT_RGB8)
	for y in N:
		for x in N:
			var grain := float((x*73+y*181+x*y*19)%29)/29.0
			var value := .82+grain*.12
			match kind:
				"mail":
					var row := y/8
					var dx := float(posmod(x+int(row)*5,10))-4.5
					var dy := float(y%8)-3.5
					var r := sqrt(dx*dx+dy*dy)
					value=.48+(.48 if absf(r-3.25)<1.05 else .12)+grain*.03
				"padded":
					var seam := mini(posmod(x+y,16),posmod(x-y,16))
					value=.60 if seam==0 or seam==15 else .87+grain*.09
				"leather":
					value=.72+grain*.22
					if (x*3+y*13)%127==0:
						value=.50
				"plate":
					value=.80+grain*.16
					if (x+2*y)%27==0:
						value=.94
				_:
					value=.76+(.08 if x%2==0 else 0)+grain*.10
			img.set_pixel(x,y,Color(value,value,value))
	img.generate_mipmaps()
	var result := ImageTexture.create_from_image(img)
	textures[kind]=result
	return result

static func add_triangle(s: SurfaceTool,a: Vector3,b: Vector3,c: Vector3,normal: Vector3) -> void:
	for v in [a,b,c]:
		s.set_normal(normal)
		s.set_uv(Vector2(v.x+.5,v.y+.5))
		s.add_vertex(v)

static func prism(points: PackedVector2Array, depth: float) -> ArrayMesh:
	var key := str(points)+":"+str(depth)
	if shapes.has(key):
		return shapes[key]
	# Polygon is triangulated for concave axe/cleaver silhouettes.
	var s := SurfaceTool.new()
	s.begin(Mesh.PRIMITIVE_TRIANGLES)
	var indices := Geometry2D.triangulate_polygon(points)
	for i in range(0,indices.size(),3):
		var a := points[indices[i]]
		var b := points[indices[i+1]]
		var c := points[indices[i+2]]
		add_triangle(s,Vector3(a.x,a.y,depth*.5),Vector3(c.x,c.y,depth*.5),Vector3(b.x,b.y,depth*.5),Vector3.BACK)
		add_triangle(s,Vector3(a.x,a.y,-depth*.5),Vector3(b.x,b.y,-depth*.5),Vector3(c.x,c.y,-depth*.5),Vector3.FORWARD)
	var ccw := not Geometry2D.is_polygon_clockwise(points)
	for i in points.size():
		var a := points[i]
		var b := points[(i+1)%points.size()]
		var edge := b-a
		var normal := Vector3(edge.y,-edge.x,0).normalized()*(1.0 if ccw else -1.0)
		var af := Vector3(a.x,a.y,depth*.5)
		var bf := Vector3(b.x,b.y,depth*.5)
		var ab := Vector3(a.x,a.y,-depth*.5)
		var bb := Vector3(b.x,b.y,-depth*.5)
		add_triangle(s,af,bf,ab,normal)
		add_triangle(s,bf,bb,ab,normal)
	var result := s.commit()
	shapes[key]=result
	return result

static func shield_outline(key: String) -> PackedVector2Array:
	if key=="kite":
		return PackedVector2Array([Vector2(-.25,.24),Vector2(-.16,.32),Vector2(.16,.32),Vector2(.25,.24),Vector2(.20,-.06),Vector2(0,-.39),Vector2(-.20,-.06)])
	if key=="heater":
		return PackedVector2Array([Vector2(-.28,.27),Vector2(.28,.27),Vector2(.25,-.02),Vector2(.14,-.20),Vector2(0,-.31),Vector2(-.14,-.20),Vector2(-.25,-.02)])
	var outline := PackedVector2Array()
	for i in 16:
		var a := float(i)*TAU/16.0
		outline.append(Vector2(cos(a),sin(a))*.29)
	return outline

static func blade_outline(key: String) -> PackedVector2Array:
	match key:
		"axe":
			return PackedVector2Array([Vector2(-.04,-.09),Vector2(.09,-.09),Vector2(.26,-.17),Vector2(.30,-.03),Vector2(.28,.18),Vector2(.08,.10),Vector2(-.04,.09)])
		"cleaver":
			return PackedVector2Array([Vector2(-.048,0),Vector2(.045,0),Vector2(.15,.19),Vector2(.13,.51),Vector2(-.065,.56),Vector2(-.075,.07)])
		"dagger":
			return PackedVector2Array([Vector2(-.047,0),Vector2(.047,0),Vector2(.043,.25),Vector2(0,.36),Vector2(-.043,.25)])
		"spear":
			return PackedVector2Array([Vector2(-.026,0),Vector2(.026,0),Vector2(.072,.12),Vector2(0,.30),Vector2(-.072,.12)])
		_:
			return PackedVector2Array([Vector2(-.052,0),Vector2(.052,0),Vector2(.046,.53),Vector2(0,.70),Vector2(-.046,.53)])
