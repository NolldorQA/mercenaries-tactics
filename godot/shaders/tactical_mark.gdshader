shader_type spatial;
render_mode unshaded, cull_disabled, blend_mix, depth_draw_never;
uniform vec4 tint : source_color = vec4(0.7, 0.8, 1.0, 1.0);
varying float opacity;
void vertex(){
	opacity = COLOR.a;
}
void fragment(){
	ALBEDO = tint.rgb;
	ALPHA = opacity * tint.a;
}
