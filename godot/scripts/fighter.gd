extends Node3D
## Shared original low-poly skeleton. Weighted limbs deform at joints;
## equipment and rigid face details follow bone attachments.
var rig: Node3D
var body: Node3D
var skeleton: Skeleton3D
var bones: Dictionary = {}
var skinned_meshes: Array[MeshInstance3D] = []
var armor_wear: Array[MeshInstance3D] = []
var helmet_wear: Array[MeshInstance3D] = []
var preview := false
var preview_mode := "idle"
var preview_clock := 0.0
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

func bone(key: String, parent: String, offset: Vector3) -> void:
	var idx := skeleton.add_bone(key)
	if not parent.is_empty():
		skeleton.set_bone_parent(idx,int(bones[parent]))
	skeleton.set_bone_rest(idx,Transform3D(Basis.IDENTITY,offset))
	bones[key]=idx

func attach(key: String) -> BoneAttachment3D:
	var part := BoneAttachment3D.new()
	part.name=key+"_attachment"
	part.bone_name=key
	skeleton.add_child(part)
	return part

func weighted_limb(key: String, lower: String, length: float, radius: float, col: Color) -> void:
	# All vertices are in skeleton rest space. The middle ring blends
	# parent and child weights so elbows and knees bend continuously.
	var upper_id := int(bones[key])
	var lower_id := int(bones[lower])
	var start := skeleton.get_bone_global_rest(upper_id).origin
	var joint := skeleton.get_bone_global_rest(lower_id).origin
	var surface := SurfaceTool.new()
	surface.begin(Mesh.PRIMITIVE_TRIANGLES)
	const SEGMENTS := 6
	var rings := [0.0,.12,.43,.50,.57,.83,1.0]
	var scales := [.70,1.0,.88,.76,.82,.70,.57]
	for r in range(rings.size()-1):
		for i in SEGMENTS:
			for index: Vector2i in [Vector2i(r,i),Vector2i(r+1,i+1),Vector2i(r+1,i),Vector2i(r,i),Vector2i(r,i+1),Vector2i(r+1,i+1)]:
				var f := float(rings[index.x])
				var a := TAU*float(index.y)/SEGMENTS
				var radial := Vector3(cos(a),0,sin(a))
				var center := start.lerp(joint,f*2.0) if f<.5 else joint+Vector3(0,-length*(f-.5),0)
				var blend := smoothstep(.40,.60,f)
				surface.set_bones(PackedInt32Array([upper_id,lower_id,0,0]))
				surface.set_weights(PackedFloat32Array([1.0-blend,blend,0,0]))
				surface.set_normal(radial)
				surface.add_vertex(center+radial*radius*float(scales[index.x]))
	var item := MeshInstance3D.new()
	item.name=key+"_skin"
	item.mesh=surface.commit()
	var material := mat(col).duplicate() as StandardMaterial3D
	material.cull_mode=BaseMaterial3D.CULL_DISABLED
	item.material_override=material
	item.skin=skeleton.create_skin_from_rest_transforms()
	item.skeleton=NodePath("../Skeleton3D")
	item.custom_aabb=AABB(Vector3(-2,-1,-2),Vector3(4,4,4))
	rig.add_child(item)
	skinned_meshes.append(item)

func pose(key: String, euler: Vector3, mix: float) -> void:
	var idx := int(bones[key])
	skeleton.set_bone_pose_rotation(idx,skeleton.get_bone_pose_rotation(idx).slerp(Quaternion.from_euler(euler),mix))

func set_preview_mode(mode: String) -> void:
	preview_mode=mode
	preview_clock=0.0

