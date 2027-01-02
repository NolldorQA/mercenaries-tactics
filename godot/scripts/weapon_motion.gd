extends RefCounted
## Authored original pose profiles. Impact time matches AttackAnim in game.py:
## melee .45, projectiles .60. They only change visual rotations.
const REST_R := Vector3(-.15,0,.12)
const REST_L := Vector3(-.08,0,-.12)
const REST_ELBOW := Vector3(-.24,0,0)

# [right shoulder, right elbow, torso, hand rotation, left shoulder]
# One distinct wind-up and impact per weapon, with normalized progress.
const PROFILES := {
	"sword": [
		[Vector3(-.65,-.9,.74),Vector3(-1.05,0,0),Vector3(.06,-.62,0),Vector3(0,0,-.28),Vector3(-.35,0,-.22)],
		[Vector3(-1.53,.90,.15),Vector3(-.24,0,0),Vector3(.16,.64,-.08),Vector3(.15,.12,.30),Vector3(-.45,0,-.18)]],
	"axe": [
		[Vector3(-2.35,-.22,.42),Vector3(-1.05,0,0),Vector3(-.21,-.28,0),Vector3(-.28,0,-.12),Vector3(-.45,0,-.25)],
		[Vector3(-.83,.14,.16),Vector3(-.15,0,0),Vector3(.32,.20,.07),Vector3(.25,0,0),Vector3(-.44,0,-.22)]],
	"hammer": [
		[Vector3(-1.75,-.68,.8),Vector3(-1.35,0,0),Vector3(-.22,-.55,-.10),Vector3(-.2,0,-.2),Vector3(-.64,.1,-.35)],
		[Vector3(-.96,.54,.20),Vector3(-.28,0,0),Vector3(.31,.44,.12),Vector3(.4,0,.15),Vector3(-.60,0,-.15)]],
	"spear": [
		[Vector3(-.82,-.20,.17),Vector3(-1.35,0,0),Vector3(-.08,-.28,0),Vector3(-1.3,0,0),Vector3(-.62,0,-.2)],
		[Vector3(-1.55,.05,.13),Vector3(-.06,0,0),Vector3(.32,.10,0),Vector3(-1.40,0,0),Vector3(-.65,0,-.16)]],
	"dagger": [
		[Vector3(.25,-.35,.33),Vector3(-1.28,0,0),Vector3(-.05,-.25,0),Vector3(-.1,0,.4),Vector3(-.5,0,-.22)],
		[Vector3(-1.48,.04,.18),Vector3(-.18,0,0),Vector3(.25,.15,.06),Vector3(-.55,0,.24),Vector3(-.65,0,-.20)]],
	"cleaver": [
		[Vector3(-2.04,-.54,.53),Vector3(-.86,0,0),Vector3(-.14,-.39,-.12),Vector3(-.24,0,.2),Vector3(-.4,0,-.2)],
		[Vector3(-1.18,.42,.30),Vector3(-.12,0,0),Vector3(.24,.38,.13),Vector3(.62,0,-.14),Vector3(-.42,0,-.25)]],
	"bow": [
		[Vector3(-1.28,-.22,.24),Vector3(-.12,0,0),Vector3(.02,-.47,0),Vector3(-.25,0,0),Vector3(-1.31,.28,-.44)],
		[Vector3(-1.38,-.24,.15),Vector3(-.06,0,0),Vector3(.02,-.48,0),Vector3(-.20,0,0),Vector3(-1.18,.48,-.70)]],
	"crossbow": [
		[Vector3(-.96,0,.12),Vector3(-1.24,0,0),Vector3(.12,-.13,0),Vector3(-.18,0,0),Vector3(-1.13,.19,-.16)],
		[Vector3(-1.08,.02,.12),Vector3(-.74,0,0),Vector3(.05,.05,0),Vector3(.20,0,0),Vector3(-1.1,.12,-.15)]]
}

static func sample(key: String, progress: float) -> Dictionary:
	var profile: Array=PROFILES.get(key,PROFILES["sword"])
	var ranged := key in ["bow","crossbow"]
	var impact := .60 if ranged else .45
	var wind := .36 if ranged else .22
	var t := clampf(progress,0,1)
	var rest: Array=[REST_R,REST_ELBOW,Vector3.ZERO,Vector3.ZERO,REST_L]
	var a: Array=rest
	var b: Array=profile[0]
	var ratio := 0.0
	if t<=wind:
		ratio=smoothstep(0.0,wind,t)
	elif t<=impact:
		a=profile[0]
		b=profile[1]
		ratio=smoothstep(wind,impact,t)
	else:
		a=profile[1]
		b=rest
		ratio=smoothstep(impact,1.0,t)
	var result: Array[Vector3]=[]
	for i in 5:
		var x: Vector3=a[i]
		var y: Vector3=b[i]
		result.append(y if ratio>=1.0 else (x if ratio<=0.0 else x.lerp(y,ratio)))
	var left_elbow := Vector3(-.24,0,0)
	if key=="bow":
		left_elbow.x=-.24-1.25*(1.0-absf(clampf((t-.28)/.32,0,1))) if t>=.28 and t<impact else -.24
	elif key=="crossbow":
		left_elbow.x=-.24-.84*sin(PI*t)
	var draw := smoothstep(.08,.41,t)*(1.0-smoothstep(.52,.60,t)) if key=="bow" else 0.0
	return {"right":result[0],"elbow_r":result[1],"spine":result[2],"hand":result[3],
		"left":result[4],"elbow_l":left_elbow,"draw":draw}
