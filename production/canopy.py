"""Build native UMDL detail levels from the full-detail meshes stored in this project.

The original triangle stream, vertex attributes and slot ordering are recoverable
from LOD0 and canopy.json. No external authoring project or Git history required.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT/'assets'
MATERIALS = ASSETS/'Materials/Sunward'
MODELS = ASSETS/'Models/Sunward'
SHADER = ASSETS/'Shaders/BLGL/SW_Canopy.shader'
SCENE = ASSETS/'Scenes/Sunward.xml'
LOOSE = ROOT/'scripts/LuaScripts/LocalBindings.lua'
RECORD = ROOT/'production/canopy.json'
LEAVES = ('banyan', 'crown', 'dead', 'fern', 'figLight', 'frond', 'hedge',
          'parrot', 'pinkBud', 'sage', 'shadowLeaf', 'tip', 'young')
NAMES = ('GroveFig', 'PalmettoFar', 'YoungPalm', 'StreetFig',
         'Boxwood_0', 'Boxwood_1', 'Boxwood_2',
         'Royal_0', 'Royal_1', 'Royal_2', 'Royal_3', 'WallAir')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False)+'\n').encode('utf8')


def thresholds(name):
    # Native size-normalised LOD distances, not world-space cutoffs.
    if name == 'WallAir':
        # Keep the thin concentric fan guard until it is only a few pixels.
        return (0, 42, 73, 120)
    if name.startswith('Boxwood'):
        return (0, 9, 15, 27)
    # Thin palm leaflets against the sky need their full transverse fold
    # for longer than the solid crowns and opaque branches beside them.
    if name.startswith('Royal_') or name in ('PalmettoFar', 'YoungPalm'):
        return (0, 10.5, 16, 26)
    if name == 'StreetFig':
        return (0, 6, 12, 22)
    return (0, 4.75, 9, 18)


def decode(blob):
    tag, one, size, mask, m, n = struct.unpack_from('<4s5I', blob)
    assert (tag, one, mask, m, n) == (b'UMDL', 1, 0x8f, 0, 0)
    vertices = np.frombuffer(blob, '<f4', size*13, 24).reshape(-1, 13)
    off = 24+size*52
    one, count, width = struct.unpack_from('<3I', blob, off)
    assert one == 1 and width in (2, 4)
    indices = np.frombuffer(blob, f'<u{width}', count, off+12)
    assert indices.max() < size
    off += 12+count*width
    slots, = struct.unpack_from('<I', blob, off)
    off += 4
    groups, cuts = [], []
    for _ in range(slots):
        bones, levels = struct.unpack_from('<II', blob, off)
        off += 8
        assert not bones and levels in (1, 4)
        distances, sections = [], []
        for _ in range(levels):
            d, prim, vb, ib, start, length = struct.unpack_from('<f5I', blob, off)
            off += 24
            assert not (prim or vb or ib or length % 3) and 0 < length <= count-start
            distances.append(d)
            sections.append(indices[start:start+length].astype('i4').reshape(-1, 3))
        groups.append(sections)
        cuts.append(distances)
    assert len(blob)-off == 32+12*slots and all(c == cuts[0] for c in cuts)
    return vertices, groups, blob[off:], cuts[0]


def encode(vertices, groups, tail, cuts):
    width = 2 if len(vertices) <= 65535 else 4
    data = bytearray(struct.pack('<4s5I', b'UMDL', 1, len(vertices), 0x8f, 0, 0))
    data.extend(vertices.astype('<f4', copy=False).tobytes())
    stream = np.concatenate([ix for slot in groups for ix in slot])
    assert stream.min() >= 0 and stream.max() < len(vertices)
    data.extend(struct.pack('<3I', 1, stream.size, width))
    data.extend(stream.astype(f'<u{width}').tobytes())
    data.extend(struct.pack('<I', len(groups)))
    at = 0
    for slot in groups:
        assert len(slot) == len(cuts)
        data.extend(struct.pack('<II', 0, len(slot)))
        for d, ix in zip(cuts, slot):
            assert len(ix)
            data.extend(struct.pack('<f5I', d, 0, 0, 0, at, ix.size))
            at += ix.size
    data.extend(tail)
    return bytes(data)


def recover(blob, rec):
    """Undo palette packing and split LOD0 into the exact authored surfaces."""
    vertices, slots, tail, _ = decode(blob)
    original = vertices[:rec['vertices']].copy()
    streams = dict(zip(rec['materials'], [g[0] for g in slots]))
    alpha = original.view('u1')[:, 27]
    result = []
    cursor = 0
    for name, count in zip(rec['source_materials'], rec['source_triangles']):
        if name in LEAVES:
            ix = streams['Canopy'][cursor:cursor+count]
            cursor += count
            assert np.all(alpha[ix] == 8+16*LEAVES.index(name))
            alpha[ix] = 255
        else:
            ix = streams[name]
        assert len(ix) == count
        result.append([ix])
    if cursor:
        assert cursor == len(streams['Canopy'])
    tail = tail[:32]+bytes.fromhex(rec['source_centers'])
    source = encode(original, result, tail, [0])
    assert sha(source) == rec['source_sha256'], 'LOD0 or slot structure changed'
    return source


def thin_surface(vertices, ix, cell):
    """Collapse short subpixel edges to existing vertices, keeping UV islands
    separate between sections. The near mesh and the collision mesh never use this.
    """
    idx = np.unique(ix)
    p = vertices[idx, :3]
    key = np.floor(p/cell + .5).astype('i4')
    _, take, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
    rep = idx[take][inverse.ravel()]
    # Do not weld face normals or UV seams if the position did not move.
    rep = np.where(np.all(vertices[rep, :3] == p, axis=1), idx, rep)
    edges = rep[np.searchsorted(idx, ix)]
    good = (edges[:, 0] != edges[:, 1]) & (edges[:, 0] != edges[:, 2]) & (edges[:, 1] != edges[:, 2])
    tri = edges[good]
    if not len(tri):
        return ix
    coords = vertices[tri, :3]
    normal = np.cross(coords[:, 1]-coords[:, 0], coords[:, 2]-coords[:, 0])
    tri = tri[(normal*normal).sum(1) > 1.e-18]
    if not len(tri):
        return ix
    _, first = np.unique(np.sort(tri, axis=1), axis=0, return_index=True)
    return tri[np.sort(first)]


def leaf_patches(vertices, ix):
    # Authoring topology: folded diamonds (figs) and two-segment blades
    # (palm leaflets). The remaining tubes, seed heads and stems are separate.
    uvs = vertices[ix, 7:9]
    start = ((uvs[:, 0, 0] == 0) & (uvs[:, 0, 1] == .5) &
             (abs(uvs[:, 1:, 1].min(1)-.02) < 1e-5))
    used = np.zeros(len(ix), bool)
    patches = []
    for length, u, corners in ((4, .5, [0, 1, 5, 8]), (8, 1/3, [0, 1, 5, 11, 16, 14])):
        rows = np.flatnonzero(start & (abs(uvs[:, 1, 0]-u) < 1.e-4))
        if not len(rows):
            continue
        span = rows[:, None]+np.arange(length)
        assert not used[span].any()
        used[span] = True
        # Opposite sides of a palm have the opposite triangle winding.
        oriented = ix[span].copy()
        flip = uvs[rows, 1, 1] > .25
        oriented[flip] = oriented[flip][:, :, [0, 2, 1]]
        hull = oriented.reshape(len(span), -1)[:, corners]
        uv = vertices[hull, 7:9]
        assert np.allclose(uv[:, len(corners)//2], [1, .5])
        assert (uv[:, 1, 1] < .1).all() and (uv[:, -1, 1] > .9).all()
        hull[flip, 1:] = hull[flip, 1:][:, ::-1]
        patches.append(hull)
    return patches, ix[~used]


def spatial_order(points):
    # Interleave 10 bits per axis to stratify the samples across the crown.
    low = points.min(0)
    xyz = np.rint(1023*(points-low)/np.maximum(np.ptp(points, axis=0), .00001)).astype('u4')
    code = np.zeros(len(points), 'u4')
    for bit in range(10):
        for j in range(3):
            code |= ((xyz[:, j] >> bit) & 1) << (bit*3+j)
    return np.argsort(code, kind='stable')


def simplify(name, vertices, mats, arrays):
    """LOD0 retains every authored triangle. Higher levels use whole blades.
    The same labelled RGB attributes, normals and UVs remain on all levels.
    """
    v = vertices.copy()
    assert (v.view('u1')[:, 27] == 255).all()
    lower, upper = v[:, :3].min(0), v[:, :3].max(0)
    span = max(upper-lower)
    opaque, leaves = {}, []
    for mat, ix in zip(mats, arrays):
        if mat in LEAVES:
            v.view('u1')[:, 27][ix] = 8+16*LEAVES.index(mat)
            leaves.append(ix)
        else:
            opaque[mat] = ix
    names, groups = list(opaque), []
    extra, cursor = [v], len(v)
    steps = (0.003, 0.007, 0.014)
    if name == 'WallAir':
        steps = (.022, .052, .105)
    if name.startswith('Boxwood'):
        steps = (.0075, .018, .036)
    for mat, ix in opaque.items():
        levels = [ix]
        for step in steps:
            trial = thin_surface(v, ix, step*span)
            levels.append(trial if len(trial) < len(levels[-1]) else levels[-1])
        groups.append(levels)
    if leaves:
        names.append('Canopy')
        combined = np.concatenate(leaves)
        levels = [[combined], [], [], []]
        for ix in leaves:
            patches, stems = leaf_patches(v, ix)
            if len(stems):
                for level, step in enumerate(steps, 1):
                    levels[level].append(thin_surface(v, stems, span*step*.66))
            for hull in patches:
                # Fan winding follows the two original sides of each folded leaf.
                n = hull.shape[1]
                fan = [[0, 1, 2], [0, 2, 3]] if n == 4 else [
                    [0, 1, 5], [1, 2, 4], [1, 4, 5], [2, 3, 4]]
                centers = v[hull, :3].mean(1)
                order = spatial_order(centers)
                levels[1].append(hull[:, fan].reshape(-1, 3))
                for level, stride in ((2, 2), (3, 4)):
                    # Small accent groups retain every blossom. For denser
                    # crowns expand surviving leaves, conserving projected area.
                    keep = order[::stride] if len(order) >= 36 else order
                    use = hull[keep]
                    patch = v[use].copy()
                    center = centers[keep, None, :]
                    gain = min(1.84, (len(order)/len(keep))**.46)
                    scale = center+(patch[:, :, :3]-center)*gain
                    patch[:, :, :3] = np.clip(scale, lower, upper)
                    extra.append(patch.reshape(-1, 13))
                    indices = np.arange(cursor, cursor+use.size, dtype='i4').reshape(use.shape)
                    cursor += use.size
                    levels[level].append(indices[:, fan].reshape(-1, 3))
        groups.append([np.concatenate(parts) for parts in levels])
    return np.concatenate(extra), names, groups


def convert(name, source, mats):
    v, slots, tail, cuts = decode(source)
    assert cuts == [0] and len(mats) == len(slots)
    arrays = [g[0] for g in slots]
    vertices, names, groups = simplify(name, v, mats, arrays)
    merged = [vertices[g[0].ravel(), :3].mean(0, dtype=np.float64) for g in groups]
    end = tail[:32] + np.asarray(merged, dtype='<f4').tobytes()
    result = encode(vertices, groups, end, thresholds(name))
    triangles = [sum(len(g[lod]) for g in groups) for lod in range(4)]
    assert all(a > b for a, b in zip(triangles, triangles[1:]))
    rec = dict(source_sha256=sha(source), sha256=sha(result), vertices=len(v),
               source_centers=tail[32:].hex(), source_materials=mats,
               source_triangles=[len(g) for g in arrays], materials=names,
               triangles=triangles, distances=thresholds(name))
    # Lossless round trip also proves that no full-detail vertices were shared
    # between two incompatible palette entries.
    assert recover(result, rec) == source
    return result, rec


def palette():
    # Each source uses the same samplers and PBR response. The per-vertex
    # selector replaces only the previously unused alpha, preserving baked AO.
    root = ET.Element('material')
    ET.SubElement(root, 'surfaceshader', name='Shaders/BLGL/SW_Canopy.shader')
    samplers = None
    uniforms, cases = [], []
    for i, name in enumerate(LEAVES):
        src = ET.parse(MATERIALS/(name+'.xml'))
        assert src.find('surfaceshader').get('name') == 'Shaders/BLGL/SW_Foliage.shader'
        textures = src.findall('surfacetexture')
        if samplers is None:
            samplers = [t.attrib for t in textures]
            root.extend(textures)
        assert [t.attrib for t in textures] == samplers
        params = {a.get('name'): a.get('value') for a in src.findall('parameter')}
        assert [float(params[k]) for k in ['tiling', 'metal_gain', 'glow']] == [1, 0, 0]
        rgb = params['pigment'].split()
        assert float(rgb[3]) == 1
        value = ' '.join(rgb[:3]+[params['rough_gain']])
        key = 'leaf_'+name
        ET.SubElement(root, 'parameter', name=key, value=value)
        uniforms.append(f'uniform vec4 {key} : source_color = vec4(1.0);')
        if i:
            cases.append(f'    if (COLOR.a > {16*i/255:.9f}) {{ leaf_properties = {key}; }}')
        else:
            cases.append(f'    leaf_properties = {key};')
    ET.indent(root, space='  ')
    xml = ET.tostring(root, encoding='utf8', xml_declaration=True)+b'\n'
    header = (SHADER.parent/'SW_Foliage.shader').read_text('utf8').split('uniform vec4 pigment')[0]
    shader = header + '\n'.join(uniforms) + """
