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

void fragment() {
    vec2 coord = UV * tiling;
    vec4 texel = texture(diffuse_tex, coord);
    vec3 base = texel.rgb * pigment.rgb * COLOR.rgb;
    vec3 masks = texture(mask_tex, coord).rgb;
    vec3 relief = texture(relief_tex, coord).rgb;
    ALBEDO = base;
    ROUGHNESS = clamp(masks.g * rough_gain, 0.038, 1.0);
    METALLIC = metal_gain;
    AO = masks.r;
    NORMAL_MAP = relief;
    EMISSION = base * glow;
    float underside = smoothstep(0.03, 0.85, -NORMAL.y);
    float facing = max(0.0, dot(NORMAL,vec3(0.72,-0.595,-0.357)));
    EMISSION = base * (0.23 * underside + 0.08 * facing) * vec3(1.0,0.51,0.235);
}