func build(data: Dictionary, is_preview: bool=false) -> void:
	info=data
	preview=is_preview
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
	skeleton=Skeleton3D.new()
	skeleton.name="Skeleton3D"
	rig.add_child(skeleton)
	bone("pelvis","",Vector3(0,.73,0))
	bone("spine","pelvis",Vector3(0,.07,0))
	bone("head","spine",Vector3(0,.54,0))
	for suffix: String in ["R","L"]:
		var side := 1.0 if suffix=="R" else -1.0
		bone("upper_arm_"+suffix,"spine",Vector3(side*.30,.32,0))
		bone("forearm_"+suffix,"upper_arm_"+suffix,Vector3(0,-.24,0))
		bone("hand_"+suffix,"forearm_"+suffix,Vector3(0,-.23,0))
		bone("thigh_"+suffix,"pelvis",Vector3(side*.13,0,0))
		bone("shin_"+suffix,"thigh_"+suffix,Vector3(0,-.32,0))
		bone("foot_"+suffix,"shin_"+suffix,Vector3(0,-.31,0))
	skeleton.reset_bone_poses()
	body=attach("spine")
	for suffix: String in ["R","L"]:
		weighted_limb("thigh_"+suffix,"shin_"+suffix,.62,.113,fabric)
		var shin := attach("shin_"+suffix)
		var foot := attach("foot_"+suffix)
		cylinder(shin,.104,.083,.23,Vector3(0,-.19,0),leather)
		box(foot,Vector3(.19,.15,.29),Vector3(0,-.025,.045),leather.darkened(.18))
		if gear["armor"] in ["mail","plate"]:
			round_mesh(shin,.105,.16,Vector3(0,0,.075),dark_steel,true)
	var torso := cylinder(body,.25,.19,.39,Vector3(0,.17,0),faction,false,8)
	torso.scale.z=.66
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
	var head := attach("head")
	cylinder(body,.085,.10,.18,Vector3(0,.40,0),skin)
	var skull := round_mesh(head,.155,.34,Vector3.ZERO,skin,false,8)
	skull.scale.z=.88
	box(head,Vector3(.20,.095,.18),Vector3(0,-.10,.015),skin.darkened(.05))
	for x: float in [-.15,.15]:
		round_mesh(head,.035,.095,Vector3(x,-.015,0),skin)
	box(head,Vector3(.06,.07,.06),Vector3(0,-.02,.142),skin.lightened(.08))
	for x: float in [-.074,.074]:
		box(head,Vector3(.048,.025,.022),Vector3(x,.036,.137),Color("#211d1a"))
	match face["beard"]:
		"stubble":
			box(head,Vector3(.19,.07,.055),Vector3(0,-.108,.098),hair.darkened(.16))
		"short","long","braided":
			var beard_height := .10 if face["beard"]=="short" else .19
			var beard := cylinder(head,.105,.047,beard_height,Vector3(0,-.10-beard_height*.33,.105),hair)
			beard.scale.z=.68
			if face["beard"]=="braided":
				for i in 3:
					round_mesh(head,.039,.075,Vector3(0,-.20-i*.045,.105),hair.lightened(.09))
				box(head,Vector3(.064,.025,.05),Vector3(0,-.31,.105),Color("#bda263"),true)
	if face["hair"]!="bald":
		round_mesh(head,.16,.17,Vector3(0,.104,-.018),hair,false,7)
		match face["hair"]:
			"swept":
				var swept := box(head,Vector3(.23,.075,.21),Vector3(.026,.153,-.018),hair)
				swept.rotation.z=.25
			"long":
				for x: float in [-.11,.11]:
					box(head,Vector3(.085,.26,.14),Vector3(x,-.038,-.087),hair)
			"crest":
				box(head,Vector3(.067,.15,.22),Vector3(0,.192,0),hair)
	if face["scar"]!="none":
		var scar_pos := Vector3(.085,.055,.139)
		if face["scar"]=="cheek":
			scar_pos=Vector3(.093,-.045,.130)
		elif face["scar"]=="nose":
			scar_pos=Vector3(0,-.008,.179)
		var scar := box(head,Vector3(.013,.075,.012),scar_pos,Color("#a96052"))
		scar.rotation.z=.50 if face["scar"]!="nose" else 1.2
	if face["tattoo"]!="none":
		for i in (3 if face["tattoo"]=="stripes" else 2):
			var ink := box(head,Vector3(.042,.013,.012),Vector3(-.089,-.012-i*.020,.136),Color("#375a64"))
			ink.rotation.z=.45 if face["tattoo"]=="geometric" else 0.0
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
	# Skinned elbow joint, armor pauldrons, hands and equipment sockets.
	for suffix: String in ["R","L"]:
		weighted_limb("upper_arm_"+suffix,"forearm_"+suffix,.46,.087,skin)
		var shoulder := attach("upper_arm_"+suffix)
		var hand := attach("hand_"+suffix)
		var sleeve := cylinder(shoulder,.106,.089,.15,Vector3(0,-.056,0),faction)
		sleeve.scale.z=.90
		round_mesh(hand,.078,.14,Vector3(0,-.021,0),leather)
		if gear["armor"] in ["mail","plate"]:
			round_mesh(shoulder,.129,.19,Vector3(0,-.018,0),steel,true)
			cylinder(hand,.088,.076,.10,Vector3(0,.055,0),dark_steel,true)
		if suffix=="R":
			weapon(hand,str(gear["weapon"]),steel,leather)
		else:
			shield(attach("forearm_L"),str(gear["shield"]),faction,steel)
	for i in 2:
		var mark := box(body,Vector3(.022,.13,.012),Vector3(-.104+i*.10,.25,.182),Color("#433831"))
		mark.rotation.z=.46
		armor_wear.append(mark)
		var dent := box(head,Vector3(.018,.072,.012),Vector3(-.09+i*.14,.13,.194),Color("#433831"))
		dent.rotation.z=-.55
		helmet_wear.append(dent)
	update_wear(data)
	# Floor marker / non-diegetic name and health.
	badge=cylinder(self,.51,.51,.035,Vector3(0,.02,0),faction,false,32)
	badge.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var health := n(self,Vector3(0,1.77,0))
	bar=box(health,Vector3(.66,.065,.065),Vector3.ZERO,Color("#8ab66f"))
	label=Label3D.new()
	label.text=str(data["name"])+( " ★" if data["leader"] else "")
	label.position=Vector3(0,1.99,0)
	label.font_size=28
	label.pixel_size=.0075
	label.billboard=BaseMaterial3D.BILLBOARD_ENABLED
	label.outline_size=5
	label.modulate=faction.lightened(.35)
	add_child(label)
	built=true
	angle=0.20 if preview else (1.57 if data["side"]=="player" else -1.57)
	if preview:
		label.hide()
		bar.hide()
		badge.hide()
	rig.rotation.y=angle

