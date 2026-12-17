"""Author Sunward's project-side HDR display transform and daylight settings.

The input is scene-linear radiance from the active UrhoX view, after bloom/exposure.
The transform is generated from the lighting parameters below.
"""
import io
import xml.etree.ElementTree as ET
import numpy as np
from project_io import assets, put, fmt, sha

LUT = 'Textures/Sunward/SeaGlass.cube'
SIZE = 32
LUMA = np.array([.2126, .7152, .0722])


def ramp(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0., 1.)
    return t*t*(3. - 2.*t)


def transform(rgb):
    # Preserve detail in white painted walls. Roll off a bright source toward
    # warm white instead of clipping the three channels at different points.
    x = np.maximum(rgb, 0.)
    aces = (x * (2.51*x + .03)) / (x * (2.43*x + .59) + .14)
    code = np.where(aces <= .0031308, 12.92*aces, 1.055*aces**(1./2.4)-.055)
    y = (code @ LUMA)[..., None]
    shadow = 1. - ramp(.045, .32, y)
    bright = ramp(.51, .94, y)
    middle = 1. - shadow - bright
    # A toe with some colour at black; the offsets fade out before middle grey.
    # Grade using the *shared* luminance, keeping the sign, oven and fruit warm.
    lift = np.array([.028,.067,.066]) * np.exp(-((y/.174)**1.62))
    sat = .815*shadow + .94*middle + .905*bright
    code = y + sat*(code-y)
    gain = (shadow * np.array([.919, .942, .90]) +
            middle * np.array([1.016, .99, .985]) +
            bright * np.array([1.006, .998, .992]))
    code = lift + code*gain
    # Gently compress the shoulder while retaining white point separation.
    code -= .024*ramp(.22,.64,y)*(1.-ramp(.67,1.0,y))
    code = np.clip(code, 0., 1.)
    return np.where(code <= .04045, code/12.92, ((code+.055)/1.055)**2.4)


def cube():
    # UrhoX indexes a loaded .cube on a 14-stop log scale, with an offset
    # for zero. R is the fastest changing coordinate. Outputs are linear.
    l = .18 * np.exp2(14. * (np.linspace(0., 1., SIZE) - 444./1023.))
    b, g, r = np.meshgrid(l-l[0], l-l[0], l-l[0], indexing='ij')
    data = transform(np.stack([r,g,b],axis=-1))
    assert np.isfinite(data).all() and data.min() >= 0. and data.max() <= 1.
    assert (np.diff(transform(np.repeat(np.geomspace(1.e-6, 40., 1024)[:,None],3,axis=1)),axis=0) >= -1.e-8).all()
    out = io.StringIO()
    out.write('TITLE "Sunward / Sea Glass"\nLUT_3D_SIZE %d\n' % SIZE)
    out.write('DOMAIN_MIN 0.0 0.0 0.0\nDOMAIN_MAX 1.0 1.0 1.0\n')
    np.savetxt(out, data.reshape(-1,3), fmt='%.7f')
    return out.getvalue()


def set_fields(node, values):
    existing = {a.get('name'):a for a in node.findall('attribute')}
    for key, value in values.items():
        if key not in existing:
            prev = node[-1]
            row = ET.SubElement(node,'attribute',name=key)
            row.tail, prev.tail = prev.tail, node[-3].tail
        else:
            row = existing[key]
        row.set('value',fmt(value))


