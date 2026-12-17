shader_type spatial;
render_mode shading_model_clearcoat, cull_back;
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

// Linear paint base. The three visible layers share the geometric normal.
// Metallic pigments, a subpixel-filtered flake response and a dielectric clearcoat.
uniform vec4 lacquer = vec4(0.53, 0.009, 0.007, 0.35);
uniform vec4 finish = vec4(0.23, 0.09, 0.3, 1.0);
uniform sampler2D flakes : filter_linear_mipmap_anisotropic, repeat_enable;
varying vec3 panel_pos;
varying vec3 panel_normal;

void vertex() {
    panel_pos = VERTEX;
    panel_normal = NORMAL;
}

void fragment() {
    vec3 n = normalize(NORMAL);
    vec3 v = normalize(CAMERA_POSITION_WORLD - VERTEX);
    float nv = clamp(dot(n, v), 0.0, 1.0);
    float edge = 1.0 - nv;
    vec3 r = reflect(-v, n);
    vec3 weights = pow(abs(panel_normal), vec3(4.0));
    weights /= max(dot(weights, vec3(1.0)), 0.001);
    vec3 q = panel_pos * 1.54;
    vec3 grain = texture(flakes, q.yz).rgb * weights.x
               + texture(flakes, q.zx).rgb * weights.y
               + texture(flakes, q.xy).rgb * weights.z;
    float cover = 1.0 - smoothstep(0.0008, 0.0046, length(fwidth(panel_pos)));
    float spark = (grain.r - 0.49) * cover * finish.z;
    float peel = grain.g - 0.5;
    float accessibility = clamp(COLOR.r, 0.08, 1.0);
    vec3 pigment = lacquer.rgb * (0.61 + 0.39 * sqrt(nv)) * (1.0 + spark * 0.64);
    vec3 sky = local_return(r, VERTEX);
    float fresnel = 0.043 + 0.957 * pow(edge, 5.0);
    vec3 mirror = sky * (fresnel * 0.69 + 0.094 * lacquer.a * sqrt(lacquer.rgb));
    ALBEDO = pigment * mix(0.63, 1.0, accessibility);
    METALLIC = lacquer.a;
    ROUGHNESS = clamp(finish.x - 0.084*spark + 0.017*peel, 0.10, 0.46);
    SPECULAR = 0.48;
    AO = accessibility;
    CLEARCOAT = 0.98;
    CLEARCOAT_ROUGHNESS = clamp(finish.y + 0.022*peel, 0.055, 0.20);
    EMISSION = mirror * finish.w * accessibility;
}
