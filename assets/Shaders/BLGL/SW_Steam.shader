shader_type spatial;
render_mode shading_model_unlit, world_vertex_coords, cull_disabled, blend_mix, depth_draw_never;
varying float start_x;
void vertex() {
    vec3 p = VERTEX.zxy;
    start_x = p.x;
    float t = clamp(UV.y,0.0,1.0);
    float phase = t*8.37-TIME*2.08;
    float a = cos(phase+p.x*14.0);
    float b = sin(phase*1.27+p.y*7.1);
    VERTEX += (t*t+0.44*t)*0.01*vec3(1.82*b+0.79*a,1.38*sin(phase),2.39*a-2.19*t);
}
void fragment() {
    float v = clamp(UV.y,0.0,1.0);
    float theta = 6.283185*UV.x;
    float phase = 12.91*v-3.83*TIME+start_x*7.6;
    float ring = sin(theta*2.0+2.96*sin(phase*0.43)+phase);
    float edge = 0.5+0.5*cos(theta*3.0-2.4*sin(0.52*phase)+0.81*phase);
    float filaments = smoothstep(0.27,0.97,0.59*edge+0.41*(0.5+0.5*ring));
    float weight = smoothstep(0.005,0.123,v)*(1.0-smoothstep(0.244,0.992,v));
    ALBEDO = vec3(0.87,0.84,0.796);
    vec3 ray = normalize(CAMERA_POSITION_WORLD-VERTEX);
    float rim = smoothstep(0.04,0.77,abs(dot(NORMAL,ray)));
    float streak = 0.66+0.34*sin(phase*1.62+theta+sin(theta*4.0-0.77*phase));
    ALPHA = weight*rim*(0.0026+0.058*filaments)*streak;
}
