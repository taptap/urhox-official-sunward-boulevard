shader_type spatial;
render_mode shading_model_pbr, cull_back;

// Authored upholstery, stitches, perforations, carbon weave, dashboard and badges.
uniform sampler2D pattern_map : source_color, hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec4 stock = vec4(0.07,0.07,0.07,0.6);
uniform vec4 surface = vec4(0.1,0.0,0.0,0.0);

void fragment() {
    vec3 cloth = texture(pattern_map, UV).rgb;
    float access = max(COLOR.r, 0.09);
    float grain = dot(cloth,vec3(0.299,0.587,0.114));
    vec3 c = stock.rgb * mix(vec3(1.0),cloth,surface.z);
    ALBEDO = c * mix(0.56,1.0,access);
    ROUGHNESS = clamp(stock.a + surface.w*(0.24-grain), 0.085, 0.94);
    METALLIC = surface.x;
    SPECULAR = 0.39;
    AO = access;
    EMISSION = c * surface.y;
}
