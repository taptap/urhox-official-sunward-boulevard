shader_type spatial;
render_mode shading_model_pbr, world_vertex_coords, blend_mix, cull_back, depth_draw_never;

// The same exterior view is shared by coplanar panes. Only the front of
// each closed glass box is composited, so slab thickness cannot ghost the image.
uniform sampler2D street_image : hint_default_black, filter_linear, repeat_disable;
uniform vec4 pigment : source_color = vec4(0.117,0.191,0.202,0.154);
uniform float rough_gain = 0.048;
uniform float metal_gain = 0.123;
uniform float dielectric = 0.26;
uniform float mirror_strength = 0.0;
uniform float reflection_gain = 0.083;

void fragment() {
    vec3 eye = normalize(CAMERA_POSITION_WORLD - VERTEX);
    float nv = clamp(abs(dot(normalize(NORMAL),eye)), 0.0, 1.0);
    float fresnel = 0.041 + 0.959*pow(1.0-nv, 5.0);
    float alpha = clamp(pigment.a*2.92 + 0.44*fresnel, 0.0, 0.87);

    // A soft, warm exterior return. The awning shades upward rays. The glass
    // still reflects pavement and furniture near the sill and door.
    vec2 delta = vec2(0.00117,0.00208)*(0.72+9.0*rough_gain);
    vec3 street = texture(street_image,SCREEN_UV).rgb * 0.32;
    street += texture(street_image,SCREEN_UV+delta).rgb * 0.17;
    street += texture(street_image,SCREEN_UV-delta).rgb * 0.17;
    street += texture(street_image,SCREEN_UV+vec2(delta.x,-delta.y)).rgb * 0.17;
    street += texture(street_image,SCREEN_UV+vec2(-delta.x,delta.y)).rgb * 0.17;
    float height = VERTEX.y - 1.25*eye.y/max(nv,0.1);
    float shelter = 1.0 - 0.92*smoothstep(0.60,1.66,height);
    float gain = reflection_gain * shelter * (0.70+0.37*(1.0-nv)) + 0.09*fresnel;
    vec3 reflected = street * vec3(1.0,0.95,0.89) * mirror_strength * gain;
    ALBEDO = pigment.rgb * 0.19;
    METALLIC = metal_gain;
    ROUGHNESS = rough_gain;
    SPECULAR = dielectric;
    vec3 haze = mix(vec3(0.0021,0.00165,0.00072),vec3(0.0086,0.0090,0.0074),shelter);
    EMISSION = (reflected+haze) / max(alpha,0.01);
    ALPHA = alpha;
}
