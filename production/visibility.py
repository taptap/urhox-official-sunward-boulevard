"""Bake conservative, omnidirectional street visibility from the actual scene.

Run from the project root with Python 3.11+ and NumPy. Only rectangular,
front-facing opaque triangle pairs can hide a drawable. No camera tracks,
rendered images, measured frame rates or distance LODs are used.
"""
import argparse
import base64
import functools
import hashlib
import itertools
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
SCRIPTS = ROOT / 'scripts/LuaScripts'
SCENE = ASSETS / 'Scenes/Sunward.xml'
OUTPUT = SCRIPTS / 'StreetCells.lua'
STEP = 2
EYE = (0.95, 3.65)
STANDING = (1.45, 2.05)
FINE = 65536
STATIC = set("""
    GroveFig PalmettoFar YoungPalm StreetFig Boxwood_0 Boxwood_1 Boxwood_2
    WallAir Condenser Philodendron MeterBox BoundaryRail OverheadVent ClubTender
    Planter MaintenanceFence WildLily RoseBox PeachBarrel PeachBox BistroSeat
    BistroTable Royal_0 Royal_1 Royal_2 UtilityPole Hydrant TreeWell AvenueLamp
""".split())


def fields(element):
    return {a.get('name'): a.get('value') for a in element.findall('attribute')}


def rotation(values):
    w, x, y, z = values / np.linalg.norm(values)
    return np.array([
        [1-2*(y*y+z*z), 2*(x*y-w*z), 2*(x*z+w*y)],
        [2*(x*y+w*z), 1-2*(x*x+z*z), 2*(y*z-w*x)],
        [2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y)]])


@functools.lru_cache(None)
def geometry(path):
    buf = path.read_bytes()
    tag, streams, nv, mask, _, _ = struct.unpack_from('<4s5I', buf)
    assert (tag, streams, mask) == (b'UMDL', 1, 0x8f), path
    points = np.frombuffer(buf, '<f4', nv*13, 24).reshape(-1, 13)[:, :3]
    off = 24 + 52*nv
    one, count, size = struct.unpack_from('<3I', buf, off)
    assert one == 1 and size in (2, 4)
    indices = np.frombuffer(buf, f'<u{size}', count, off+12)
    off += 12 + count*size
    slots, = struct.unpack_from('<I', buf, off)
    off += 4
    groups = []
    for _ in range(slots):
        bones, levels, _, mode, vb, ib, start, length = struct.unpack_from('<2If5I', buf, off)
        assert not (bones or mode or vb or ib) and levels >= 1, path
        groups.append(indices[start:start+length].reshape(-1, 3))
        # Only level zero can certify a wall. Detail meshes remain within its bounds.
        off += 8 + 24*levels
    corners = np.array(list(itertools.product(*zip(points.min(0), points.max(0)))))
    return points, groups, corners


def rectangles(triangles):
    """A matching bounding box alone does not prove coverage. Require four
    distinct corners, a shared diagonal and identical facing on both halves.
    """
    span = np.ptp(triangles, axis=1)
    large = (span[:, 1] > 3.8) & (np.maximum(span[:, 0], span[:, 2]) > 5)
    pairs = {}
    for tri in triangles[large & (np.minimum(span[:, 0], span[:, 2]) < 1e-5)]:
        lo, hi = tri.min(0), tri.max(0)
        axis = 0 if hi[0]-lo[0] < 1e-5 else 2
        side = 2-axis
        if lo[1] > .45 or hi[1] < 4.3:
            continue
        corners = {(int(u > lo[side]+.001), int(y > lo[1]+.001)) for u, y in tri[:, [side, 1]]}
        if len(corners) != 3:
            continue
        if not np.all(np.minimum(abs(tri-lo), abs(tri-hi)) < 1e-5):
            continue
        face = int(np.sign(np.cross(tri[1]-tri[0], tri[2]-tri[0])[axis]))
        key = (*np.round(lo, 5), *np.round(hi, 5), axis, face)
        if key in pairs:
            diagonal = corners & pairs[key]
            if diagonal in ({(0, 0), (1, 1)}, {(1, 0), (0, 1)}):
                yield axis, face, lo[axis], lo[side]+.06, hi[side]-.06, lo[1]+.025, hi[1]-.05
        pairs[key] = corners


