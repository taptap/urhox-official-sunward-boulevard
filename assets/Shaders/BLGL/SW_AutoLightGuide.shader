shader_type spatial;
render_mode shading_model_clearcoat, cull_back;

// Inner optics only. Exterior covers are true translucent geometry.
// A resolved horizontal light guide retains structure when photographed close up.
uniform vec4 phosphor = vec4(0.87,0.947,1.0,0.58);
uniform vec4 settings = vec4(0.12,0.24,0.08,0.0);
varying vec3 optic_pos;

void vertex() {
    optic_pos = VERTEX;
}

void fragment() {
    vec3 v = normalize(CAMERA_POSITION_WORLD - VERTEX);
    float nv = clamp(dot(normalize(NORMAL),v),0.0,1.0);
    float resolved = 1.0 - smoothstep(0.001,0.0045,length(fwidth(optic_pos)));
    float grooves = 0.5 + 0.5*cos(1760.0*optic_pos.y + 12.0*optic_pos.x);
    // A second, coarser set of facets stays visible through the clear cover.
    float band = 0.5 + 0.5 * sin(411.0*optic_pos.y + 6.0*optic_pos.z);
    float guide = 0.5 + 0.5 * cos(124.0*(optic_pos.z + abs(optic_pos.x)*0.55));
    float mask = 1.0 - smoothstep(0.004,0.014,length(fwidth(optic_pos)));
    float bias = (grooves-0.5)*resolved + (band-0.5)*mask*0.64;
    float caustic = mix(1.0, 0.68 + 0.48*guide + 0.19*band, mask);
    ALBEDO = phosphor.rgb * (0.41 + 0.13*bias);
    METALLIC = settings.x;
    SPECULAR = 0.51;
    ROUGHNESS = settings.y + 0.036*bias;
    CLEARCOAT = 0.88;
    CLEARCOAT_ROUGHNESS = settings.z;
    AO = max(COLOR.r, 0.25);
    EMISSION = phosphor.rgb * phosphor.a * (0.50 + 0.50*nv) * caustic * (1.0+0.40*bias);
}
