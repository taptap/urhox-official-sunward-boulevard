shader_type spatial;
render_mode shading_model_unlit, world_vertex_coords, cull_disabled;
varying vec3 source_p;
void vertex() {
    vec3 pos = VERTEX.zxy;
    source_p = pos;
    float h = clamp((pos.z-1.464)/0.205,0.0,1.0);
    float p = pos.y*19.2+pos.x*24.0-TIME*8.32;
    float q = TIME*14.7+pos.y*48.0+pos.z*21.0;
    VERTEX += h*0.01*vec3(1.41*sin(p)+1.26*cos(q),3.092*sin(p-0.43)+1.432*sin(q),1.84*sin(1.28*p)+0.84*cos(q));
}
void fragment() {
    float h = clamp((source_p.z-1.453)/0.23,0.0,1.0);
    float p = TIME*8.13+source_p.y*32.2-source_p.z*30.7;
    float f = 0.74+0.162*sin(p)+0.106*sin(1.47*p+source_p.x*52.0);
    vec3 fire_color = mix(vec3(4.85,1.401,0.147),vec3(2.27,0.18,0.0172),smoothstep(0.19,0.966,h));
    float c = smoothstep(1.4127,1.4856,source_p.z);
    ALBEDO = fire_color*f*mix(0.235,1.05,c);
}
