shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

// Stable, original world-space pattern: no downloaded textures or per-tile RNG.
uniform vec4 base_color : source_color = vec4(0.38, 0.42, 0.21, 1.0);
uniform int biome = 0;
varying vec3 world_pos;
varying vec4 face_tint;

float hash21(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float noise2(vec2 p) {
	vec2 cell = floor(p);
	vec2 f = fract(p);
	vec2 u = f*f*(3.0-2.0*f);
	return mix(mix(hash21(cell),hash21(cell+vec2(1,0)),u.x),
		mix(hash21(cell+vec2(0,1)),hash21(cell+vec2(1,1)),u.x),u.y);
}

void vertex() {
	world_pos = (MODEL_MATRIX*vec4(VERTEX, 1.0)).xyz;
	face_tint = COLOR;
}

void fragment() {
	vec2 p = world_pos.xz;
	float macro = noise2(p*.48);
	float flecks = noise2(p*13.0);
	float soil = noise2(p*3.4);
	vec3 tint = base_color.rgb * (.85 + macro*.20 + flecks*.065);
	if (biome == 0 || biome == 1) {
		float bare = smoothstep(.57,.80,soil);
		tint = mix(tint, tint*vec3(1.23,.96,.70), bare*.35);
	} else if (biome == 2 || biome == 4) {
		float veins = smoothstep(.45,.66,noise2(p*vec2(4.0,1.8)));
		tint *= .91+veins*.20;
	} else if (biome == 3) {
		float ripples = sin(p.x*12.0+p.y*5.0+soil*4.0+TIME*.65);
		tint += vec3(.025,.035,.035)*pow(max(0.0,ripples),8.0);
	}
	ALBEDO = tint * face_tint.rgb;
	ROUGHNESS = biome == 3 ? .56 : .96;
	SPECULAR = biome == 3 ? .33 : .12;
}
