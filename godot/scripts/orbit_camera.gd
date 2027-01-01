extends Camera3D
var pivot := Vector3.ZERO
var yaw := -0.12
var tilt := deg_to_rad(56.0)
var zoom_size := 23.0
var drag := false
var orbit := false

func initialize(at: Vector3) -> void:
	pivot=at
	projection=Camera3D.PROJECTION_ORTHOGONAL
	current=true
	near=.1
	far=120.0
	update_pose()

func update_pose() -> void:
	size=zoom_size
	var horizontal := cos(tilt)*32.0
	position=pivot+Vector3(sin(yaw)*horizontal,sin(tilt)*32.0,cos(yaw)*horizontal)
	look_at(pivot,Vector3.UP)

func input_event(event: InputEvent) -> bool:
	if event is InputEventMouseButton:
		if event.button_index==MOUSE_BUTTON_WHEEL_UP and event.pressed:
			zoom_size=clampf(zoom_size*.9,8.0,34.0)
			update_pose()
			return true
		if event.button_index==MOUSE_BUTTON_WHEEL_DOWN and event.pressed:
			zoom_size=clampf(zoom_size*1.11,8.0,34.0)
			update_pose()
			return true
		if event.button_index==MOUSE_BUTTON_MIDDLE:
			drag=event.pressed
			orbit=event.shift_pressed
			return true
	if event is InputEventMouseMotion and drag:
		if orbit:
			yaw-=event.relative.x*.008
			tilt=clampf(tilt+event.relative.y*.005,deg_to_rad(32),deg_to_rad(78))
		else:
			var right := global_transform.basis.x
			var forward := Vector3(-sin(yaw),0,-cos(yaw))
			var scale_factor := zoom_size/get_viewport().get_visible_rect().size.y
			pivot-=Vector3(right.x,0,right.z)*event.relative.x*scale_factor
			pivot+=forward*event.relative.y*scale_factor
		update_pose()
		return true
	if event is InputEventKey and event.pressed and not event.echo:
		if event.keycode==KEY_Q or event.keycode==KEY_E:
			yaw+=.25 if event.keycode==KEY_E else -.25
			update_pose()
			return true
	return false

func _process(delta: float) -> void:
	var world_move := Vector2(float(Input.is_physical_key_pressed(KEY_D))-float(Input.is_physical_key_pressed(KEY_A)),float(Input.is_physical_key_pressed(KEY_S))-float(Input.is_physical_key_pressed(KEY_W)))
	if world_move.length_squared()>0.0:
		var right := Vector3(cos(yaw),0,-sin(yaw))
		var back := Vector3(sin(yaw),0,cos(yaw))
		pivot+=(right*world_move.x+back*world_move.y)*delta*zoom_size*.65
		update_pose()