func weapon(arm: Node3D,key: String,steel: Color,leather: Color) -> void:
	var pivot := n(arm,Vector3(0,-.025,.09))
	pivot.name="Weapon_"+key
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
	var p := n(arm,Vector3(-.04,-.12,.17))
	p.name="Shield_"+key
	var shape := CylinderMesh.new()
	shape.top_radius=.29
	shape.bottom_radius=.29
	shape.height=.08
	shape.radial_segments=12 if key=="round" else (4 if key=="kite" else 3)
	var rim := mesh(p,shape,Vector3.ZERO,steel,true)
	rim.rotation.x=PI/2
	if key!="round":
		rim.scale.z=1.35 if key=="kite" else 1.05
	shape=shape.duplicate()
	shape.top_radius=.25
	shape.bottom_radius=.25
	var panel := mesh(p,shape,Vector3(0,0,.045),faction)
	panel.rotation.x=PI/2
	if key!="round":
		panel.scale.z=1.35 if key=="kite" else 1.05
	round_mesh(p,.075,.13,Vector3(0,0,.10),steel,true)

func update_wear(data: Dictionary) -> void:
	for i in armor_wear.size():
		armor_wear[i].visible=float(data["armor_max"])>0 and float(data["armor"])/maxf(1,float(data["armor_max"]))<=.66-.34*i
	for i in helmet_wear.size():
		helmet_wear[i].visible=float(data["helmet_max"])>0 and float(data["helmet"])/maxf(1,float(data["helmet_max"]))<=.66-.34*i

