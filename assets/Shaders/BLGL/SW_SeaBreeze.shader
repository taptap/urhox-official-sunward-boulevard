shader_type spatial;
render_mode shading_model_pbr, world_vertex_coords, cull_disabled;

uniform sampler2D diffuse_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D relief_tex : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D mask_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec4 pigment : source_color = vec4(1.0);
uniform float tiling = 1.0;
uniform float rough_gain = 0.8;
uniform float metal_gain = 0.0;
uniform float glow = 0.0;

void vertex() {
    vec3 p = VERTEX.zxy;
    float lift = smoothstep(1.42,4.36,p.z);
    float phase = dot(p.xy,vec2(-0.66,0.47));
    float gust = sin(TIME*1.43+phase)+0.43*sin(TIME*2.3+p.x*1.3+p.z*1.7);
    float flutter = sin(TIME*5.74+p.z*6.5+p.y*5.4+2.05*gust);
    VERTEX += 0.01*lift*vec3(0.69*gust+0.21*flutter,0.34*gust+0.45*flutter,-1.22*gust-0.23*flutter);
}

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
    BACKLIGHT = base * 0.65;
}
