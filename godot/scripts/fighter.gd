extends Node3D
## One original mesh rig for all roles. Rigid low-poly parts attach to pivots;
## no external model, texture or animation asset. Skinning is a later step.
var rig: Node3D
var body: Node3D
var right_arm: Node3D
var left_arm: Node3D
var right_leg: Node3D
var left_leg: Node3D
var badge: MeshInstance3D
var bar: MeshInstance3D
var label: Label3D
var info: Dictionary
var goal := Vector3.ZERO
var angle := 0.0
var gait := 0.0
var walking := false
var attack_progress := -1.0
var dead := false
var built := false
var mats: Dictionary = {}

func n(parent: Node3D, p: Vector3) -> Node3D:
	var root := Node3D.new()
	root.position=p
	parent.add_child(root)
	return root

func mat(color: Color, metal: bool = false) -> StandardMaterial3D:
	var key := str(color)+str(metal)
	if not mats.has(key):
		var m := StandardMaterial3D.new()
		m.albedo_color=color
		m.roughness=.58 if metal else .92
		m.metallic=.45 if metal else 0.0
		mats[key]=m
	return mats[key]

func mesh(parent: Node3D, primitive: Mesh,p: Vector3,color: Color, metal: bool=false) -> MeshInstance3D:
	var item := MeshInstance3D.new()
	item.mesh=primitive
	item.material_override=mat(color,metal)
	item.position=p
	parent.add_child(item)
	return item

func box(parent: Node3D,s: Vector3,p: Vector3,col: Color,metal: bool=false) -> MeshInstance3D:
	var m := BoxMesh.new()
	m.size=s
	return mesh(parent,m,p,col,metal)

func round_mesh(parent: Node3D,rad: float,h: float,p: Vector3,col: Color,metal: bool=false,segments: int=6) -> MeshInstance3D:
	var m := SphereMesh.new()
	m.radial_segments=segments
	m.rings=3
	m.radius=rad
	m.height=h
	return mesh(parent,m,p,col,metal)

func cylinder(parent: Node3D,top: float,bottom: float,h: float,p: Vector3,col: Color,metal: bool=false,segments: int=6) -> MeshInstance3D:
	var m := CylinderMesh.new()
	m.radial_segments=segments
	m.top_radius=top
	m.bottom_radius=bottom
	m.height=h
	return mesh(parent,m,p,col,metal)

func rgb(values: Array) -> Color:
	return Color(float(values[0])/255.0,float(values[1])/255.0,float(values[2])/255.0)

