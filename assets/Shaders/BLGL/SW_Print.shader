shader_type spatial;
render_mode shading_model_pbr, cull_back;

uniform sampler2D diffuse_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec4 pigment : source_color = vec4(1.0);
uniform float tiling = 1.0;
uniform float rough_gain = 0.8;
uniform float metal_gain = 0.0;
uniform float glow = 0.0;
uniform float sky_visibility = 1.0;

uniform vec4 print_mask = vec4(1.0);
void fragment() {
    vec2 coord = UV * tiling;
    vec4 texel = texture(diffuse_tex, coord);
    vec3 base = texel.rgb * pigment.rgb * COLOR.rgb;
    vec3 masks = print_mask.rgb;
    vec3 relief = vec3(128.0/255.0, 128.0/255.0, 1.0);
    ALBEDO = base;
    ROUGHNESS = clamp(masks.g * rough_gain, 0.038, 1.0);
    METALLIC = metal_gain;
    AO = masks.r * sky_visibility;
    NORMAL_MAP = relief;
    EMISSION = base * glow;
}