def finish_lighting(root):
    """Absolute settings, safe to reapply after serializing the base scene."""
    zone = root.find(".//component[@type='Zone']")
    set_fields(zone,{
        'Tonemap LUT Enabled':'true', 'Tonemap Mode':'LUT', 'Tonemap LUT':'ColorLUT;'+LUT,
        'Ambient Color':(.173,.219,.26,1), 'Env texture diff intensity':1.05,
        'Env texture spec intensity':.97, 'Auto Exposure Bias':.055,
        'Bloom Multi-Scale Intensity':.34, 'Bloom Multi-Scale Threshold':.926,
        'SSAO Radius':.48, 'SSAO Intensity':1.57, 'Vignette Intensity':.185,
        'Depth Fog Density':.183, 'Depth Fog Start':28, 'Depth Fog End':1240,
        'Volumetric Fog Density':.00147, 'Volumetric Fog Max Opacity':.275,
        'Volumetric Fog Scattering Color':(.726,.85,.98,1),
        'Volumetric Fog View Distance':185,
    })
    sky = root.find(".//component[@type='SkyAtmosphere']")
    set_fields(sky, {'Aerial Perspective Distance Scale':1.74,
                     'Sky Luminance Factor':(.887,1.13,1.48,1)})
    sun = root.find(".//component[@type='Light']")
    assert sun.find("attribute[@name='Light Type']").get('value') == 'Directional'
    set_fields(sun, {'Source Angle':0.82,'Shadow Intensity':.012,
                     'Temporal Shadows':'true','Temporal Shadow Intervals':(1,1,2,4),
                     'Color':(1.,.96,.922,1.),'Brightness Multiplier':8.46})
    # Local lights are authored independently of the sun.
    # Broad warm fill on the shadow side, pin spots confined to jewellery.
    nodes = {n.find("attribute[@name='Name']").get('value'):n for n in root.iter('node')
             if n.find("component[@type='Light']") is not None}
    lamps = {name:node.find("component[@type='Light']") for name,node in nodes.items()}
    def light(name, power, spec=None, colour=None, reach=None, temp=None):
        v = {'Brightness Multiplier':power}
        if spec is not None:v['Specular Intensity']=spec
        if colour is not None:v['Color']=(*colour,1)
        if reach is not None:v['Range']=reach
        if temp is not None:v['Temperature']=temp
        set_fields(lamps[name],v)
    for i in range(1,8):
        light('Rococo / case %02d'%i, 6.25 if i in (2,5) else 6.95, .152, temp=4020)
    for i in range(2,6):
        light('Rococo / pin spot %02d'%i, 2.06 if i in (2,5) else 5.64, .207, temp=4160)
    light('Rococo | ruby key',4.06,.88,(1.,.793,.605))
    light('Rococo | edge',1.387,.72,(.91,.949,1.))
    for i in (113,115,116):
        light('Warm bounce %03d'%i,.76,.035,(1.,.794,.596),1.64)
    # A low, broad return on velvet. The upper pin spots still separate the facets.
    set_fields(nodes['Warm bounce 114'], {'Position':(-34.518,1.34,99.066)})
    light('Warm bounce 114',.224,.031,(1.,.918,.745),1.12)
    # Rake the brass lip from the side instead of raising the whole room.
    set_fields(nodes['Jollies / brick'], {'Position':(-21.645,2.392,98.689)})
    # Keep the original downward orientation. A warmer strip over the pastry case
    # gives the glass and counter a narrow highlight without blowing out the cards.
    set_fields(nodes['Breakwater / pastry'], {'Position':(31.235,2.076,-10.839)})
    light('Warm bounce 108',1.12,.29,(1.,.41,.118),1.26)
    light('Warm bounce 109',.73,.14,(1.,.435,.115),1.065)
    light('Warm bounce 035',.60,.04,(1.,.689,.446),2.94)
    light('Warm bounce 111',.57,.018,(1.,.581,.235),1.84)
    light('Warm bounce 112',.57,.015,(1.,.597,.267),1.63)
    light('Jollies / register',.72,.046,temp=3250)
    light('Jollies / bottles',.55,.036,temp=3280)
    light('Jollies / brick',3.26,1.05,temp=2940)
    light('Jollies | refractory brick',3.06,.15)
    light('Breakwater / pastry',2.53,.32,temp=3090)
    light('Breakwater / group head',2.085,.21,temp=3190)
    light('Breakwater / back wall',.37,.026,temp=3260)
    light('Warm bounce 106',.86,.16,(1.,.62,.35),1.32)
    light('Warm bounce 107',.214,.061,(1.,.587,.28),1.04)
    light('Sunburst / market',.59,.022,temp=3470)
    light('Warm bounce 119',.57,.024,(1.,.638,.36),1.37)
    light('Market | citrus',3.79,.3)
    light('Diner | house blend',.135,.097)
    light('Diner | griddle',.87,.22)
    return root


def apply():
    path = assets/'Scenes/Sunward.xml'
    root = finish_lighting(ET.parse(path).getroot())
    put(assets/LUT, cube())
    put(path, ET.tostring(root,encoding='utf-8',xml_declaration=True)+b'\n')
    print('Sea Glass',SIZE,sha(assets/LUT),'scene',sha(path))


if __name__ == '__main__':
    apply()
