extends Node3D
## Shared original low-poly skeleton. Weighted limbs deform at joints;
## equipment and rigid face details follow bone attachments.
const EquipmentVisuals = preload("res://scripts/equipment_visuals.gd")
const WeaponMotion = preload("res://scripts/weapon_motion.gd")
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
var armor_bar: MeshInstance3D
var health_frame: Node3D
var condition: Label3D
var bow_strings: Array[MeshInstance3D]=[]
var bow_tips: Array[Vector3]=[]
var weapon_key := ""
var body_armor_parts: Array[MeshInstance3D]=[]
var helmet_parts: Array[MeshInstance3D]=[]
var reaction_clock := -1.0
var reaction_angle := 0.0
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

func textured(item: MeshInstance3D, kind: String) -> MeshInstance3D:
	var m := item.material_override.duplicate() as StandardMaterial3D
	m.albedo_texture=EquipmentVisuals.material_texture(kind)
	m.uv1_scale=Vector3(2,2,1)
	item.material_override=m
	return item

func sculpt(parent: Node3D, points: PackedVector2Array, depth: float, p: Vector3, color: Color, metal: bool=false) -> MeshInstance3D:
	var item := mesh(parent,EquipmentVisuals.prism(points,depth),p,color,metal)
	var m := item.material_override.duplicate() as StandardMaterial3D
	m.cull_mode=BaseMaterial3D.CULL_DISABLED
	item.material_override=m
	return item

func stripe(parent: Node3D,a: Vector3,b: Vector3,thickness: float,col: Color) -> MeshInstance3D:
	var item := box(parent,Vector3(thickness,1,thickness),Vector3.ZERO,col)
	item.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	align_stripe(item,a,b)
	return item

