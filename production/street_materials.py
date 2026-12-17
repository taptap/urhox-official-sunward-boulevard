"""Rebuild Sunward's static material batches without changing the geometry.

The original material XML remains editable. Source groups can be recovered from
the native index buffers and the stored per-LOD lengths, even without Git.
"""
import argparse
import collections
import json
import re
import xml.etree.ElementTree as ET

import numpy as np

from canopy import (ASSETS, ROOT, SCENE, LOOSE, MATERIALS, MODELS, decode, encode,
                    generated_id, json_bytes, sha)

RECORD = ROOT/'production/street_materials.json'
SHADERS = ASSETS/'Shaders/BLGL'
TEXTURES = ASSETS/'Textures/Sunward'
ALIASES = {
    'flaked_M': 'blade_M', 'palm_M': 'blade_M', 'powder_M': 'blade_M',
    'runoff_M': 'blade_M', 'streetPrint_N': 'neutral_N', 'ShopPrint_N': 'PromenadeInk_N',
}
# These are unorm data, not sRGB pigment. In particular, 128/255 is not 0.5.
PRINTS = {'streetPrint_D': (250, 245), 'PromenadeInk_D': (255, 227), 'ShopPrint_D': (255, 225)}
FAMILIES = {'powder_D': 'Powder', 'stucco_D': 'Plaster', 'brushed_D': 'Metal',
            'neutral_D': 'Plain', 'blade_D': 'Garden'}
TARGETS = {'WallAir', 'Condenser', 'MeterBox', 'Philodendron', 'WildLily'}


def xml_bytes(root):
    ET.indent(root, space='  ')
    return ET.tostring(root, encoding='utf8', xml_declaration=True)+b'\n'


def params(root):
    return {e.get('name'): e.get('value') for e in root.findall('parameter')}


def textures(root):
    return {e.get('name'): e.get('texture').split('/')[-1][:-4]
            for e in root.findall('surfacetexture')}


def specialize(source):
    """Replace only proven single-colour samples, preserving original PBR inputs."""
    root = ET.fromstring(source)
    changed = False
    for sampler in root.findall('surfacetexture'):
        tex = sampler.get('texture').split('/')[-1][:-4]
        if tex in ALIASES:
            sampler.set('texture', 'Textures/Sunward/'+ALIASES[tex]+'.png')
            changed = True
    shader = root.find('surfaceshader')
    maps = textures(root)
    base = maps.get('diffuse_tex')
    if shader.get('name') == 'Shaders/BLGL/SW_Surface.shader' and (base == 'neutral_D' or base in PRINTS):
        solid = base == 'neutral_D'
        shader.set('name', 'Shaders/BLGL/SW_'+('Solid' if solid else 'Print')+'.shader')
        if solid:
            assert maps['relief_tex'] == 'neutral_N' and maps['mask_tex'] == 'neutral_M'
        else:
            assert maps['mask_tex'] == base[:-1]+'M'
            assert maps['relief_tex'] in ('neutral_N', 'PromenadeInk_N')
            occlusion, roughness = PRINTS[base]
            ET.SubElement(root, 'parameter', name='print_mask',
                          value=f'{occlusion/255:.10g} {roughness/255:.10g} 0 1')
        for sampler in root.findall('surfacetexture'):
            if solid or sampler.get('name') != 'diffuse_tex':
                root.remove(sampler)
        changed = True
    return xml_bytes(root) if changed else source


def constant_shader(printing):
    source = (SHADERS/'SW_Surface.shader').read_text('utf8')
    lines = []
    for line in source.splitlines():
        if 'uniform sampler2D' in line and not (printing and 'diffuse_tex' in line):
            continue
        if not printing and 'vec2 coord =' in line:
            continue
        if not printing and 'vec4 texel =' in line:
            line = '    vec4 texel = vec4(1.0);'
        if 'vec3 masks =' in line:
            line = '    vec3 masks = ' + ('print_mask.rgb;' if printing else 'vec3(1.0, 1.0, 0.0);')
        if 'vec3 relief =' in line:
            line = '    vec3 relief = vec3(128.0/255.0, 128.0/255.0, 1.0);'
        if printing and 'void fragment()' in line:
            lines.append('uniform vec4 print_mask = vec4(1.0);')
        lines.append(line)
    return ('\n'.join(lines)+'\n').encode()


