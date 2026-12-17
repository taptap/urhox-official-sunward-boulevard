shader_type spatial;
render_mode shading_model_pbr, cull_back;

uniform sampler2D diffuse_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D relief_tex : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D mask_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec4 pigment : source_color = vec4(1.0);
uniform float tiling = 1.0;
uniform float rough_gain = 0.8;
uniform float metal_gain = 0.0;
uniform float glow = 0.0;
uniform sampler2D wear_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;

void fragment() {
    vec2 coord = UV * tiling;
    vec4 texel = texture(diffuse_tex, coord);
    vec3 base = texel.rgb * pigment.rgb * COLOR.rgb;
    vec3 masks = texture(mask_tex, coord).rgb;
    vec3 relief = texture(relief_tex, coord).rgb;
    base *= texture(wear_tex, UV * 0.003125).rgb * 1.877;
    ALBEDO = base;
    ROUGHNESS = clamp(masks.g * rough_gain, 0.038, 1.0);
    METALLIC = metal_gain;
    AO = masks.r;
    NORMAL_MAP = relief;
    EMISSION = base * glow;
}
