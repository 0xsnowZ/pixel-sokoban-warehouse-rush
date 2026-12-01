shader_type canvas_item;

// Gliding metallic specular sheen + corner starburst twinkle for the PIXEL SOKOBAN gold logo.
uniform float sheen_time = 0.0;
uniform float cycle_duration : hint_range(1.5, 10.0) = 3.6;
uniform float sheen_intensity : hint_range(0.0, 1.0) = 0.44;
uniform vec4 sheen_tint : source_color = vec4(1.0, 0.96, 0.80, 1.0);

float star_twinkle(vec2 uv, vec2 center, float diag_pos, float target_diag) {
	// Aspect-corrected (839/468 ~= 1.79) radial glint peaking softly as the sheen passes.
	float dist = length((uv - center) * vec2(1.79, 1.0));
	float halo = exp(-dist * dist * 160.0);
	float d_t = (diag_pos - target_diag) / 0.16;
	float timing = exp(-d_t * d_t);
	return halo * timing;
}

void fragment() {
	vec4 tex = texture(TEXTURE, UV);
	float out_alpha = COLOR.a;

	if (tex.a < 0.01) {
		COLOR = vec4(tex.rgb, out_alpha);
	} else {
		// Isolate metallic gold letters in PIXEL SOKOBAN while preserving blue outlines and badge text.
		float warmth = min(tex.r - tex.b, tex.g - tex.b);
		float brightness = smoothstep(0.45, 0.72, tex.r);
		float gold_mask = smoothstep(0.10, 0.24, warmth) * brightness;
		float title_region = 1.0 - smoothstep(0.73, 0.79, UV.y);
		float mask = gold_mask * title_region * tex.a;

		// Periodic quintic-eased sweep across the first ~52% of cycle_duration, resting smoothly afterward.
		float cycle_phase = fract(sheen_time / max(cycle_duration, 0.001));
		float sweep_u = clamp(cycle_phase / 0.52, 0.0, 1.0);
		float eased_u = sweep_u * sweep_u * sweep_u * (sweep_u * (sweep_u * 6.0 - 15.0) + 10.0);
		float sweep_center = mix(-0.32, 1.32, eased_u);
		float sweep_active = smoothstep(0.0, 0.12, sweep_u) * (1.0 - smoothstep(0.88, 1.0, sweep_u));

		float diag = UV.x * 0.78 + UV.y * 0.22;
		float d = diag - sweep_center;
		float ribbon = exp(-d * d * 170.0);
		float halo = exp(-d * d * 42.0);
		float beam = (ribbon * 0.78 + halo * 0.30) * sweep_active;

		// Synchronized micro-twinkle on baked top-left P and top-right N starbursts.
		float left_glint = star_twinkle(UV, vec2(0.201, 0.115), sweep_center, 0.18);
		float right_glint = star_twinkle(UV, vec2(0.934, 0.429), sweep_center, 0.82);
		float glint_boost = (left_glint + right_glint) * tex.a * title_region * smoothstep(0.75, 0.98, tex.r);

		vec3 gold_highlight = mix(tex.rgb, sheen_tint.rgb, clamp(beam * 0.65 + glint_boost * 0.5, 0.0, 0.78));
		vec3 final_rgb = tex.rgb + (gold_highlight - tex.rgb) * mask + sheen_tint.rgb * (beam * mask * sheen_intensity + glint_boost * 0.28);
		COLOR = vec4(clamp(final_rgb, 0.0, 1.0), out_alpha);
	}
}