def collect():
    refs = {uid: ASSETS / path for uid, path in re.findall(
        r'\["uuid://([\w-]+)"\]="([^"]+)"', (SCRIPTS/'LocalBindings.lua').read_text('utf8'))}
    walls, models = [], []
    data = ET.parse(SCENE)
    for node in data.iter('node'):
        obj = node.find("component[@type='StaticModel']")
        if obj is None:
            # The current scene uses identity parent transforms.
            if node.find('node') is not None:
                tr = fields(node)
                assert (tr['Position'], tr['Scale'], tr['Rotation']) == ('0 0 0', '1 1 1', '1 0 0 0')
            continue
        attrs, draw = fields(node), fields(obj)
        path = refs[draw['Model'].split('//')[1]]
        model = path.stem
        pos, quat, scale = [np.fromstring(attrs[key], sep=' ') for key in ('Position', 'Rotation', 'Scale')]
        transform = rotation(quat) * scale
        if model in STATIC or model.startswith(('Courtyard', 'Bayside')):
            corners = geometry(path)[2] @ transform.T + pos
            models.append((int(attrs['Name'].split()[-1]), corners.min(0), corners.max(0)))
            continue
        if '_' in model or model[0].isdigit() or model in ('Roadster', 'G63', 'SF90', 'Contact'):
            continue
        if abs(pos[0]) > 170 or abs(pos[2]-50) > 180 or not np.allclose(transform, transform.round(), atol=1e-6):
            continue
        materials = draw['Material'].split(';')[1:]
        if len(materials) < 6:
            continue
        points, groups, _ = geometry(path)
        for slot, ref in enumerate(materials):
            mat = ET.parse(refs[ref[7:]]).find('surfaceshader')
            if mat is None or mat.get('name') not in ('Shaders/BLGL/SW_Surface.shader',
                                                        'Shaders/BLGL/SW_Solid.shader',
                                                        'Shaders/BLGL/SW_Print.shader'):
                continue
            triangles = points[groups[slot]] @ transform.T + pos
            for wall in rectangles(triangles):
                walls.append(wall)
    models.sort(key=lambda it: it[0])
    ids, lower, upper = zip(*models)
    assert len(set(ids)) == len(ids) and walls
    print(f'{len(ids)} candidates, {len(walls)} solid rectangles')
    return ids, np.array(lower).T.copy(), np.array(upper).T.copy(), walls


def shadow_volume(lo, hi):
    # Directional light travels downwards towards +X/-Z. Include the entire
    # shadow down to the local sea surface, solar disc, filter and motion margin.
    floor = np.minimum(-1.4, lo[1]-.2)
    drop = hi[1]-floor
    lo[0] -= .9
    lo[2] -= .66*drop + .9
    hi[0] += 1.27*drop + .9
    hi[2] += .9
    lo[1] = floor
    hi[1] += .2


def hidden(eye, end, lo, hi, walls):
    """Require the entire eye box and swept model box to be on opposite
    sides. Each horizontal/vertical wall test bounds the numerator of
    (eye_coord * model_depth + model_coord * eye_depth) / (depth sum).
    A positive minimum proves that even the worst ray hits inside the wall.
    """
    result = np.zeros(lo.shape[1], bool)
    for axis, sign, plane, left, right, bottom, top in walls:
        near = sign*((eye if sign > 0 else end)[axis]-plane)
        if near < .25 or near > 160:
            continue
        far = sign*((end if sign > 0 else eye)[axis]-plane)
        d0 = sign*(plane-(hi if sign > 0 else lo)[axis])
        d1 = sign*(plane-(lo if sign > 0 else hi)[axis])
        covered = d0 > .15
        for i, a, b in ((2-axis, left, right), (1, bottom, top)):
            low, high = eye[i]-a, b-end[i]
            u, v = lo[i]-a, b-hi[i]
            covered &= low*(d0 if low >= 0 else d1) + np.minimum(near*u, far*u) > 0
            covered &= high*(d0 if high >= 0 else d1) + np.minimum(near*v, far*v) > 0
        result |= covered
    return result