func apply(data: Dictionary, world, animation: Variant, target_data: Dictionary, selected: bool) -> void:
	info=data
	update_wear(data)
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
	preview_clock+=delta
	var running := walking or (preview and preview_mode=="walk")
	var attacking := attack_progress
	if preview and preview_mode=="attack":
		attacking=fmod(preview_clock,1.4)/1.4
	var guarding := (preview and preview_mode=="guard") or (not preview and bool(info.get("defending",false)))
	gait+=delta*(11.0 if running else 2.1)
	var mix := clampf(delta*14,0,1)
	var collapsed := not preview and dead
	rig.rotation.z=lerpf(rig.rotation.z,-PI*.48 if collapsed else 0.0,clampf(delta*6,0,1))
	rig.position.y=lerpf(rig.position.y,.14 if collapsed else 0.0,mix)
	var swing := sin(gait)*(.66 if running else .045)
	var bob := absf(sin(gait))*(.035 if running else .009)
	var pelvis := int(bones["pelvis"])
	skeleton.set_bone_pose_position(pelvis,skeleton.get_bone_rest(pelvis).origin+Vector3(0,bob,0))
	var right := Vector3(-swing-.15,0,.12)
	var left := Vector3(swing-.08,0,-.12)
	var elbow_r := Vector3(-.24-maxf(0.0,swing)*.65,0,0)
	var elbow_l := Vector3(-.24-maxf(0.0,-swing)*.65,0,0)
	var twist := Vector3(.13 if running else 0.0,0,0)
	if attacking>=0.0 and not collapsed:
		var strike := sin(PI*attacking)
		var key := str(info["look"]["equipment"]["weapon"])
		if key in ["bow","crossbow"]:
			left=Vector3(-1.45*strike,-.25*strike,-.25)
			right=Vector3(-1.15*strike,.35*strike,.48*strike)
			elbow_r=Vector3(-1.5*strike,0,0)
			elbow_l=Vector3(-.12,0,0)
			twist.y=-.36*strike
		elif key=="spear" or key=="dagger":
			right=Vector3(-1.55*strike,0,.12)
			elbow_r=Vector3(-.12-.65*(1.0-strike),0,0)
			twist.x=.15*strike
		else:
			right=Vector3(-2.1*strike,.65*cos(PI*attacking)*strike,.22)
			elbow_r=Vector3(-.65*strike,0,0)
			twist.y=.55*cos(PI*attacking)*strike
	elif guarding:
		left=Vector3(-1.12,-.12,-.15)
		elbow_l=Vector3(-.70,0,0)
		right.x=-.45
	var hit := clampf(float(info.get("flash",0.0)),0.0,1.0) if not preview else 0.0
	if hit>0:
		twist.x-=.30*hit
		twist.z=.15*hit
	if collapsed:
		right=Vector3(.2,0,.65)
		left=Vector3(.1,0,-.6)
		elbow_r=Vector3(-.2,0,0)
		elbow_l=Vector3(-.2,0,0)
		swing=0.0
	pose("spine",twist,mix)
	pose("head",Vector3(-twist.x*.5,-twist.y*.35,-twist.z*.5),mix)
	pose("thigh_R",Vector3(swing,0,0),mix)
	pose("thigh_L",Vector3(-swing,0,0),mix)
	pose("shin_R",Vector3(maxf(0.0,-swing)*1.05,0,0),mix)
	pose("shin_L",Vector3(maxf(0.0,swing)*1.05,0,0),mix)
	pose("upper_arm_R",right,mix)
	pose("upper_arm_L",left,mix)
	pose("forearm_R",elbow_r,mix)
	pose("forearm_L",elbow_l,mix)