def family(root):
    shader = root.find('surfaceshader').get('name')
    if shader.endswith('/SW_Solid.shader'):
        return 'Plain'
    if not shader.endswith(('/SW_Surface.shader', '/SW_Foliage.shader')):
        return None
    return FAMILIES.get(textures(root).get('diffuse_tex'))


def palette(kind, sources, material):
    """Uniforms carry the exact source values. Only the selector is 8-bit."""
    ref = material[sources[0]]
    settings = params(ref)
    shader_name = 'SW_Street'+kind+'.shader'
    xml = ET.Element('material')
    ET.SubElement(xml, 'surfaceshader', name='Shaders/BLGL/'+shader_name)
    xml.extend(ref.findall('surfacetexture'))
    header = ['shader_type spatial;',
              'render_mode shading_model_pbr, '+('cull_disabled;' if kind == 'Garden' else 'cull_back;')]
    if kind != 'Plain':
        header += [line for line in (SHADERS/'SW_Surface.shader').read_text('utf8').splitlines()
                   if line.startswith('uniform sampler2D')]
        header.append('uniform float tiling = 1.0;')
        ET.SubElement(xml, 'parameter', name='tiling', value=settings['tiling'])
    body = []
    for i, name in enumerate(sources):
        original = material[name]
        p = params(original)
        assert family(original) == kind and textures(original) == textures(ref)
        assert (kind == 'Plain' or p['tiling'] == settings['tiling']) and float(p['glow']) == 0
        assert float(p.get('sky_visibility', 1)) == 1
        rgba = p['pigment'].split()
        assert float(rgba[3]) == 1 and i < 24
        value = ' '.join(rgba[:3]+[p['rough_gain']])
        header.append(f'uniform vec4 sw_{name} : source_color = vec4(1.0);')
        ET.SubElement(xml, 'parameter', name='sw_'+name, value=value)
        stmt = f'sw_tint = sw_{name}; sw_metal = {float(p["metal_gain"])};'
        body.append('    '+(f'if (COLOR.a > {10*i/255:.9f}) {{ {stmt} }}' if i else stmt))
    uniforms = '\n'.join(header)
    vertex = '\n'.join(body)
    if kind == 'Plain':
        samples = """    vec3 base = sw_tint.rgb * COLOR.rgb;
    vec3 masks = vec3(1.0, 1.0, 0.0);
    vec3 relief = vec3(128.0/255.0, 128.0/255.0, 1.0);"""
    else:
        samples = """    vec2 coord = UV * tiling;
    vec3 base = texture(diffuse_tex, coord).rgb * sw_tint.rgb * COLOR.rgb;
    vec3 masks = texture(mask_tex, coord).rgb;
    vec3 relief = texture(relief_tex, coord).rgb;"""
    if kind == 'Garden':
        extra = '    BACKLIGHT = base * 0.65;\n'
    else:
        extra = ''
    shader = f"""{uniforms}

// Generated by production/street_materials.py. The source RGB retains its AO.
varying vec4 sw_tint;
varying float sw_metal;
void vertex() {{
{vertex}
}}

void fragment() {{
{samples}
    ALBEDO = base;
    ROUGHNESS = clamp(masks.g * sw_tint.a, 0.038, 1.0);
    METALLIC = sw_metal;
    AO = masks.r;
    NORMAL_MAP = relief;
{extra}}}
"""
    return {SHADERS/shader_name: shader.encode(), MATERIALS/('Street'+kind+'.xml'): xml_bytes(xml)}