func build(data: Dictionary) -> void:
	info=data
	var gear: Dictionary=data["look"]["equipment"]
	var face: Dictionary=data["look"]["appearance"]
	var skin := rgb(data["skin_rgb"])
	var hair := rgb(data["hair_rgb"])
	var faction := Color("#567db2") if data["side"]=="player" else Color("#b45842")
	var leather := Color("#634b36")
	var steel := Color("#aeb7ad")
	var dark_steel := Color("#697575")
	var fabric := Color("#453f35")
	rig=n(self,Vector3.ZERO)
	body=n(rig,Vector3(0,.68,0))
	# Boots, knees and segmented torso.
	right_leg=n(rig,Vector3(.13,.59,0))
	left_leg=n(rig,Vector3(-.13,.59,0))
	for leg: Node3D in [right_leg,left_leg]:
		box(leg,Vector3(.20,.32,.22),Vector3(0,-.16,0),fabric)
		box(leg,Vector3(.19,.22,.20),Vector3(0,-.39,0),leather)
		box(leg,Vector3(.22,.14,.33),Vector3(0,-.52,.055),leather.darkened(.18))
		if gear["armor"] in ["mail","plate"]:
			box(leg,Vector3(.21,.15,.12),Vector3(0,-.25,.11),dark_steel,true)
	box(body,Vector3(.48,.37,.30),Vector3(0,.19,0),faction)
	var chest_col := faction
	match gear["armor"]:
		"padded": chest_col=Color("#a58c59")
		"leather": chest_col=leather
		"mail": chest_col=dark_steel
		"plate": chest_col=steel
	if gear["armor"]!="cloth":
		var chest := cylinder(body,.25,.22,.33,Vector3(0,.22,0),chest_col,gear["armor"] in ["mail","plate"])
		chest.scale.z=.70
		if gear["armor"]=="plate":
			box(body,Vector3(.34,.23,.08),Vector3(0,.24,.15),steel,true)
		if gear["armor"]=="mail":
			for i in 3:
				box(body,Vector3(.32,.027,.045),Vector3(0,.12+.10*i,.15),steel,true)
	box(body,Vector3(.49,.10,.32),Vector3(0,.025,0),leather.darkened(.13))
	box(body,Vector3(.12,.08,.04),Vector3(0,.025,.18),Color("#d4a956"),true)
	# Face and cosmetic layers.
	var head := n(body,Vector3(0,.56,0))
	round_mesh(head,.18,.38,Vector3.ZERO,skin,false,8)
	box(head,Vector3(.06,.07,.06),Vector3(0,-.02,.165),skin.lightened(.08))
	for x: float in [-.074,.074]:
		box(head,Vector3(.048,.025,.022),Vector3(x,.036,.160),Color("#211d1a"))
	if face["beard"]!="none":
		var beard_height := .21 if face["beard"] in ["long","braided"] else .10
		box(head,Vector3(.25,beard_height,.10),Vector3(0,-.11,.12),hair)
	if face["hair"]!="bald":
		round_mesh(head,.183,.19,Vector3(0,.115,-.025),hair,false,7)
		if face["hair"]=="long":
			box(head,Vector3(.29,.25,.09),Vector3(0,-.04,-.14),hair)
		if face["hair"]=="crest":
			box(head,Vector3(.075,.13,.22),Vector3(0,.23,0),hair)
	if face["scar"]!="none":
		var scar := box(head,Vector3(.018,.10,.018),Vector3(.10,.018,.166),Color("#a96052"))
		scar.rotation.z=.42
	if face["tattoo"]!="none":
		box(head,Vector3(.052,.032,.018),Vector3(-.112,-.035,.156),Color("#375a64"))
	match gear["helmet"]:
		"hood":
			round_mesh(head,.205,.26,Vector3(0,.09,-.04),fabric)
		"leather":
			round_mesh(head,.205,.22,Vector3(0,.12,0),leather)
		"nasal","open","closed":
			round_mesh(head,.212,.24,Vector3(0,.12,0),steel,true)
			box(head,Vector3(.36,.045,.32),Vector3(0,.065,0),dark_steel,true)
			if gear["helmet"]=="nasal":
				box(head,Vector3(.055,.18,.052),Vector3(0,.015,.191),steel,true)
			elif gear["helmet"]=="closed":
				box(head,Vector3(.34,.22,.10),Vector3(0,-.025,.14),steel,true)
				box(head,Vector3(.28,.035,.012),Vector3(0,.035,.196),Color("#242c2b"))
	# Arms pivot at shoulders; equipment follows the hand.
	right_arm=n(body,Vector3(.32,.34,0))
	left_arm=n(body,Vector3(-.32,.34,0))
	for arm: Node3D in [right_arm,left_arm]:
		box(arm,Vector3(.19,.20,.21),Vector3(0,-.10,0),faction)
		box(arm,Vector3(.17,.23,.17),Vector3(0,-.30,.04),skin)
		box(arm,Vector3(.18,.10,.18),Vector3(0,-.43,.06),leather)
		if gear["armor"] in ["mail","plate"]:
			round_mesh(arm,.14,.20,Vector3(0,-.035,0),steel,true)
	weapon(right_arm, str(gear["weapon"]), steel, leather)
	shield(left_arm,str(gear["shield"]),faction,steel)
	# Floor marker / non-diegetic name and health.
	badge=cylinder(self,.51,.51,.035,Vector3(0,.02,0),faction,false,32)
	badge.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var health := n(self,Vector3(0,1.67,0))
	bar=box(health,Vector3(.66,.065,.065),Vector3.ZERO,Color("#8ab66f"))
	label=Label3D.new()
	label.text=str(data["name"])+( " ★" if data["leader"] else "")
	label.position=Vector3(0,1.93,0)
	label.font_size=28
	label.pixel_size=.0075
	label.billboard=BaseMaterial3D.BILLBOARD_ENABLED
	label.outline_size=5
	label.modulate=faction.lightened(.35)
	add_child(label)
	built=true
	angle=1.57 if data["side"]=="player" else -1.57
	rig.rotation.y=angle

