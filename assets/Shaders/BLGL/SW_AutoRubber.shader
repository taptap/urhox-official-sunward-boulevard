shader_type spatial;
render_mode shading_model_pbr, cull_back;

uniform sampler2D sidewall : filter_linear_mipmap_anisotropic, repeat_enable;
varying vec3 tyre_normal;
varying vec3 tyre_pos;

void vertex() {
    tyre_normal = NORMAL;
    tyre_pos = VERTEX;
}

void fragment() {
    vec3 relief = texture(sidewall,UV).rgb;
    float wall = smoothstep(0.36,0.86,abs(tyre_normal.x));
    float ring = relief.r*wall;
    float stripe = abs(fract((abs(tyre_pos.x)+0.005)*22.4)-0.5);
    float cut = (1.0-smoothstep(0.031,0.082,stripe))*(1.0-wall);
    float closeup = 1.0 - smoothstep(0.004,0.015,length(fwidth(tyre_pos)));
    float scuff = (relief.b-0.5)*0.10;
    float stamp = (relief.g-0.5)*wall;
    vec3 rubber = mix(vec3(0.021,0.022,0.022),vec3(0.012,0.013,0.015),wall);
    ALBEDO = rubber*(0.56+0.44*COLOR.r)*(1.0+ring*0.28+(1.07*stamp-0.55*cut+scuff)*closeup);
    ROUGHNESS = clamp(0.72-0.12*wall-0.132*ring+0.035*cut+scuff,0.40,0.84);
    METALLIC = 0.0;
    SPECULAR = 0.30;
    AO = max(COLOR.r,0.06);
}
