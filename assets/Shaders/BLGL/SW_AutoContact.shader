shader_type spatial;
render_mode shading_model_unlit, blend_mix, cull_disabled, depth_draw_never;

// Hemisphere visibility at the pavement. This is indirect occlusion only;
// the sun, pillars, wheels and directional cascades still cast real shadows.
uniform sampler2D footprint : filter_linear_mipmap, repeat_disable;

void fragment() {
    ALBEDO = vec3(0.0018,0.0024,0.0032);
    ALPHA = texture(footprint,UV).r * 0.88;
}