func weapon(arm: Node3D,key: String,steel: Color,leather: Color) -> void:
	var pivot := n(arm,Vector3(0,-.47,.10))
	match key:
		"bow":
			for i in 7:
				var a := -1.15+float(i)*.38
				var part := box(pivot,Vector3(.055,.21,.06),Vector3(0,.38*sin(a),.40*cos(a)),leather.lightened(.2))
				part.rotation.x=-a
			box(pivot,Vector3(.014,.75,.014),Vector3(0,0,.18),Color("#e1d1a7"))
		"crossbow":
			box(pivot,Vector3(.13,.10,.55),Vector3(0,0,.25),leather)
			box(pivot,Vector3(.73,.07,.11),Vector3(0,0,.36),steel,true)
		"axe","hammer","spear":
			var length := 1.15 if key=="spear" else .76
			box(pivot,Vector3(.065,length,.065),Vector3(0,length*.36,0),leather)
			if key=="spear":
				cylinder(pivot,.0,.085,.30,Vector3(0,length*.90,0),steel,true,4)
			elif key=="axe":
				box(pivot,Vector3(.34,.24,.10),Vector3(.11,length*.81,0),steel,true)
			else:
				box(pivot,Vector3(.32,.22,.21),Vector3(0,length*.81,0),steel,true)
		_:
			var length := .30 if key=="dagger" else .64
			var width := .16 if key=="cleaver" else .09
			box(pivot,Vector3(.06,.18,.06),Vector3(0,.02,0),leather)
			box(pivot,Vector3(.23,.045,.065),Vector3(0,.12,0),steel,true)
			box(pivot,Vector3(width,length,.045),Vector3(0,.12+length*.5,0),steel,true)
			cylinder(pivot,0,width*.5,.12,Vector3(0,.18+length,0),steel,true,4)
	pivot.rotation.x=-.30

func shield(arm: Node3D,key: String,faction: Color,steel: Color) -> void:
	if key=="none":
		return
	var p := n(arm,Vector3(-.07,-.24,.19))
	var shape := CylinderMesh.new()
	shape.top_radius=.29
	shape.bottom_radius=.29
	shape.height=.08
	shape.radial_segments=12 if key=="round" else 5
	var rim := mesh(p,shape,Vector3.ZERO,steel,true)
	rim.rotation.x=PI/2
	if key!="round":
		rim.scale.z=1.25
	shape=shape.duplicate()
	shape.top_radius=.25
	shape.bottom_radius=.25
	var panel := mesh(p,shape,Vector3(0,0,.045),faction)
	panel.rotation.x=PI/2
	if key!="round":
		panel.scale.z=1.25
	round_mesh(p,.075,.13,Vector3(0,0,.10),steel,true)

func apply(data: Dictionary, world, animation: Variant, target_data: Dictionary, selected: bool) -> void:
	info=data
	var cell: Vector2i=world.cell(data["hex"])
	var p: Vector3=world.position_for(cell)
	walking=false
	attack_progress=-1.0
	if animation is Dictionary and int(animation["uid"])==int(data["uid"]):
		if animation["kind"]=="move":
			var a: Vector3=world.position_for(world.cell(animation["from"]))
			var b: Vector3=world.position_for(world.cell(animation["to"]))
			p=a.lerp(b,float(animation["progress"]))
			var dir := b-a
			angle=atan2(dir.x,dir.z)
			walking=true
		elif animation["kind"]=="attack" and not target_data.is_empty():
			var dest: Vector3=world.position_for(world.cell(target_data["hex"]))
			var dir := dest-p
			angle=atan2(dir.x,dir.z)
			attack_progress=float(animation["progress"])
			if not animation["projectile"]:
				p+=dir.normalized()*sin(attack_progress*PI)*.21
	if float(data["reaction_t"])>0.0:
		attack_progress=maxf(attack_progress,1.0-float(data["reaction_t"])/.52)
	goal=p
	dead=not bool(data["alive"])
	visible=not bool(data["escaped"])
	label.visible=not dead
	bar.visible=not dead
	badge.visible=not dead
	bar.scale.x=maxf(.01,float(data["hp"])/float(data["max_hp"]))
	bar.material_override=mat(Color("#77ad69") if float(data["hp"])/float(data["max_hp"])>.5 else Color("#cb7752"))
	badge.material_override=mat(Color("#e1c277") if selected else (Color("#456caa") if data["side"]=="player" else Color("#a34836")))
	label.modulate=Color("#ffb372") if data["fleeing"] else Color("#eee3c9")
	if not built:
		position=goal

func _process(delta: float) -> void:
	if not built:
		return
	position=position.lerp(goal,clampf(delta*20,0,1))
	rig.rotation.y=lerp_angle(rig.rotation.y,angle,clampf(delta*12,0,1))
	gait+=delta*(11.0 if walking else 2.1)
	if dead:
		rig.rotation.z=lerpf(rig.rotation.z,-PI*.48,clampf(delta*6,0,1))
		return
	var swing := sin(gait)*(.57 if walking else .035)
	right_leg.rotation.x=swing
	left_leg.rotation.x=-swing
	right_arm.rotation.x=-swing
	left_arm.rotation.x=swing
	body.position.y=.68+absf(sin(gait))*(.045 if walking else .012)
	if attack_progress>=0.0:
		right_arm.rotation.x=-1.65*sin(PI*attack_progress)
	elif info.get("defending",false):
		left_arm.rotation.x=-.85
