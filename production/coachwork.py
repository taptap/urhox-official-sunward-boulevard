"""Static coachwork for the seven Sunward bays. Requires Python 3.12, NumPy, Pillow,
and Numba for the offline diffuse-visibility bake. No runtime Python dependencies.

All mesh inputs are local files. No game code is executed from the source project.
UVs, winding, normals and four-component tangents stay in the original engine basis.
"""
import argparse
import base64
from collections import OrderedDict
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT/'.cache'/'sunward-cars'
SOURCE = WORK/'input'/'assets'
CARS = ('sf90', 'porsche918', 'g63', 'ferrari')
# Each car has two existing scene nodes, the solid casting and the glass.
# Use the authored transforms, metre units and contact plane of the road.
BAYS = {
    1451: ('sf90',      'SF90',     'Rosso',    'a80e09', .39, .207, .084),
    1453: ('porsche918','918',      'Platinum', 'abb5b8', .65, .285, .118),
    1455: ('ferrari',   'Roadster', 'Corallo',  'e45810', .42, .235, .097),
    1457: ('g63',       'G63',      'Ink',      '183448', .54, .285, .138),
    1459: ('ferrari',   'Roadster', 'Ivory',    'e7d8b5', .26, .260, .102),
    1461: ('g63',       'G63',      'Lagoon',   '287261', .41, .263, .126),
    1463: ('porsche918','918',      'Cobalt',   '1d5485', .48, .27,  .098),
}
STEMS = {kind: name for kind, name, *_ in BAYS.values()}


def read_model(name):
    buf = io.BytesIO((SOURCE/'Meshes'/(name+'.mdl')).read_bytes())
    def integer():
        return struct.unpack('<I',buf.read(4))[0]
    assert buf.read(4)==b'UMD2',f'Missing LFS model: {name}'
    vertices=[]; indices=[]
    for _ in range(integer()):
        count=integer()
        assert [integer() for _ in range(integer())]==[3,259,772,1026,2050]
        assert [integer(),integer()]==[0,0]
        vertices.append(np.frombuffer(buf.read(count*56),'<f4').reshape(-1,14))
    for _ in range(integer()):
        count,size=integer(),integer()
        assert size in (2,4)
        indices.append(np.frombuffer(buf.read(count*size),'<u%d'%size))
    node=ET.parse(SOURCE/'Prefabs'/(name+'.prefab'))
    materials=node.find(".//attribute[@name='Material']").get('value').split(';')[1:]
    assert len(materials)==integer()
    result=[]
    for material in materials:
        assert integer()==0
        levels=[]
        for lev in range(integer()):
            distance,prim,vb,ib,first,count=struct.unpack('<f5I',buf.read(24))
            assert prim==0 and count and count%3==0
            v=vertices[vb]
            f=indices[ib][first:first+count]
            assert len(f)==count and f.max()<len(v) and np.isfinite(v).all()
            levels.append((v,f.reshape(-1,3)))
        result.append((Path(material).stem,levels))
    assert integer()==integer()==0
    return result


def read_glazing(name):
    return name in {
        'Glass','LampLens','StopLens','Indicator','Smoke','RoofGlass',
        'LampPrism','TailPrism','Windshield'
    }


def raster_visibility(v, f, normal, directions, side, shadow_w, shadow_h):
    # Orthographic depth sweeps on a Fibonacci sphere. AO uses a short soft
    # occlusion radius while ground visibility integrates the whole vehicle.
    nv=len(v)
    accum=np.zeros((nv,2),np.float32)
    contact=np.zeros((shadow_h,shadow_w),np.float32)
    above=0.0
    project=np.empty((nv,3),np.float32)
    scale=(side-4)/5.95
    center=side*.5
    for dx,dy,dz in directions:
        inv=1.0/math.sqrt(dx*dx+dz*dz)
        rx=dz*inv; rz=-dx*inv
        ux=dy*rz; uz=-dy*rx; uy=dz*rx-dx*rz
        depth=np.full((side,side),-100.0,np.float32)
        for k in range(nv):
            x=v[k,0]; y=v[k,1]-.80; z=v[k,2]
            project[k,0]=center+(rx*x+rz*z)*scale
            project[k,1]=center+(ux*x+uy*y+uz*z)*scale
            project[k,2]=dx*x+dy*y+dz*z
        for t in range(len(f)):
            i,j,k=f[t]
            x,y,w=project[i]
            bx=project[j,0]-x; by=project[j,1]-y
            cx=project[k,0]-x; cy=project[k,1]-y
            det=bx*cy-by*cx
            if abs(det)<.0001:
                continue
            xl=max(0,int(math.ceil(x+min(0,bx,cx))))
            xr=min(side-1,int(math.floor(x+max(0,bx,cx))))
            yl=max(0,int(math.ceil(y+min(0,by,cy))))
            yr=min(side-1,int(math.floor(y+max(0,by,cy))))
            fac=1.0/det
            for py in range(yl,yr+1):
                for px in range(xl,xr+1):
                    u=((px-x)*cy-(py-y)*cx)*fac
                    b=((py-y)*bx-(px-x)*by)*fac
                    if u>=0 and b>=0 and u+b<=1:
                        z=w+u*(project[j,2]-w)+b*(project[k,2]-w)
                        if z>depth[py,px]:depth[py,px]=z
        for k in range(nv):
            cosine=dx*normal[k,0]+dy*normal[k,1]+dz*normal[k,2]
            if cosine<.003:continue
            px,py=int(project[k,0]+.5),int(project[k,1]+.5)
            gap=depth[py,px]-project[k,2]
            bias=.0028+.0027/(cosine+.12)
            vis=1.0
            if gap>bias:
                cover=min(1.,(gap-bias)*105.)
                vis=1.0-cover*(.29+.71/(1.+gap*gap*2.2))
            accum[k,0]+=vis*cosine
            accum[k,1]+=cosine
        if dy>.01:
            above+=dy
            for j in range(shadow_h):
                z=((j+.5)/shadow_h-.5)*6.30
                for i in range(shadow_w):
                    x=((i+.5)/shadow_w-.5)*3.60
                    px=int(center+(rx*x+rz*z)*scale+.5)
                    py=int(center+(ux*x-.80*uy+uz*z)*scale+.5)
                    if 0<=px<side and 0<=py<side and depth[py,px]>dx*x-.80*dy+dz*z+.003:
                        contact[j,i]+=dy
    return accum[:,0]/np.maximum(.001,accum[:,1]),contact/above