func align_stripe(item: MeshInstance3D,a: Vector3,b: Vector3) -> void:
	var delta := b-a
	item.position=(a+b)*.5
	item.quaternion=Quaternion(Vector3.UP,delta.normalized())
	item.scale=Vector3(1,delta.length(),1)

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
	weapon_key=str(data["look"]["equipment"]["weapon"])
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
		var thigh := attach("thigh_"+suffix)
		var shin := attach("shin_"+suffix)
		var foot := attach("foot_"+suffix)
		# Fitted trouser panels and joint caps form a readable silhouette
		# at tactical distance, over the weighted underlying limb.
		var pants := cylinder(thigh,.108,.086,.30,Vector3(0,-.147,0),fabric.lightened(.24),false,7)
		textured(pants,"cloth")
		round_mesh(shin,.089,.15,Vector3(0,.005,0),fabric.lightened(.16),false,7)
		cylinder(shin,.104,.083,.23,Vector3(0,-.19,0),leather)
		box(foot,Vector3(.19,.15,.29),Vector3(0,-.025,.045),leather.darkened(.18))
		if gear["armor"] in ["mail","plate"]:
			round_mesh(shin,.105,.16,Vector3(0,0,.075),dark_steel,true)
	var torso := cylinder(body,.25,.19,.39,Vector3(0,.17,0),faction,false,8)
	torso.scale.z=.66
	textured(torso,"cloth")
	var chest_col := faction
	match gear["armor"]:
		"padded": chest_col=Color("#a58c59")
		"leather": chest_col=leather
		"mail": chest_col=dark_steel
		"plate": chest_col=steel
	if gear["armor"]!="cloth":
		var chest := cylinder(body,.252,.209,.36,Vector3(0,.20,0),chest_col,gear["armor"] in ["mail","plate"],8)
		chest.scale.z=.73
		textured(chest,str(gear["armor"]))
		body_armor_parts.append(chest)
		match gear["armor"]:
			"plate":
				var breast := round_mesh(body,.205,.31,Vector3(0,.24,.11),steel,true,8)
				breast.scale.z=.42
				textured(breast,"plate")
				body_armor_parts.append(breast)
				for i in 3:
					var fauld := cylinder(body,.205+i*.008,.214+i*.008,.065,Vector3(0,.05-i*.033,0),dark_steel.lightened(.12*i),true,8)
					fauld.scale.z=.79
					body_armor_parts.append(fauld)
				for x: float in [-.16,.16]:
					body_armor_parts.append(round_mesh(body,.027,.054,Vector3(x,.29,.17),Color("#dbc69a"),true))
			"mail":
				var collar := cylinder(body,.16,.18,.06,Vector3(0,.38,0),dark_steel,true,8)
				textured(collar,"mail")
				body_armor_parts.append(collar)
			"padded":
				for i in 3:
					var hem := cylinder(body,.221,.219,.021,Vector3(0,.06+.095*i,0),leather.lightened(.15),false,8)
					hem.scale.z=.75
					body_armor_parts.append(hem)
			"leather":
				for x: float in [-.125,.125]:
					var strap := box(body,Vector3(.048,.32,.028),Vector3(x,.20,.176),leather.darkened(.27))
					strap.rotation.z=x*1.65
					body_armor_parts.append(strap)
					body_armor_parts.append(box(body,Vector3(.067,.046,.032),Vector3(x,.17,.194),Color("#b49b64"),true))
	# Belt, split cloth skirt and travel pouch.
	var skirt := cylinder(body,.215,.242,.19,Vector3(0,-.085,0),faction.darkened(.17),false,8)
	skirt.scale.z=.70
	textured(skirt,"cloth")
	box(body,Vector3(.12,.17,.11),Vector3(-.19,-.045,.10),leather.darkened(.18))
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
	var first_helmet_child := head.get_child_count()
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
			elif gear["helmet"]=="open":
				for x: float in [-.18,.18]:
					box(head,Vector3(.075,.19,.14),Vector3(x,-.035,.035),steel,true)
				box(head,Vector3(.34,.047,.16),Vector3(0,.075,.12),dark_steel,true)
			elif gear["helmet"]=="closed":
				box(head,Vector3(.34,.22,.10),Vector3(0,-.025,.14),steel,true)
				box(head,Vector3(.28,.035,.012),Vector3(0,.035,.196),Color("#242c2b"))
	for i in range(first_helmet_child,head.get_child_count()):
		var part := head.get_child(i) as MeshInstance3D
		if part:
			helmet_parts.append(part)
			if gear["helmet"] in ["nasal","open","closed"]:
				textured(part,"plate")
	# Skinned elbow joint, armor pauldrons, hands and equipment sockets.
	for suffix: String in ["R","L"]:
		weighted_limb("upper_arm_"+suffix,"forearm_"+suffix,.46,.087,skin)
		var shoulder := attach("upper_arm_"+suffix)
		var forearm := attach("forearm_"+suffix)
		var hand := attach("hand_"+suffix)
		# Thin fitted sleeve/forearm and elbow seam; underlying deformation
		# remains weighted while the layered costume stays visually whole.
		cylinder(shoulder,.086,.074,.23,Vector3(0,-.115,0),skin,false,7)
		round_mesh(forearm,.075,.123,Vector3(0,.006,0),skin,false,7)
		cylinder(forearm,.075,.061,.215,Vector3(0,-.105,0),skin,false,7)
		var cuff := cylinder(forearm,.077,.073,.064,Vector3(0,-.177,0),leather.darkened(.15),false,7)
		textured(cuff,"leather")
		var sleeve := cylinder(shoulder,.106,.089,.15,Vector3(0,-.056,0),faction)
		sleeve.scale.z=.90
		round_mesh(hand,.078,.14,Vector3(0,-.021,0),leather)
		if gear["armor"] in ["mail","plate"]:
			round_mesh(shoulder,.129,.19,Vector3(0,-.018,0),steel,true)
			var bracer := cylinder(forearm,.089,.079,.15,Vector3(0,-.128,0),dark_steel,true,7)
			textured(bracer,"plate")
			cylinder(hand,.088,.076,.10,Vector3(0,.055,0),dark_steel,true)
		if suffix=="R":
			weapon(hand,str(gear["weapon"]),steel,leather)
		else:
			shield(forearm,str(gear["shield"]),faction,steel)
	for i in 2:
		var mark := box(body,Vector3(.022,.13,.012),Vector3(-.104+i*.10,.25,.182),Color("#433831"))
		mark.rotation.z=.46
		armor_wear.append(mark)
		var dent := box(head,Vector3(.018,.072,.012),Vector3(-.09+i*.14,.13,.194),Color("#433831"))
		dent.rotation.z=-.55
		helmet_wear.append(dent)
	update_wear(data)
	# A thin faction ring leaves the terrain and legal-route marks visible.
	var ring := TorusMesh.new()
	ring.inner_radius=.405
	ring.outer_radius=.492
	ring.rings=24
	ring.ring_segments=5
	badge=mesh(self,ring,Vector3(0,.032,0),faction)
	badge.scale.y=.45
	badge.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	health_frame=n(self,Vector3(0,1.82,0))
	var bg := box(health_frame,Vector3(.70,.075,.036),Vector3.ZERO,Color("#18201c"))
	bg.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	bar=box(health_frame,Vector3(.65,.046,.041),Vector3(0,0,.014),Color("#8ab66f"))
	bar.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var armor_bg := box(health_frame,Vector3(.70,.044,.032),Vector3(0,-.068,0),Color("#18201c"))
	armor_bg.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	armor_bar=box(health_frame,Vector3(.65,.027,.038),Vector3(0,-.068,.014),Color("#92b8be"))
	armor_bar.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	# Bars face the camera independently of the fighter; the bar group
	# uses billboard materials so it stays readable at every orbit angle.
	for part: Node in health_frame.get_children():
		var m := part.material_override.duplicate() as StandardMaterial3D
		m.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
		part.material_override=m
	label=Label3D.new()
	label.text=str(data["name"])+( " ★" if data["leader"] else "")
	label.position=Vector3(0,2.04,0)
	label.font_size=30
	label.pixel_size=.0095
	label.billboard=BaseMaterial3D.BILLBOARD_ENABLED
	label.outline_size=6
	label.modulate=faction.lightened(.35)
	add_child(label)
	condition=Label3D.new()
	condition.position=Vector3(0,2.29,0)
	condition.font_size=24
	condition.pixel_size=.0095
	condition.billboard=BaseMaterial3D.BILLBOARD_ENABLED
	condition.outline_size=6
	condition.visible=false
	add_child(condition)
	built=true
	angle=0.20 if preview else (1.57 if data["side"]=="player" else -1.57)
	if preview:
		label.hide()
		health_frame.hide()
		condition.hide()
		badge.hide()
	rig.rotation.y=angle

