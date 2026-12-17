shader_type spatial;
render_mode shading_model_pbr, world_vertex_coords, blend_mix, cull_back, depth_draw_never;

// Preserve single-sided transmission, the grazing-angle tint and the shaded sill.
uniform vec4 pigment : source_color = vec4(0.117,0.191,0.202,0.154);
uniform float rough_gain = 0.048;
uniform float metal_gain = 0.123;
uniform float dielectric = 0.26;

void fragment() {
    vec3 eye = normalize(CAMERA_POSITION_WORLD - VERTEX);
    float nv = clamp(abs(dot(normalize(NORMAL),eye)), 0.0, 1.0);
    float fresnel = 0.041 + 0.959*pow(1.0-nv, 5.0);
    float alpha = clamp(pigment.a*2.92 + 0.44*fresnel, 0.0, 0.87);

    float height = VERTEX.y - 1.25*eye.y/max(nv,0.1);
    float shelter = 1.0 - 0.92*smoothstep(0.60,1.66,height);
    ALBEDO = pigment.rgb * 0.19;
    METALLIC = metal_gain;
    ROUGHNESS = rough_gain;
    SPECULAR = dielectric;
    vec3 haze = mix(vec3(0.0021,0.00165,0.00072),vec3(0.0086,0.0090,0.0074),shelter);
    EMISSION = haze / max(alpha,0.01);
    ALPHA = alpha;
}
