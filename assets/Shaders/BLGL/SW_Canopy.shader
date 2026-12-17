shader_type spatial;
render_mode shading_model_pbr, cull_disabled;

uniform sampler2D diffuse_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D relief_tex : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D mask_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec4 leaf_banyan : source_color = vec4(1.0);
uniform vec4 leaf_crown : source_color = vec4(1.0);
uniform vec4 leaf_dead : source_color = vec4(1.0);
uniform vec4 leaf_fern : source_color = vec4(1.0);
uniform vec4 leaf_figLight : source_color = vec4(1.0);
uniform vec4 leaf_frond : source_color = vec4(1.0);
uniform vec4 leaf_hedge : source_color = vec4(1.0);
uniform vec4 leaf_parrot : source_color = vec4(1.0);
uniform vec4 leaf_pinkBud : source_color = vec4(1.0);
uniform vec4 leaf_sage : source_color = vec4(1.0);
uniform vec4 leaf_shadowLeaf : source_color = vec4(1.0);
uniform vec4 leaf_tip : source_color = vec4(1.0);
uniform vec4 leaf_young : source_color = vec4(1.0);
// RGB is the authored pigment, A is the per-species roughness multiplier.
varying vec4 leaf_properties;

void vertex() {
    leaf_properties = leaf_banyan;
    if (COLOR.a > 0.062745098) { leaf_properties = leaf_crown; }
    if (COLOR.a > 0.125490196) { leaf_properties = leaf_dead; }
    if (COLOR.a > 0.188235294) { leaf_properties = leaf_fern; }
    if (COLOR.a > 0.250980392) { leaf_properties = leaf_figLight; }
    if (COLOR.a > 0.313725490) { leaf_properties = leaf_frond; }
    if (COLOR.a > 0.376470588) { leaf_properties = leaf_hedge; }
    if (COLOR.a > 0.439215686) { leaf_properties = leaf_parrot; }
    if (COLOR.a > 0.501960784) { leaf_properties = leaf_pinkBud; }
    if (COLOR.a > 0.564705882) { leaf_properties = leaf_sage; }
    if (COLOR.a > 0.627450980) { leaf_properties = leaf_shadowLeaf; }
    if (COLOR.a > 0.690196078) { leaf_properties = leaf_tip; }
    if (COLOR.a > 0.752941176) { leaf_properties = leaf_young; }
}

void fragment() {
    vec3 base = texture(diffuse_tex, UV).rgb * leaf_properties.rgb * COLOR.rgb;
    vec3 masks = texture(mask_tex, UV).rgb;
    ALBEDO = base;
    ROUGHNESS = clamp(masks.g * leaf_properties.a, 0.038, 1.0);
    METALLIC = 0.0;
    AO = masks.r;
    NORMAL_MAP = texture(relief_tex, UV).rgb;
    BACKLIGHT = base * 0.65;
}