func weapon(arm: Node3D,key: String,steel: Color,leather: Color) -> void:
	var pivot := n(arm,Vector3(0,-.025,.09))
	pivot.name="Weapon_"+key
	match key:
		"bow":
			var curve: Array[Vector3]=[]
			for i in 9:
				var f := -1.0+float(i)*.25
				curve.append(Vector3(0,.42*f,.13+.22*(1.0-f*f)))
			for i in range(1,curve.size()):
				stripe(pivot,curve[i-1],curve[i],.047,leather.lightened(.22))
			bow_tips=[curve[0],curve[-1]]
			for tip: Vector3 in bow_tips:
				bow_strings.append(stripe(pivot,tip,Vector3(0,0,.13),.012,Color("#e1d1a7")))
			box(pivot,Vector3(.07,.13,.08),Vector3(0,0,.33),leather.darkened(.2))
		"crossbow":
			box(pivot,Vector3(.115,.10,.59),Vector3(0,0,.16),leather)
			box(pivot,Vector3(.068,.075,.35),Vector3(0,.075,.29),steel,true)
			for side: float in [-1.0,1.0]:
				stripe(pivot,Vector3(0,.04,.33),Vector3(side*.29,.04,.40),.052,dark_steel(steel))
				stripe(pivot,Vector3(side*.29,.04,.40),Vector3(side*.39,.04,.27),.042,leather.lightened(.15))
				stripe(pivot,Vector3(side*.39,.04,.27),Vector3(0,.05,.12),.012,Color("#d7c99d"))
			box(pivot,Vector3(.075,.16,.08),Vector3(0,-.085,.02),leather.darkened(.18))
		"axe","hammer","spear":
			var length := 1.24 if key=="spear" else .82
			cylinder(pivot,.033,.034,length,Vector3(0,length*.30,0),leather,false,7)
			cylinder(pivot,.040,.040,.12,Vector3(0,-length*.17,0),dark_steel(steel),true,7)
			if key=="spear":
				sculpt(pivot,EquipmentVisuals.blade_outline(key),.049,Vector3(0,length*.75,0),steel,true)
			elif key=="axe":
				sculpt(pivot,EquipmentVisuals.blade_outline(key),.075,Vector3(0,length*.74,0),steel,true)
				box(pivot,Vector3(.10,.14,.12),Vector3(-.025,length*.74,0),dark_steel(steel),true)
			else:
				var hammer := box(pivot,Vector3(.34,.18,.19),Vector3(0,length*.73,0),dark_steel(steel),true)
				textured(hammer,"plate")
				for x: float in [-.16,.16]:
					box(pivot,Vector3(.055,.21,.22),Vector3(x,length*.73,0),steel,true)
		_:
			cylinder(pivot,.034,.033,.20,Vector3(0,.01,0),leather,false,7)
			cylinder(pivot,.049,.035,.046,Vector3(0,-.095,0),steel,true,8)
			box(pivot,Vector3(.21,.038,.071),Vector3(0,.116,0),dark_steel(steel),true)
			var blade := sculpt(pivot,EquipmentVisuals.blade_outline(key),.047,Vector3(0,.14,0),steel,true)
			textured(blade,"plate")
			if key=="sword" or key=="dagger":
				box(pivot,Vector3(.014,.30 if key=="sword" else .16,.009),Vector3(0,.32 if key=="sword" else .24,.029),dark_steel(steel),true)
	pivot.rotation.x=-.30