def unpack(blob, layout):
    v, groups, tail, distances = decode(blob)
    vertices = v.copy()
    alpha = vertices.view('u1')[:, 27]
    packed = dict(zip(layout['materials'], groups))
    offsets = {key: [0]*len(distances) for key in packed}
    source = []
    for slot, selector, lengths in layout['sections']:
        levels = []
        for level, length in enumerate(lengths):
            offset = offsets[slot][level]
            part = packed[slot][level][offset:offset+length]
            assert len(part) == length
            if selector is not None:
                assert np.all(v.view('u1')[:, 27][part] == selector)
                alpha[part] = 255
            levels.append(part)
            offsets[slot][level] += length
        source.append(levels)
    assert all(offsets[s] == list(map(len, group)) for s, group in packed.items())
    result = encode(vertices, source, tail[:32]+bytes.fromhex(layout['centers']), distances)
    assert sha(result) == layout['source_sha256']
    return result


def pack(blob, source_mats, targets):
    v, groups, tail, distances = decode(blob)
    vertices = v.copy()
    alpha = vertices.view('u1')[:, 27]
    assert np.all(alpha == 255) and len(groups) == len(source_mats)
    batches = {}
    recipe = []
    for key, levels in zip(source_mats, groups):
        slot, selector = targets.get(key, (key, None))
        dest = batches.setdefault(slot, [[] for _ in distances])
        if selector is not None:
            ids = np.unique(np.concatenate(levels))
            assert np.all(alpha[ids] == 255), 'shared vertex crossing material slots'
            alpha[ids] = selector
        recipe.append((slot, selector, list(map(len, levels))))
        for out, ix in zip(dest, levels):
            out.append(ix)
    packed = [[np.concatenate(lod) for lod in section] for section in batches.values()]
    centers = np.asarray([v[g[0].ravel(), :3].mean(0, dtype=np.float64) for g in packed], '<f4')
    result = encode(vertices, packed, tail[:32]+centers.tobytes(), distances)
    layout = dict(materials=list(batches), source_materials=source_mats, sections=recipe,
                  centers=tail[32:].hex(), source_sha256=sha(blob), sha256=sha(result))
    assert unpack(result, layout) == blob
    return result, layout