def visibility(kind, xyz, normals, faces):
    # This cache lives only for a single work session. It is never packaged.
    from numba import njit
    tag=hashlib.sha256(xyz.tobytes()+normals.tobytes()+faces.tobytes()+b'visibility.v2').hexdigest()[:16]
    path=WORK/f'{kind}-{tag}.npz'
    if path.exists():
        with np.load(path) as p:return p['ao'],p['shadow']
    n=112
    k=np.arange(n,dtype=np.float64)+.5
    y=1-2*k/n; r=np.sqrt(1-y*y); phi=k*2.399963229728653
    dirs=np.column_stack([np.sin(phi)*r,y,np.cos(phi)*r]).astype('f')
    compute=njit(raster_visibility,cache=False,nogil=True)
    # Reduce temporary peaks and retain sub-centimetre precision.
    ao,shadow=compute(xyz,faces,normals,dirs,1280,384,672)
    assert np.isfinite(ao).all() and shadow.max()>.75
    np.savez(path,ao=ao,shadow=shadow)
    return ao,shadow


def model_bytes(vertices,groups):
    # Standard UMDL: P, N, packed diffuse visibility, UV0 and tangent.
    # Shared LOD buffers keep the full authored normals rather than re-welding
    # panel seams, wheel spokes or duplicated glass boundaries.
    stream=io.BytesIO()
    def put(fmt,*args):stream.write(struct.pack('<'+fmt,*args))
    put('4s5I',b'UMDL',1,len(vertices),0x8f,0,0)
    stream.write(vertices.astype('<f4',copy=False).tobytes())
    total=sum(len(ids) for group in groups for ids in group)
    step=2 if len(vertices)<65536 else 4
    put('3I',1,total,step)
    for levels in groups:
        for ids in levels:stream.write(ids.astype('<u%d'%step,copy=False).tobytes())
    put('I',len(groups))
    offset=0
    for levels in groups:
        put('2I',0,len(levels))
        for d,ids in zip((0.,9.5,24.),levels):
            assert len(ids)>0 and len(ids)%3==0 and ids.max()<len(vertices)
            put('f5I',d,0,0,0,offset,len(ids))
            offset+=len(ids)
    assert offset==total
    xyz=vertices[:,:3]
    put('II6f',0,0,*xyz.min(0),*xyz.max(0))
    for levels in groups:
        pos=xyz[levels[0]]
        put('3f',*((pos.min(0)+pos.max(0))*.5))
    return stream.getvalue()