func dark_steel(steel: Color) -> Color:
	return steel.darkened(.31)

func shield(arm: Node3D,key: String,faction: Color,steel: Color) -> void:
	if key=="none":
		return
	var p := n(arm,Vector3(-.04,-.12,.17))
	p.name="Shield_"+key
	var points := EquipmentVisuals.shield_outline(key)
	sculpt(p,points,.068,Vector3.ZERO,dark_steel(steel),true)
	var panel := sculpt(p,points,.043,Vector3(0,0,.047),faction)
	panel.scale=Vector3(.86,.86,1)
	textured(panel,"leather")
	# Rim rivets and a painted original geometric emblem.
	for i in range(0,points.size(),2):
		var point := points[i]*.90
		var rivet := round_mesh(p,.024,.046,Vector3(point.x,point.y,.068),steel,true,5)
		rivet.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var ink := faction.lightened(.40)
	stripe(p,Vector3(-.12,.105,.074),Vector3(0,.20,.074),.027,ink)
	stripe(p,Vector3(0,.20,.074),Vector3(.12,.105,.074),.027,ink)
	stripe(p,Vector3(-.12,-.075,.074),Vector3(0,.02,.074),.027,ink)
	stripe(p,Vector3(0,.02,.074),Vector3(.12,-.075,.074),.027,ink)
	round_mesh(p,.069,.12,Vector3(0,-.02,.088),steel,true,8)

func trigger_reaction(target: Vector3) -> void:
	var dir := target-global_position
	angle=atan2(dir.x,dir.z)
	reaction_angle=angle
	reaction_clock=0.0