def build():
    old = json.loads(RECORD.read_text('utf8')) if RECORD.is_file() else {'models': {}}
    scene = SCENE.read_bytes()
    refs = dict(re.findall(r'\["uuid://([\w-]+)"\]="([^"]+)"', LOOSE.read_text('utf8')))
    files = {SHADERS/'SW_Solid.shader': constant_shader(False),
             SHADERS/'SW_Print.shader': constant_shader(True)}
    materials = {}
    registry = {}
    for path in sorted(MATERIALS.glob('*.xml')):
        if path.stem.startswith('Street') and path.stem[6:] in FAMILIES.values():
            continue
        contents = path.read_bytes()
        changed = specialize(contents)
        if changed != contents:
            files[path] = changed
        materials[path.stem] = ET.fromstring(changed)
        registry[path.stem] = json.loads(path.with_name(path.name+'.meta').read_text('utf8'))['uuid']
    counts = collections.Counter()
    actual = {}
    for model in ET.fromstring(scene).iter('component'):
        if model.get('type') != 'StaticModel':
            continue
        props = {el.get('name'): el.get('value') for el in model.findall('attribute')}
        name = refs[props['Model'].split('//')[1]].split('/')[-1][:-4]
        if name not in TARGETS and not re.fullmatch(r'(?:Bayside|Courtyard)\d\d', name):
            continue
        names = [refs[u[7:]].split('/')[-1][:-4] for u in props['Material'].split(';')[1:]]
        assert actual.setdefault(name, names) == names
        counts[name] += 1
    palettes = collections.defaultdict(set)
    grouping = {}
    for name, labels in actual.items():
        original = old['models'].get(name)
        if original:
            assert labels == original['materials']
            labels = original['source_materials']
        by_kind = collections.defaultdict(list)
        for key in labels:
            by_kind[family(materials[key])].append(key)
        grouping[name] = {}
        for kind, names in by_kind.items():
            if kind is not None and len(names) > 1:
                palettes[kind].update(names)
                grouping[name].update({n: kind for n in names})
    palettes = {k: sorted(v) for k, v in sorted(palettes.items())}
    for kind, sources in palettes.items():
        files.update(palette(kind, sources, materials))
        p = MATERIALS/('Street'+kind+'.xml')
        registry[p.stem] = generated_id(p)
        refs[registry[p.stem]] = p.relative_to(ASSETS).as_posix()
    for p in list(files):
        if p.parent == SHADERS or (p.stem.startswith('Street') and p.stem[6:] in palettes):
            files[p.with_name(p.name+'.meta')] = json_bytes({'uuid': generated_id(p)})
    layouts = {}
    for name, items in sorted(grouping.items()):
        if not items:
            continue
        path = MODELS/(name+'.mdl')
        blob = path.read_bytes()
        mats = actual[name]
        previous = old['models'].get(name)
        if previous:
            assert sha(blob) == previous['sha256'], path
            blob = unpack(blob, previous)
            mats = previous['source_materials']
        replacements = {n: ('Street'+k, 5+10*palettes[k].index(n)) for n, k in items.items()}
        files[path], rec = pack(blob, mats, replacements)
        rec.update(instances=counts[name])
        layouts[name] = rec
        if actual[name] == rec['materials']:
            continue

        def attr(order):
            values = ';'.join('uuid://'+registry[m] for m in order)
            return ('<attribute name="Material" value="Material;'+values+'" />').encode()

        uid = json.loads(path.with_name(path.name+'.meta').read_text('utf8'))['uuid']
        pattern = rb'(<attribute name="Model" value="Model;uuid://'+uid.encode()+rb'" />\s*)'+re.escape(attr(actual[name]))
        scene, hits = re.subn(pattern, lambda m: m[1]+attr(rec['materials']), scene)
        assert hits == counts[name], (name, hits, counts[name])
    used = set(re.findall(r'uuid://([\w-]+)', scene.decode('utf8')))
    header = LOOSE.read_text('utf8').split('return {')[0]
    body = [f'    ["uuid://{u}"]="{refs[u]}",' for u in sorted(used)]
    files[LOOSE] = (header+'return {\n'+'\n'.join(body)+'\n}\n').encode()
    files[SCENE] = scene
    saved = sum((len(g['source_materials'])-len(g['materials']))*g['instances'] for g in layouts.values())
    files[RECORD] = json_bytes(dict(aliases=ALIASES, palettes=palettes, models=layouts,
                                    slots_saved=saved, bindings=len(used)))
    return files


def verify_constants():
    from PIL import Image
    flat = {'neutral_D': (255, 255, 255), 'neutral_M': (255, 255, 0),
            'neutral_N': (128, 128, 255), 'PromenadeInk_N': (128, 128, 255)}
    flat.update({name[:-1]+'M': (*values, 0) for name, values in PRINTS.items()})
    for name, expected in flat.items():
        with Image.open(TEXTURES/(name+'.png')) as png:
            assert png.getextrema() == tuple((v, v) for v in expected), name
        if name != 'neutral_D':
            assert ET.parse(TEXTURES/(name+'.xml')).find('srgb').get('enable') == 'false', name


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='rebuild after editing source material parameters')
    args = parser.parse_args()
    verify_constants()
    files = build()
    changed = [p for p, data in files.items() if not p.is_file() or p.read_bytes() != data]
    if changed:
        print(*(p.relative_to(ROOT) for p in changed), sep='\n')
        if not args.write:
            raise SystemExit('Review source changes before using --write.')
        known = {row[66:]: row[:64] for row in (ROOT/'SHA256SUMS.txt').read_text('utf8').splitlines()}
        for path in changed:
            if path.exists() and sha(path.read_bytes()) != known.get(path.relative_to(ROOT).as_posix()):
                raise RuntimeError(f'Unrecognised output {path}')
        for path in changed:
            path.write_bytes(files[path])
    print('Verified constant samples and reversible material batches.')
