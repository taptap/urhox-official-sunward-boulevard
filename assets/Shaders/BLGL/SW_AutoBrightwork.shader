shader_type spatial;
render_mode shading_model_pbr, cull_back;
// RGB plate of this bay, projected onto an octahedron with the sky at its centre.
// The pavement is treated as a plane and the street walls as a distant hull.
// Preserve the real sun and the engine's SSR. This term supplies off-screen detail.
uniform sampler2D bay_map : source_color, filter_linear_mipmap, repeat_disable;
uniform vec4 bay = vec4(0.0, 1.05, 0.0, 1.0);

vec3 local_return(vec3 ray, vec3 p) {
    float facade = mix(8.7, 38.0, smoothstep(0.07, 0.55, ray.y));
    float pavement = max(p.y, 0.045) / max(-ray.y, 0.0001);
    vec3 r = p - bay.xyz + ray * min(facade, pavement);
    r /= max(dot(abs(r), vec3(1.0)), 0.0001);
    vec2 uv = r.xz;
    if (r.y < 0.0) {
        uv = (1.0 - abs(uv.yx)) * (step(vec2(0.0), uv) * 2.0 - 1.0);
    }
    vec3 c = texture(bay_map, uv * 0.5 + 0.5).rgb;
    return c * (0.62 + 0.64 * c) * bay.w;
}

// Brushed aluminium, diamond-cut wheel faces, chrome, polished black trim.
uniform vec4 alloy = vec4(0.54,0.55,0.57,0.20);
uniform vec4 polish = vec4(0.92,0.22,0.0,0.0);

void fragment() {
    vec3 n = normalize(NORMAL);
    vec3 v = normalize(CAMERA_POSITION_WORLD - VERTEX);
    float nv = clamp(dot(n,v),0.0,1.0);
    float occlusion = max(COLOR.r,0.08);
    vec3 c = local_return(reflect(-v,n), VERTEX);
    float fresnel = pow(1.0-nv,4.0);
    ALBEDO = alloy.rgb * (0.52 + 0.48*occlusion);
    ROUGHNESS = alloy.a;
    METALLIC = polish.x;
    SPECULAR = 0.5;
    AO = occlusion;
    EMISSION = c*(polish.y+0.16*fresnel)*occlusion*mix(vec3(1.0),alloy.rgb,0.32);
}