func update_wear(data: Dictionary) -> void:
	var body_destroyed := float(data["armor_max"])>0 and float(data["armor"])<=0
	var head_destroyed := float(data["helmet_max"])>0 and float(data["helmet"])<=0
	for piece in body_armor_parts:
		piece.visible=not body_destroyed
	for piece in helmet_parts:
		piece.visible=not head_destroyed
	for i in armor_wear.size():
		armor_wear[i].visible=not body_destroyed and float(data["armor_max"])>0 and float(data["armor"])/maxf(1,float(data["armor_max"]))<=.66-.34*i
	for i in helmet_wear.size():
		helmet_wear[i].visible=not head_destroyed and float(data["helmet_max"])>0 and float(data["helmet"])/maxf(1,float(data["helmet_max"]))<=.66-.34*i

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
	health_frame.visible=not dead
	badge.visible=not dead
	var hp_ratio := clampf(float(data["hp"])/maxf(1,float(data["max_hp"])),0,1)
	var armor_ratio := clampf((float(data["armor"])+float(data["helmet"]))/maxf(1,float(data["armor_max"])+float(data["helmet_max"])),0,1)
	bar.scale.x=maxf(.01,hp_ratio)
	bar.position.x=-.325*(1.0-hp_ratio)
	var hp_material := bar.material_override as StandardMaterial3D
	hp_material.albedo_color=Color("#86b779") if hp_ratio>.5 else Color("#d1785e")
	armor_bar.scale.x=maxf(.01,armor_ratio)
	armor_bar.position.x=-.325*(1.0-armor_ratio)
	armor_bar.visible=armor_ratio>0
	condition.text=""
	condition.modulate=Color("#e7d6a8")
	if data["fleeing"]:
		condition.text="БЕЖИТ"
		condition.modulate=Color("#f8ad79")
	elif int(data["morale"])<=-2:
		condition.text="СЛОМЛЕН"
		condition.modulate=Color("#eeb179")
	elif data["defending"]:
		condition.text="СТОЙКА"
		condition.modulate=Color("#b5d9e4")
	elif data["side"]=="player" and data["acted"]:
		condition.text="ХОД ОКОНЧЕН"
		condition.modulate=Color("#b6b8ac")
	condition.visible=not dead and not condition.text.is_empty()
	badge.material_override=mat(Color("#e1c277") if selected else (Color("#456caa") if data["side"]=="player" else Color("#a34836")))
	label.modulate=Color("#ffb372") if data["fleeing"] else Color("#eee3c9")
	if not built:
		position=goal

func _process(delta: float) -> void:
	if not built:
		return
	position=position.lerp(goal,clampf(delta*20,0,1))
	if not preview:
		var cam := get_viewport().get_camera_3d()
		if is_instance_valid(cam):
			health_frame.global_basis=cam.global_transform.basis
	rig.rotation.y=lerp_angle(rig.rotation.y,angle,clampf(delta*12,0,1))
	preview_clock+=delta
	var running := walking or (preview and preview_mode=="walk")
	var attacking := attack_progress
	if reaction_clock>=0.0 and not preview and attacking<0.0:
		reaction_clock+=delta/.52
		attacking=minf(reaction_clock,1.0)
		angle=reaction_angle
		if reaction_clock>=1.0:
			reaction_clock=-1.0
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
	var hand_pose := Vector3.ZERO
	var draw := 0.0
	if attacking>=0.0 and not collapsed:
		var sample := WeaponMotion.sample(weapon_key,attacking)
		right=sample["right"]
		left=sample["left"]
		elbow_r=sample["elbow_r"]
		elbow_l=sample["elbow_l"]
		twist=sample["spine"]
		hand_pose=sample["hand"]
		draw=float(sample["draw"])
		if str(info["look"]["equipment"]["shield"])!="none":
			left=Vector3(-.58,-.1,-.18)
			elbow_l=Vector3(-.48,0,0)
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
	pose("hand_R",hand_pose,mix)
	for i in bow_strings.size():
		align_stripe(bow_strings[i],bow_tips[i],Vector3(0,0,.13-.23*draw))
