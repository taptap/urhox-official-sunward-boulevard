"""Check the editable scene, geometry, materials, lights and camera against the published project."""
from project_io import *
import xml.etree.ElementTree as ET
import re,struct,collections
FRONTS={'Jollies','Breakwater','Blanco'}

def fields(n):return {v.get('name'):v.get('value') for v in n.findall('attribute')}
def verify():
    key=read(base/'.project/project.json')
    assert key['project_id']==key['name']=='urhox-official-sunward-boulevard'
    assert (scripts/key['entry']).is_file()
    assets_list=[p for folder in (assets,scripts) for p in folder.rglob('*') if p.is_file() and p.suffix!='.meta']
    uuids={}
    for p in assets_list:
        if p.suffix in ('.mdl','.png'):
            with p.open('rb') as stream:header=stream.read(8)
            assert header.startswith(b'UMDL' if p.suffix=='.mdl' else b'\x89PNG'),f'Invalid asset: {p}'
        f=p.with_name(p.name+'.meta')
        u=read(f)['uuid']
        assert re.fullmatch('[A-Za-z0-9_-]{24}',u),(f,u)
        assert u not in uuids,(p,uuids.get(u))
        uuids[u]=p
    loose=dict(re.findall(r'\["uuid://([\w-]*)"\]="([^"]+)"',(scripts/'LuaScripts/LocalBindings.lua').read_text('utf8')))
    assert len(loose)==621
    for uid,file in loose.items():assert uuids[uid]==assets/file,(file,uid)
    model_info={}
    for p in (assets/'Models/Sunward').glob('*.mdl'):
        with p.open('rb') as f:
            magic,buff,nv,mask,morph,nm=struct.unpack('<4s5I',f.read(24))
            assert magic==b'UMDL' and buff==1 and mask==0x8f and nv>0
            f.seek(52*nv,1)
            one,indices,index_size=struct.unpack('<3I',f.read(12))
            assert one==1 and index_size in (2,4) and indices%3==0
            f.seek(indices*index_size,1)
            slots=struct.unpack('<I',f.read(4))[0]
            counts=[]
            for _ in range(slots):
                bones,levels=struct.unpack('<II',f.read(8));assert not bones and levels
                for lod in range(levels):
                    d,primitive,vb,ib,start,ct=struct.unpack('<f5I',f.read(24))
                    assert not any([primitive,vb,ib]) and start+ct<=indices and ct%3==0
                    if lod==0:counts.append(ct//3)
            model_info[p.stem]=(slots,sum(counts))
    assert len(model_info)==305 and sum(v[1] for v in model_info.values())==4947310
    mats=list((assets/'Materials/Sunward').glob('*.xml'))
    shaders=set()
    for p in mats:
        m=ET.parse(p).getroot()
        r=m.find('surfaceshader').get('name');shaders.add(r)
        assert (assets/r).is_file()
        for ref in m.findall('surfacetexture'):
            tex=assets/ref.get('texture')
            assert tex.is_file() and tex.with_suffix('.xml').is_file(),p
    tex_count=len(list((assets/'Textures/Sunward').glob('*.png')))
    assert tex_count==103 and len(mats)==322 and len(shaders)==12
    path=assets/'Scenes/Sunward.xml'
    root=ET.parse(path).getroot()
    comps=collections.Counter(c.get('type') for c in root.iter('component'))
    for kind in ['Octree','PhysicsWorld','Zone','SkyAtmosphere','VolumetricCloud','SkyLightCapture','Camera','DepthOfField']:
        assert comps[kind]==1,kind
    zone=fields(root.find(".//component[@type='Zone']"))
    assert zone.get('Tonemap Mode')=='LUT' and zone.get('Tonemap LUT Enabled')=='true'
    kind,path_lut=zone['Tonemap LUT'].split(';')
    assert kind=='ColorLUT' and path_lut=='Textures/Sunward/SeaGlass.cube'
    lut=assets/path_lut
    assert lut.is_file() and read(lut.with_suffix('.cube.meta'))['uuid'] in uuids
    assert (scripts/'LuaScripts/Reflection.lua').is_file()
    assert ET.parse(assets/'Materials/Sunward/plateGlass.xml').find('surfaceshader').get('name')=='Shaders/BLGL/SW_Window.shader'
    glass_owners=set()
    player_fov=float(fields(root.find(".//component[@type='Camera']"))['FOV'])
    assert abs(player_fov-63.453048375)<.0001
    assert comps['Light']==155 and comps['StaticModel']==4197
    assert comps['RigidBody']==comps['CollisionShape']==1081
    seen=set();num=instances=0
    for node in root.iter('node'):
        comp=node.find("component[@type='StaticModel']")
        if comp is None:continue
        aa,cc=fields(node),fields(comp)
        model=cc['Model'].split(';uuid://')[1]
        name=uuids[model].stem
        index=int(aa['Name'].rsplit('  ',1)[1])-1
        assert index not in seen and 0<=index<4197
        seen.add(index)
        materials=[uuids[k.removeprefix('uuid://')].stem for k in cc['Material'].split(';')[1:]]
        assert len(materials)==model_info[name][0],name
        if 'plateGlass' in materials:glass_owners.add(name)
        assert materials.count('windowFrame')==int(name in FRONTS),name
        num+=len(materials);instances+=model_info[name][1]
        shape=node.find("component[@type='CollisionShape']")
        if shape is not None:
            assert fields(shape)['Model']==cc['Model'] and fields(shape)['Shape Type']=='TriangleMesh'
    assert glass_owners=={k+'_Crystal' for k in FRONTS}
    assert len(seen)==4197 and num==31553 and instances==44719631
    result=dict(project=key['name'],scene_sha256=sha(path),verified_native_ids=len(uuids),scene_bindings=len(loose),
                models=len(model_info),model_triangles=sum(v[1] for v in model_info.values()),instance_triangles=instances,
                placements=len(seen),material_slots=num,materials=len(mats),shaders=len(shaders),maps=tex_count,
                editor_start_fov_y=player_fov,tonemap_lut=path_lut,tonemap_sha256=sha(lut),
                reflected_frontages=sorted(glass_owners),
                static_colliders=comps['CollisionShape'],lights=comps['Light'])
    return result
if __name__=='__main__':
    result=verify()
    print(json.dumps(result,indent=2))
    if '--save' in sys.argv:make_json(cache/'scene.json',result)
