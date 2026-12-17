shader_type spatial;
render_mode shading_model_pbr, blend_mix, cull_back, depth_draw_never;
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

// Tinted laminated glass and thinner optical covers share the local street
// but use different extinction, opacity, dispersion tint and surface finish.
uniform vec4 tint = vec4(0.009, 0.021, 0.023, 0.32);
uniform vec4 optics = vec4(0.064, 0.75, 0.0, 0.0);

void fragment() {
    vec3 normal = normalize(NORMAL);
    vec3 view_vec = normalize(CAMERA_POSITION_WORLD - VERTEX);
    float ndv = clamp(abs(dot(normal,view_vec)), 0.0, 1.0);
    float grazing = pow(1.0-ndv, 5.0);
    float fresnel = 0.043 + 0.957*grazing;
    vec3 image = local_return(reflect(-view_vec,normal), VERTEX);
    float density = 1.0 - pow(1.0 - tint.a, 1.0 / max(ndv,0.36));
    float alpha = clamp(density + (1.0-density)*fresnel, 0.075, 0.96);
    vec3 reflection = (0.33 + 0.67*COLOR.r) * image * (0.043 + 0.55*fresnel) * optics.y;
    ALBEDO = tint.rgb;
    ROUGHNESS = optics.x;
    METALLIC = 0.0;
    SPECULAR = 0.44;
    EMISSION = reflection / max(alpha,0.12) + optics.z*tint.rgb;
    ALPHA = alpha;
}