// RGB is the authored pigment, A is the per-species roughness multiplier.
varying vec4 leaf_properties;

void vertex() {
""" + '\n'.join(cases) + """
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
"""
    return shader.encode('utf8'), xml


def generated_id(path):
    key = ('sunward:canopy:1/'+path.relative_to(ROOT).as_posix()).encode()
    return base64.urlsafe_b64encode(hashlib.sha256(key).digest()[:18]).decode()


def build():
    previous = json.loads(RECORD.read_text('utf8')) if RECORD.exists() else None
    # WallAir has four LODs and a second, reversible paint palette.
    from street_materials import RECORD as batch_file, unpack, pack
    batches = json.loads(batch_file.read_text('utf8')) if batch_file.exists() else None
    batched = batches['models'] if batches else {}
    scene = SCENE.read_bytes()
    refs = dict(re.findall(r'\["uuid://([\w-]*)"\]="([^"]+)"', LOOSE.read_text('utf8')))
    registry = {p.stem: json.loads(p.with_name(p.name+'.meta').read_text('utf8'))['uuid']
                for p in MATERIALS.glob('*.xml')}
    new_material = MATERIALS/'Canopy.xml'
    shader, mat = palette()
    generated = {SHADER: shader, new_material: mat}
    for p in (SHADER, new_material):
        generated[p.with_name(p.name+'.meta')] = json_bytes({'uuid': generated_id(p)})
    registry['Canopy'] = generated_id(new_material)
    refs[registry['Canopy']] = new_material.relative_to(ASSETS).as_posix()
    authored = {}
    instances = {k: 0 for k in NAMES}
    for c in ET.fromstring(scene).iter('component'):
        if c.get('type') != 'StaticModel':
            continue
        attrs = {a.get('name'): a.get('value') for a in c.findall('attribute')}
        name = Path(refs[attrs['Model'].split('//')[1]]).stem
        if name not in instances:
            continue
        materials = [Path(refs[u[7:]]).stem for u in attrs['Material'].split(';')[1:]]
        assert authored.setdefault(name, materials) == materials, name
        instances[name] += 1
    info = {}
    for name in NAMES:
        path = MODELS/(name+'.mdl')
        source = path.read_bytes()
        if name in batched:
            bundle = batched[name]
            assert authored[name] == bundle['materials']
            source = unpack(source, bundle)
            authored[name] = bundle['source_materials']
        if previous:
            rec = previous['models'][name]
            assert authored[name] == rec['materials'] and sha(source) == rec['sha256'], name
            source = recover(source, rec)
            mats = rec['source_materials']
        else:
            mats = authored[name]
        generated[path], rec = convert(name, source, mats)
        if name in batched:
            targets = {mat: (slot, selector) for mat, (slot, selector, _) in
                       zip(mats, bundle['sections']) if selector is not None}
            generated[path], layout = pack(generated[path], mats, targets)
            layout['instances'] = instances[name]
            batched[name] = layout
        rec['instances'] = instances[name]
        info[name] = rec
    # Use the model UUID to scope replacements. Vehicle slots, transforms,
    # physics and all unrelated attributes remain byte-for-byte intact.
    for name, rec in info.items():
        if authored[name] == rec['materials']:
            continue
        def attribute(names):
            values = ';'.join('uuid://'+registry[key] for key in names)
            return ('<attribute name="Material" value="Material;'+values+'" />').encode()
        before, after = attribute(authored[name]), attribute(rec['materials'])
        uid = json.loads((MODELS/(name+'.mdl.meta')).read_text('utf8'))['uuid']
        pattern = rb'(<attribute name="Model" value="Model;uuid://'+uid.encode()+rb'" />\s*)'+re.escape(before)
        scene, hits = re.subn(pattern, lambda m: m[1]+after, scene)
        assert hits == instances[name], (name, hits, instances[name])
    used = set(re.findall(r'uuid://([\w-]+)', scene.decode('utf8')))
    header = LOOSE.read_text('utf8').split('return {')[0]
    lines = [f'    ["uuid://{key}"]="{refs[key]}",' for key in sorted(used)]
    generated[LOOSE] = (header+'return {\n'+'\n'.join(lines)+'\n}\n').encode()
    generated[SCENE] = scene
    removed = sum((len(v['source_materials'])-len(v['materials']))*v['instances'] for v in info.values())
    generated[RECORD] = json_bytes(dict(models=info, palette=LEAVES, slots_saved=removed, bindings=len(used)))
    if batches:
        generated[batch_file] = json_bytes(batches)
    return generated


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='write reviewed changes to generated LODs')
    params = parser.parse_args()
    files = build()
    changed = [p for p, data in files.items() if not p.is_file() or p.read_bytes() != data]
    for p in changed:
        print(p.relative_to(ROOT))
    if changed and not params.write:
        raise SystemExit('Generated assets differ. Review inputs before rebuilding with --write.')
    if params.write:
        known = {row[66:]: row[:64] for row in (ROOT/'SHA256SUMS.txt').read_text('utf8').splitlines()}
        for p in changed:
            if p.exists() and sha(p.read_bytes()) != known.get(p.relative_to(ROOT).as_posix()):
                raise RuntimeError(f'Unrecognised output {p}')
        for p in changed:
            p.write_bytes(files[p])
    print('Verified full-detail geometry and palette for', len(NAMES), 'meshes.')