def layers():
    ids, lo, hi, walls = collect()
    shadow_volume(lo, hi)
    # The broad layer covers crouch, jumps and elevated viewpoints. The
    # finer standing layer is valid only inside the narrower eye interval.
    masks, keys = [], []
    for step, band, offset in ((STEP, EYE, 0), (1, STANDING, FINE)):
        for z in range(-12, 126, step):
            extent = 88 if z < 14 or z >= 94 else 18
            for x in range(-extent, extent, step):
                row = hidden((x, band[0], z), (x+step, band[1], z+step), lo, hi, walls)
                if row.any():
                    keys.append(offset + z//step*256 + x//step)
                    masks.append(row)
    masks = np.asarray(masks)
    used = masks.any(0)
    return np.asarray(ids)[used], keys, masks[:, used]


def checksum(data):
    value = 0
    for byte in data:
        value = (value*65599 + byte) & 0xffffffff
    return value


def encode_layers(ids, keys, masks):
    # Neighbours tend to share visibility. Order by ground-plane Morton code
    # and encode long runs of all-clear/all-hidden bits only once per cell.
    pos = {}
    for node in ET.parse(SCENE).iter('node'):
        if node.find("component[@type='StaticModel']") is not None:
            attrs = fields(node)
            pos[int(attrs['Name'].split()[-1])] = np.fromstring(attrs['Position'], sep=' ')[[0, 2]]
    centers = np.array([pos[k] for k in ids])
    xy = np.rint((centers-centers.min(0))*1000).astype('u8')
    code = np.zeros(len(ids), dtype='u8')
    for bit in range(32):
        for axis in range(2):
            code |= ((xy[:, axis] >> bit) & 1) << (2*bit+axis)
    order = np.argsort(code, kind='stable')
    ids = ids[order]
    packed = np.packbits(masks[:, order], axis=1, bitorder='big')
    lines = [
        '-- Generated by production/visibility.py. Six drawables per Base64 character.',
        f'-- Sunward.xml {hashlib.sha256(SCENE.read_bytes()).hexdigest()}',
        'return {',
        f'checksum={checksum(SCENE.read_bytes())}, step={STEP}, low={EYE[0]}, high={EYE[1]},',
        f'standingLow={STANDING[0]}, standingHigh={STANDING[1]}, fine={FINE},',
        'ids={']
    for n in range(0, len(ids), 24):
        lines.append(','.join(map(str, ids[n:n+24]))+',')
    lines.append('}, masks={')
    alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'

    def repeat_code(match):
        run = match.group()
        return ('-' if run[0] == 'A' else '_') + alphabet[len(run)-1]

    for key, row in zip(keys, packed):
        value = base64.b64encode(row.tobytes()).decode().rstrip('=')
        entry = re.sub(r'A{4,64}|/{4,64}', repeat_code, value)
        lines.append(f'[{key}]="{entry}",')
    lines.append('}}')
    print(f'{len(ids)} used ids, {len(keys)} street cells, up to {masks.sum(1).max()} hidden')
    return ('\n'.join(lines)+'\n').encode('ascii')


def bake():
    return encode_layers(*layers())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='update the generated Lua table')
    args = parser.parse_args()
    result = bake()
    if args.write:
        if OUTPUT.exists() and not OUTPUT.read_bytes().startswith(b'-- Generated by production/visibility.py.'):
            raise RuntimeError(f'Unrecognised output {OUTPUT}')
        OUTPUT.write_bytes(result)
    elif result != OUTPUT.read_bytes():
        raise SystemExit('Visibility data has changed. Review inputs before rebuilding with --write.')
    print(hashlib.sha256(result).hexdigest())