def write_model(kind,emit):
    body=read_model(kind)
    parts=[]
    for i,(source,levels) in enumerate(body):
        mat=resolve(kind,source,i,False)
        parts.append((mat,levels))
    if kind!='ferrari':
        high=read_model(kind+'_interior')
        low=dict(read_model(kind+'_interior_low'))
        for i,(source,levels) in enumerate(high):
            # Keep dedicated cabin in close views. Only drop matching parts at
            # distance. Small instruments that lack a coarse equivalent stay.
            medium=low.get(source)
            if medium:
                levels=[levels[0],medium[1],medium[2]]
            else:
                levels=levels*3
            parts.append((resolve(kind,source,i,True),levels))
    raw=[];groups=OrderedDict();first=[];tyres=[]
    offset=0; lookup={}
    for mat,lods in parts:
        assert len(lods)==3,(kind,mat)
        dest=groups.setdefault(mat,[[],[],[]])
        for j,(v,f) in enumerate(lods):
            if id(v) not in lookup:
                lookup[id(v)]=offset;raw.append(v);offset+=len(v)
            ids=f.astype('i',copy=True)+lookup[id(v)]
            dest[j].append(ids.ravel())
            if j==0 and not read_glazing(mat):
                first.append(ids)
                if mat=='Tyre':tyres.append(v[f.ravel(),:3])
    vb=np.concatenate(raw)
    ty=np.concatenate(tyres)
    # A few vehicle exports have slightly different front and rear tyre radii.
    # Translate each wheel as one assembly, including the caliper and rotor.
    # Never stretch the silhouette or move the car's pivot off its parking bay.
    vb[:,1]-=float(ty[:,1].min())+.002
    first_slot,span={'sf90':(31,13),'porsche918':(24,11),
                     'g63':(17,7),'ferrari':(20,6)}[kind]
    for wheel_no in range(4):
        start=first_slot+span*wheel_no
        group=parts[start:start+span]
        assert len(group)==span
        tread,=[levels[0] for mat,levels in group if mat=='Tyre']
        vertices,ids=tread
        foot=vb[lookup[id(vertices)]+ids.astype('i'),1].min()
        if abs(foot+.002)>.0005:
            assert abs(foot+.002)<.015, (kind,wheel_no,foot)
            indices=np.unique(np.concatenate([lookup[id(v)]+f.astype('i').ravel()
                       for _,levels in group for v,f in levels]))
            vb[indices,1]-=foot+.002
    xyz=np.ascontiguousarray(vb[:,:3]);normals=np.ascontiguousarray(vb[:,3:6])
    triangles=np.ascontiguousarray(np.concatenate(first),dtype=np.int32)
    # Repair a zero-length cabin normal from the connected triangle, without
    # welding the deliberately split seams of the upholstery and bodywork.
    for vertex in np.flatnonzero(np.linalg.norm(normals,axis=1)<1.e-6):
        ring=np.unique(triangles[(triangles==vertex).any(axis=1)])
        normal=normals[ring].sum(axis=0)
        if np.linalg.norm(normal)<1.e-6:normal=np.array([0.,1.,0.],dtype='f')
        normals[vertex]=normal
    normals/=np.maximum(np.linalg.norm(normals,axis=1,keepdims=True),1.e-6)
    print('Baking',kind,len(vb),'vertices',len(triangles),'opaque triangles',flush=True)
    ao,ground=visibility(kind,xyz,normals,triangles)
    # Near and far levels use the same spatial accessibility field.
    vv=np.zeros((len(vb),13),dtype='<f4')
    vv[:,:3]=xyz;vv[:,3:6]=normals
    vv[:,7:9]=vb[:,10:12];vv[:,9:13]=vb[:,6:10]
    # The tyres use a cylindrical wall chart. The seam sits on the contact
    # patch, where it is invisible, and lettering is upright on both sides.
    wheel=np.unique(np.concatenate([i for lod in groups['Tyre'] for i in lod]))
    for side in (-1,1):
        for axle in (-1,1):
            ids=wheel[(xyz[wheel,0]*side>.32)&(xyz[wheel,2]*axle>.5)]
            assert len(ids)>0
            pos=xyz[ids,:3]
            low,high=pos.min(0),pos.max(0)
            hub=(low+high)*.5
            radius=(high[1]-low[1])*.5
            y=(pos[:,1]-hub[1])/radius
            z=(pos[:,2]-hub[2])/radius
            vv[ids,7]=.5+np.arctan2(z*side,y)/(2*math.pi)
            vv[ids,8]=np.clip((1.01-np.sqrt(y*y+z*z))/.36,.002,.998)
    access=np.clip(np.rint((.08+.92*ao)*255.),12,255).astype('u4')
    vv[:,6]=(0xff000000+access*0x010101).astype('<u4').view('<f4')
    output=[]
    for glass in (False,True):
        mats=[m for m in groups if read_glazing(m)==glass]
        allids=[[np.concatenate(l) for l in groups[m]] for m in mats]
        used=np.unique(np.concatenate([ix for levels in allids for ix in levels]))
        remap=np.full(len(vv),-1,dtype=np.int32)
        remap[used]=np.arange(len(used),dtype=np.int32)
        mapped=[[remap[ids] for ids in levels] for levels in allids]
        name=STEMS[kind]+('_Glass' if glass else '')
        emit('Models/Coachwork/'+name+'.mdl',model_bytes(vv[used],mapped))
        output.append(dict(stem=name,materials=mats,triangles=[sum(len(levels[j]) for levels in mapped)//3 for j in range(3)]))
    bake_footprint(kind,ground,ty,emit)
    return output


def bake_footprint(kind,ground,ty,emit):
    floor=Image.fromarray(np.clip(np.rint(ground*255),0,255).astype('u1'))
    smooth=np.asarray(floor.filter(ImageFilter.GaussianBlur(3.4)))/255.
    broad=np.asarray(floor.filter(ImageFilter.GaussianBlur(15)))/255.
    x=(np.arange(floor.width)+.5)/floor.width*3.6-1.8
    z=(np.arange(floor.height)+.5)/floor.height*6.3-3.15
    xx,zz=np.meshgrid(x,z)
    t=ty[ty[:,1]<ty[:,1].min()+.045]
    patch=np.zeros_like(smooth)
    for a in (-1,1):
        for b in (-1,1):
            tyre=t[(t[:,0]*a>.35)&(t[:,2]*b>.5)]
            assert len(tyre)>0
            mn,mx=tyre.min(0),tyre.max(0)
            cx,_,cz=(mn+mx)*.5
            d=np.maximum(0,np.abs(xx-cx)-(mx[0]-mn[0])*.36)
            patch+=np.exp(-((d/.052)**2+((zz-cz)/.139)**2))
    fade=np.clip((1.79-np.abs(xx))/.35,0,1)*np.clip((3.145-np.abs(zz))/.43,0,1)
    occ=(.39*smooth**1.35+.30*broad**1.45+.50*patch)*fade
    img=Image.fromarray(np.clip(np.rint(occ*255),0,236).astype('u1')).convert('RGB')
    emit_image(STEMS[kind]+'_Contact',img,False,emit)


def ground_plane():
    vb=np.zeros((4,13),dtype='<f4')
    for i,(u,v) in enumerate([(0,0),(0,1),(1,1),(1,0)]):
        vb[i]=[(u-.5)*3.6,0,(v-.5)*6.3,0,1,0,0,u,v,1,0,0,1]
    vb[:,6]=np.array([0xffffffff]*4,dtype='<u4').view('<f4')
    return model_bytes(vb,[[np.array([0,1,2,0,2,3])]])


# The imported slot, not the label of the old car, selects a physical finish.
# In motion files the same material can occupy separate front/rear wheel slots.
SLOTS = {
    'sf90': {
        'Brake':'Brake', 'Drl':'DRL', 'Head':'Projector', 'Tail':'Brake',
        'black':'Grille', 'carbon':'Weave', 'carpaint':'Coach', 'carpaintBlack':'Piano',
        'chrome':'Chrome', 'chromeDark':'Satin', 'chromeLed':'Optic',
        'glass_bumpB':'Smoke', 'glass_clear':'LampLens', 'glass_dark':'Windshield',
        'glass_red':'StopLens', 'green':'FlagGreen', 'grey':'Charcoal', 'metal_def':'Alloy',
        'paintblack':'Piano', 'plasticGlossy':'Piano', 'plasticMeshTex':'Grille',
        'plastic_int':'Cabin', 'plasticblack':'Rubber', 'plasticblackD':'Grille',
        'red':'RossoTrim', 'redMatt':'RedHide', 'reflect':'Mirror', 'reflectDark':'Satin',
        'silver':'Bright', 'white':'Ceramic', 'yellow':'Crest', 'tire':'Tyre',
        'rimDark':'Graphite', 'rimBright':'Diamond', 'brakedisc':'Rotor',
        'metal_dark':'Titanium', 'caliperRed':'Caliper', 'fabric':'Cloth',
        'interiorA':'Cabin', 'leatherA':'Hide', 'leatherA_bumpSW':'Hide',
        'leatherTex':'Grain', 'plasticDotTex':'Cabin', 'seatbelt':'Harness',
        'texInt':'Console', 'texInt_glossy':'ConsoleGlass',
    },
    'porsche918': {
        'BrakeLight':'Brake','Carbon_Fiber':'Carbon','Emblem':'Shield',
        'Fabric':'Cabin','Grill_Opaque':'Grille','Grill_Transparent':'Grille',
        'HeadLens':'Projector','Leather':'Hide','Paint_Plastic':'Satin','alu':'Alloy',
        'blackGlossy':'Piano','blackPlastic':'Rubber','blocker':'Grille','carpaint':'Coach',
        'chrome':'Chrome','glass':'LampLens','headlightChrome':'Optic','mirror':'Mirror',
        'numberplate':'Plate','rearLightChrome':'RedOptic','redGlass':'StopLens',
        'rubber':'Rubber','selfIlum':'DRL','windowGlass':'Windshield','tire':'Tyre',
        'rimAlu':'Diamond','rimBlackGlossy':'Graphite','redPlastic':'RossoTrim',
        'brakeSteel':'Rotor','steel':'Titanium','Brake_Green':'Acid','tireDetails':'Tyre',
        '18_Default':'Cabin','Display':'Display','Display_01':'DisplayAlt',
        'Fabric_Green':'Stitch','Leather_Transparent':'Hide','alu_bumped':'Alloy',
        'alu_textured':'Titanium','blackPlasticTex':'Cabin',
    },
    'g63': {
        'Brake':'Brake','Drl':'DRL','Head':'Projector','Tail':'Brake','black':'Rubber',
        'black_m':'Graphite','body':'Coach','chrome':'Chrome','d_glass':'Windshield',
        'glass':'LampLens','gum':'Rubber','o_glass':'Indicator','plate':'Registration',
        'r_glass':'StopLens','red':'Caliper','silver':'Diamond','vd_glass':'RoofGlass',
        'tire_mat2':'Tyre','brakes2':'Rotor','interior':'Cabin',
    },
    'ferrari': {
        '00_Leather_red':'RedHide','01_Taillight_Glass':'StopLens','02_plastic_gray':'Charcoal',
        '03_metal_gray':'Titanium','04_Projector_Glass':'Projector','05_Turn_Signal_LED':'Signal',
        '06_Leather':'Hide','07_Interior_dark':'Cabin','08_Tires':'Tyre','09_Glass_Gray':'Glass',
        '10_metal_chrome':'Chrome','11_Carpet':'Carpet','12_Carbon_Fiber':'Carbon',
        '13_Interior_light':'Tan','14_Body_Color':'Coach','15__0098_DodgerBlue':'ShieldBlue',
        '16_Ferrari_Yellow':'Crest',
    },
}


def resolve(kind, source, i, interior):
    token=source.removeprefix(kind+'_')
    if kind=='ferrari':
        if i in (8,18):return 'Rubber'
        if i>=20 and token=='03_metal_gray':return 'Diamond'
        if i==49:return 'RedHide'
    if kind=='sf90' and interior and token=='glass_dark':return 'ConsoleBlack'
    if kind=='porsche918' and interior and token=='glass':return 'ConsoleBlack'
    if kind=='g63' and i>=17 and token in ('black','black_m'):return 'Graphite'
    return SLOTS[kind][token]


def emit_image(name,image,srgb,emit):
    f=io.BytesIO()
    image.save(f,format='PNG',compress_level=6)
    path='Textures/Coachwork/'+name
    emit(path+'.png',f.getvalue())
    emit(path+'.xml','<texture>\n  <srgb enable="'+('true' if srgb else 'false')+'" />\n'
        '  <mipmap enable="true" />\n  <filter mode="anisotropic" anisotropy="8" />\n</texture>\n')


def geometry(emit):
    WORK.mkdir(parents=True,exist_ok=True)
    info={}
    for kind in CARS:
        parts=write_model(kind,emit)
        info[kind]=parts
        print(kind,[p['triangles'] for p in parts],flush=True)
    emit('Models/Coachwork/Contact.mdl',ground_plane())
    return info


# Values in hex below are display swatches. Convert once for the shader so
# clearcoat, base, and plated parts are lit in the same linear space.
def linear(hexcode):
    def convert(i):
        x=int(hexcode[i:i+2],16)/255.
        return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
    return [convert(i) for i in (0,2,4)]


# tint, microsurface roughness, metallic fraction, texture and texture strength
TRIM = {
    'Grille':('181a1c',.64,.23), 'Cabin':('262628',.67,.05),
    'Rubber':('252628',.658,.02), 'Charcoal':('414345',.51,.29),
    'FlagGreen':('157442',.32,.21), 'RossoTrim':('bd1814',.31,.24),
    'RedHide':('7e2420',.52,.08), 'Ceramic':('d5d2ca',.36,.11),
    'Crest':('efb119',.26,.36), 'Titanium':('767777',.39,.87),
    'Rotor':('797877',.47,.81), 'Caliper':('c5241c',.31,.24),
    'Acid':('b4cd25',.32,.24), 'Hide':('302c2a',.56,.035),
    'Tan':('bd8961',.53,.05), 'Stitch':('9bae43',.52,.05),
    'Registration':('b9b6a9',.39,.29), 'Carpet':('151516',.88,.01),
    'ShieldBlue':('2d5188',.3,.3), 'ConsoleBlack':('0b1116',.13,.31),
    'Carbon':('292b2c',.30,.44,'Twill',.9),
    'Weave':('97999b',.29,.39,'sf90_carbon_c',.97),
    'Cloth':('626568',.71,.04,'sf90_fabric',.95),
    'Grain':('5e5048',.50,.025,'sf90_leather',.92),
    'Harness':('93302a',.62,.09,'sf90_seatbelt',.87),
    'Console':('f4f4f4',.43,.14,'sf90_int',1.0),
    'ConsoleGlass':('eeeeef',.22,.22,'sf90_int',1.0),
    'Display':('c6ced2',.17,.18,'porsche918_Display',1.0),
    'DisplayAlt':('c6ced2',.17,.18,'porsche918_Display_01',1.0),
    'Shield':('f9e8ce',.24,.43,'porsche918_Emblem',1.0),
    'Plate':('dfdfd9',.48,.21,'porsche918_numberplate',1.0),
}
METAL = {
    'Chrome':('d9d9d5',.135,.97,.35), 'Satin':('56595f',.28,.8,.17),
    'Optic':('c9ccd0',.105,.94,.37), 'RedOptic':('ad0d0f',.17,.74,.21),
    'Mirror':('c1c6cb',.062,.98,.66), 'Bright':('b9bcbf',.215,.93,.24),
    'Alloy':('a4a4a1',.28,.88,.15), 'Diamond':('c3c5c4',.215,.91,.22),
    'Piano':('16191c',.135,.37,.071), 'Graphite':('454a50',.29,.81,.135),
}
GLASS = {
    'LampLens':('364a53',.085,.049,.74,0.),
    'Windshield':('122123',.253,.062,.84,0.),
    'Glass':('182627',.235,.060,.88,0.),
    'StopLens':('921117',.52,.101,.71,.07),
    'Indicator':('d56812',.49,.087,.76,.117),
    'RoofGlass':('10191e',.59,.094,.87,0.),
    'Smoke':('141c23',.56,.105,.81,0.),
}
LAMPS = {
    'DRL':('dbeffe',1.58,.15,.139,.072),
    'Projector':('9eafc4',.185,.71,.121,.071),
    'Brake':('d90f15',.58,.17,.18,.084),
    'Signal':('ff912b',.23,.24,.18,.093),
}


def registrations(emit):
    """Two fictional boulevard plates, with an enamel edge and stamped legend."""
    from PIL import ImageDraw, ImageFont
    def lettering(size):
        try:
            return ImageFont.truetype('bahnschrift.ttf', size)
        except OSError:
            return ImageFont.load_default(size=size)
    for tag, code in [('Ink','SW  063'),('Lagoon','BAY  63')]:
        plate=Image.new('RGB',(1152,256),(22,30,33))
        draw=ImageDraw.Draw(plate)
        draw.rounded_rectangle((13,12,1138,242),radius=25,fill=(218,219,207),
                               outline=(153,158,152),width=7)
        draw.rounded_rectangle((25,23,1125,230),radius=18,outline=(46,67,75),width=4)
        draw.line((103,53,377,53),fill=(181,73,47),width=5)
        draw.line((775,53,1047,53),fill=(181,73,47),width=5)
        draw.text((576,54),'S U N W A R D',font=lettering(39),fill=(157,55,34),anchor='mm')
        ink=lettering(165)
        bounds=draw.textbbox((0,0),code,font=ink)
        glyph=Image.new('L',(bounds[2]-bounds[0]+6,bounds[3]-bounds[1]+6),0)
        ImageDraw.Draw(glyph).text((3-bounds[0],3-bounds[1]),code,font=ink,fill=255)
        stencil=glyph.resize((790,129),Image.Resampling.LANCZOS)
        plate.paste((253,249,229),(184,91,974,220),stencil)
        plate.paste((17,43,57),(181,87,971,216),stencil)
        for x in (69,1083):
            draw.ellipse((x-14,119,x+14,147),fill=(156,158,159),outline=(49,60,57),width=3)
            draw.line((x-6,138,x+6,127),fill=(34,43,43),width=3)
        emit_image('Plate'+tag,plate,True,emit)


def make_textures(emit, plate_dir):
    registrations(emit)
    for file in sorted((SOURCE/'Textures').glob('*.png')):
        with Image.open(file) as img:
            emit_image(file.stem,img.convert('RGB'),True,emit)
    for bay in BAYS:
        name=f'Bay{bay}'
        with Image.open(plate_dir/(name+'.png')) as img:
            emit_image(name,img.convert('RGB'),True,emit)
    rng=np.random.default_rng(1956)
    noise=rng.integers(0,256,size=(512,512,3),dtype='uint8')
    im=Image.fromarray(noise[:,:,1]).filter(ImageFilter.GaussianBlur(1.8))
    noise[:,:,1]=np.clip((np.array(im,dtype='f')-128)*3+128,0,255).astype('u1')
    emit_image('Mica',Image.fromarray(noise),False,emit)
    y,x=np.mgrid[:256,:256]
    twill=((x//4+y//4)%4<2)
    weave=np.where(twill,np.sin(x*math.pi/4),np.sin(y*math.pi/4))
    emit_image('Twill',Image.fromarray(np.uint8(145+46*weave+17*twill)).convert('RGB'),True,emit)
    from PIL import ImageDraw,ImageFont
    wall=Image.new('L',(4096,256),34)
    draw=ImageDraw.Draw(wall)
    for pos,weight in [(16,3),(37,2),(41,1),(67,2),(148,2),(168,3),(180,1),(200,3)]:
        draw.line((0,pos,4096,pos),fill=144,width=weight)
    for i in range(0,4096,16):
        draw.line((i,25,i+6,34),width=2,fill=118)
        draw.line((i,151,i-4,160),width=2,fill=105)
    try:
        face=ImageFont.truetype('arialbd.ttf',52)
    except OSError:
        face=ImageFont.load_default(size=46)
    for i,s in enumerate(['RADIAL   //   01','SUNWARD','TUBELESS   XL','SPORT   GT']):
        draw.text((512+1024*i,105),s,anchor='mm',fill=207,font=face)
    height=np.asarray(wall.filter(ImageFilter.GaussianBlur(.94)),dtype='f')
    grad=np.gradient(height)
    relief=np.clip(128+grad[0]*1.35+grad[1]*.48,0,255)
    rubber=np.stack((height,relief,rng.uniform(0,255,height.shape)),axis=-1)
    emit_image('Sidewall',Image.fromarray(np.uint8(rubber)),False,emit)


def xml_material(shader, textures, parameters):
    root=ET.Element('material')
    ET.SubElement(root,'surfaceshader',name='Shaders/BLGL/SW_Auto'+shader+'.shader')
    for key,path in textures.items():
        ET.SubElement(root,'surfacetexture',name=key,texture='Textures/Coachwork/'+path+'.png',type='Texture2D')
    for name,vec in parameters.items():
        ET.SubElement(root,'parameter',name=name,value=' '.join(f'{value:.8g}' for value in vec))
    ET.indent(root,space='  ')
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)+b'\n'


def finish(bay, role, position):
    kind, _, color, paint, metal, rough, coat = BAYS[bay]
    baytex={'bay_map': f'Bay{bay}'}
    site={'bay': [position[0],1.05,position[2],1.]}
    name=role+'_'+color
    if role=='Coach':
        return name,xml_material('Lacquer',dict(baytex,flakes='Mica'),
            dict(site,lacquer=[*linear(paint),metal],finish=[rough,coat,.41,.81 if kind=='sf90' else .96]))
    if role in GLASS:
        pigment,amount,rough,gain,glow=GLASS[role]
        return name,xml_material('Glazing',baytex,dict(site,
            tint=[*linear(pigment),amount],optics=[rough,gain,glow,0]))
    if role in METAL:
        pigment,rough,metal,refl=METAL[role]
        return name,xml_material('Brightwork',baytex,dict(site,
            alloy=[*linear(pigment),rough],polish=[metal,refl,0,0]))
    if role in LAMPS:
        col,lum,m,r,c=LAMPS[role]
        return role,xml_material('LightGuide',{},dict(phosphor=[*linear(col),lum],settings=[m,r,c,0]))
    if role=='Registration':
        registration=role if color=='Ink' else role+'_'+color
        return registration,xml_material('Trim',{'pattern_map':'Plate'+color},
            {'stock':[.9,.9,.88,.32],'surface':[.19,0.,1.,0.]})
    if role=='Tyre':
        return role,xml_material('Rubber',{'sidewall':'Sidewall'},{})
    if role=='Contact':
        return 'Contact_'+STEMS[kind],xml_material('Contact',{'footprint':STEMS[kind]+'_Contact'},{})
    col,rough,metal,*pattern=TRIM[role]
    strength=pattern[1] if pattern else 0.
    emission=.21 if role in ('Display','DisplayAlt') else 0.
    return role,xml_material('Trim',{'pattern_map':pattern[0]} if pattern else {},
        {'stock':[*linear(col),rough],'surface':[metal,emission,strength,.17 if pattern else 0.]})


def uuid_for(path):
    key=('sunward:coachwork:1/'+str(path)).encode()
    return base64.urlsafe_b64encode(hashlib.sha256(key).digest()[:18]).decode()


def asset_ref(file):
    return 'uuid://'+uuid_for('assets/'+file)


def attach(info,emit,save):
    """Patch only the parked cars, their material lists and their collision surfaces."""
    src=ROOT/'assets/Scenes/Sunward.xml'
    scene=ET.parse(src).getroot()
    def attr(node,key):
        return node.find("./attribute[@name='"+key+"']")
    def read(node,key):
        return attr(node,key).get('value')
    def add(node,key,val):
        ET.SubElement(node,'attribute',name=key,value=str(val))
    def setval(node,key,val):
        attr(node,key).set('value',str(val))
    garage=next(n for n in scene.iter('node') if attr(n,'Name') is not None and read(n,'Name')=='MotorPool')
    # Opaque panels and glazing live under different editor groups. Keep both
    # hierarchies intact, matching them by the serialized placement number.
    nodes={int(read(n,'Name').rsplit('  ',1)[1]): n for n in scene.iter('node')
           if n.find("component[@type='StaticModel']") is not None}
    assert all(i in nodes for i in range(1451,1465))
    assert all(i not in nodes for i in range(4198,4205)) or all(i in nodes for i in range(4198,4205))
    materials={}
    def material(number,role,position):
        name,xml=finish(number,role,position)
        if name in materials:assert materials[name]==xml
        materials[name]=xml
        return asset_ref('Materials/Coachwork/'+name+'.xml')
    nodeid=int(read(scene,'Next Replicated Node ID'))
    compid=int(read(scene,'Next Replicated Component ID'))
    cars=[]
    for i,(number,(kind,model,swatch,*_)) in enumerate(BAYS.items()):
        name=model+'_'+swatch
        place=nodes[number]
        pos=list(map(float,read(place,'Position').split()))
        pos[1]=0.001
        rotation=read(place,'Rotation')
        for k in range(2):
            n=nodes[number+k]
            spec=info[kind][k]
            label=name+('_Glass' if k else '')
            setval(n,'Name',label+'  '+str(number+k))
            setval(n,'Scale','1 1 1')
            setval(n,'Position',' '.join(f'{x:.10g}' for x in pos))
            c=n.find("component[@type='StaticModel']")
            ref=asset_ref('Models/Coachwork/'+spec['stem']+'.mdl')
            setval(c,'Model','Model;'+ref)
            setval(c,'Material','Material;'+';'.join(material(number,key,pos) for key in spec['materials']))
            rigid=n.find("component[@type='RigidBody']")
            setval(rigid,'Physics Position',read(n,'Position'))
            shape=n.find("component[@type='CollisionShape']")
            setval(shape,'Model','Model;'+ref)
            # Physical shapes use the same silhouette at the coarsest authored
            # LOD. Transparent geometry remains separate from the solid shell.
            if attr(shape,'LOD Level') is None:add(shape,'LOD Level',2)
            else:setval(shape,'LOD Level',2)
        shadow_number=4198+i
        if shadow_number in nodes:
            catch=nodes[shadow_number]
            assert read(catch,'Name').startswith('Tyre contact  ')
            shadow=catch.find("component[@type='StaticModel']")
        else:
            catch=ET.SubElement(garage,'node',id=str(nodeid))
            nodeid+=1
            add(catch,'Is Enabled','true')
            add(catch,'Name','Tyre contact  '+str(shadow_number))
            add(catch,'Position','0 0 0')
            add(catch,'Rotation',rotation)
            add(catch,'Scale','1 1 1')
            shadow=ET.SubElement(catch,'component',type='StaticModel',id=str(compid))
            compid+=1
            add(shadow,'Model','Model;'+asset_ref('Models/Coachwork/Contact.mdl'))
            add(shadow,'Material','')
            add(shadow,'Cast Shadows','false')
            add(shadow,'View Mask','1')
        setval(catch,'Position',f'{pos[0]:.10g} 0.004 {pos[2]:.10g}')
        setval(catch,'Rotation',rotation)
        setval(shadow,'Material','Material;'+material(number,'Contact',pos))
        cars.append({'bay':number,'name':name,'kind':kind,'position':pos,
                     'orientation':rotation,'contact':shadow_number})
    setval(scene,'Next Replicated Node ID',nodeid)
    setval(scene,'Next Replicated Component ID',compid)
    for name,data in sorted(materials.items()):
        emit('Materials/Coachwork/'+name+'.xml',data)
    if len({n.get('id') for n in scene.iter('node')})!=len(list(scene.iter('node'))):
        raise ValueError('duplicate scene node')
    assert len({n.get('id') for n in scene.iter('component')})==len(list(scene.iter('component')))
    # Preserve the surrounding scene's original indentation and single XML header.
    ET.indent(garage,space='\t',level=1)
    data=ET.tostring(scene,encoding='utf-8',xml_declaration=True)+b'\n'
    save('assets/Scenes/Sunward.xml',data)
    lighting=json.loads((ROOT/'production/lighting.json').read_text(encoding='utf8'))
    lighting['assets/Scenes/Sunward.xml']=hashlib.sha256(data).hexdigest()
    save('production/lighting.json',json.dumps(lighting,indent=2)+'\n')
    needed=set(re.findall(rb'uuid://([\w-]+)',data))
    refs={}
    for folder in ('Models','Materials'):
        for file in (ROOT/'assets'/folder).rglob('*.meta'):
            token=json.loads(file.read_text(encoding='utf8'))['uuid']
            if token.encode() in needed:
                refs[token]=file.relative_to(ROOT/'assets').as_posix().removesuffix('.meta')
    assert len(refs)==len(needed)
    lines=['-- Generated loose-file fallback for the paired desktop Runtime.','return {']
    lines += [f'    ["uuid://{uid}"]="{path}",' for uid,path in sorted(refs.items())]
    save('scripts/LuaScripts/LocalBindings.lua','\n'.join(lines+['}','']))
    contact=ROOT/'production/contacts.txt'
    rows=contact.read_text(encoding='utf8').splitlines()
    for i,row in enumerate(rows):
        key,*numbers,_=row.split()
        if key not in ('Hero','Vehicle'):continue
        x,y,z=map(float,numbers[:3]);x2,y2,z2=map(float,numbers[3:])
        car=min(cars,key=lambda a: (a['position'][0]-(x+x2)*.5)**2+(a['position'][2]-(z+z2)*.5)**2)
        assert (key=='Hero')==(car['bay']==1451)
        label=car['name'].replace(' ','_')
        rows[i]=' '.join([key,*numbers,label+','+label+'_Glass'])
    save('production/contacts.txt','\n'.join(rows)+'\n')
    overview={'cars':cars,'geometry':info,'bindings':len(refs),'materials':len(materials)}
    save('production/coachwork.json',json.dumps(overview,indent=2)+'\n')
    return overview


def checked_writer():
    # On a fresh checkout use the release inventory to guard every replacement.
    from project_io import put, known
    for row in (ROOT/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        digest,name=row.split('  ',1)
        known.setdefault(name,digest)
    def save(path, data):
        put(ROOT/path,data)
    def emit(path, data):
        key='assets/'+path
        save(key,data)
        save(key+'.meta',json.dumps({'uuid':uuid_for(key)},indent=2)+'\n')
    return emit,save


def main():
    global SOURCE
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source',type=Path,required=True,help='Local directory containing Meshes, Prefabs and Textures')
    ap.add_argument('--plates',type=Path,default=WORK/'plates')
    args=ap.parse_args()
    SOURCE=args.source.resolve()
    assert all((args.plates/f'Bay{k}.png').is_file() for k in BAYS)
    emit,save=checked_writer()
    info=geometry(emit)
    make_textures(emit,args.plates)
    attach(info,emit,save)


if __name__=='__main__':
    main()
