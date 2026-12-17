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
    fleet=read(base/'production/coachwork.json')
    assert len(fleet['cars'])==7 and len(fleet['geometry'])==4
    foliage=read(base/'production/canopy.json')
    plants=foliage['models']
    assert len(plants)==12 and foliage['slots_saved']==6542
    streets=read(base/'production/street_materials.json')
    batches=streets['models']
    assert len(batches)==22 and streets['slots_saved']==6446
    assert len(loose)==fleet['bindings']==foliage['bindings']==streets['bindings']==708
    car_parts={part['stem']:part for car in fleet['geometry'].values() for part in car}
    assert len(car_parts)==8
    by_bay={car['bay']:car for car in fleet['cars']}
    assert set(by_bay)==set(range(1451,1465,2))
    for uid,file in loose.items():assert uuids[uid]==assets/file,(file,uid)
    model_info={}
    wheels={}
    for p in (assets/'Models').rglob('*.mdl'):
        with p.open('rb') as f:
            magic,buff,nv,mask,morph,nm=struct.unpack('<4s5I',f.read(24))
            assert magic==b'UMDL' and buff==1 and mask==0x8f and nv>0
            if p.stem in car_parts and 'Tyre' in car_parts[p.stem]['materials']:
                # Only inspect the four wheel-bearing meshes. The other scene
                # assets can skip their vertex blocks as before.
                vb_data=f.read(52*nv)
                tyre_slot=car_parts[p.stem]['materials'].index('Tyre')
            else:
                tyre_slot=None
                f.seek(52*nv,1)
            one,indices,index_size=struct.unpack('<3I',f.read(12))
            assert one==1 and index_size in (2,4) and indices%3==0
            index_offset=f.tell()
            f.seek(indices*index_size,1)
            slots=struct.unpack('<I',f.read(4))[0]
            counts=[]
            plant=plants.get(p.stem)
            packed=batches.get(p.stem)
            layout=packed or plant
            if layout:
                assert sha(p)==layout['sha256'],p
                assert slots==len(layout['materials'])
            if plant and packed:
                assert packed['source_sha256']==plant['sha256']
            lod_counts=[0]*(4 if plant else 3)
            for slot in range(slots):
                bones,levels=struct.unpack('<II',f.read(8));assert not bones and levels
                if p.stem in car_parts:assert levels==3,(p,levels)
                if plant:assert levels==4,(p,levels)
                for lod in range(levels):
                    d,primitive,vb,ib,start,ct=struct.unpack('<f5I',f.read(24))
                    assert not any([primitive,vb,ib]) and start+ct<=indices and ct%3==0
                    if p.stem in car_parts:
                        assert ct>0 and d==(0.,9.5,24.)[lod],(p,lod,d)
                        lod_counts[lod]+=ct//3
                    if plant:
                        assert ct>0 and d==plant['distances'][lod],(p,slot,lod,d)
                        lod_counts[lod]+=ct//3
                    if lod==0:counts.append(ct//3)
                    if slot==tyre_slot and lod==0:
                        resume=f.tell()
                        f.seek(index_offset+start*index_size)
                        index_fmt='<H' if index_size==2 else '<I'
                        contact={}
                        for (idx,) in struct.iter_unpack(index_fmt,f.read(ct*index_size)):
                            assert idx<nv
                            x,y,z=struct.unpack_from('<3f',vb_data,52*idx)
                            wheel=(x>0,z>0)
                            contact[wheel]=min(contact.get(wheel,float('inf')),y)
                        f.seek(resume)
                        assert len(contact)==4 and all(-.003<=v<=-.001 for v in contact.values()),(p,contact)
                        wheels[p.stem]=len(contact)
            if plant:
                assert lod_counts==plant['triangles'] and lod_counts[0]==sum(plant['source_triangles'])
            if p.stem in car_parts:
                assert lod_counts==car_parts[p.stem]['triangles'],(p,lod_counts)
                assert slots==len(car_parts[p.stem]['materials'])
            assert p.stem not in model_info,p
            model_info[p.stem]=(slots,sum(counts))
    assert sum(wheels.values())==16
    assert len(model_info)==314 and sum(v[1] for v in model_info.values())==6495759
    mats=list((assets/'Materials').rglob('*.xml'))
    shaders=set()
    for p in mats:
        m=ET.parse(p).getroot()
        r=m.find('surfaceshader').get('name');shaders.add(r)
        assert (assets/r).is_file()
        for ref in m.findall('surfacetexture'):
            tex=assets/ref.get('texture')
            assert tex.is_file() and tex.with_suffix('.xml').is_file(),p
    tex_count=len(list((assets/'Textures').rglob('*.png')))
    assert tex_count==122 and len(mats)==437 and len(shaders)==27
    for alias,canonical in streets['aliases'].items():
        assert not (assets/'Textures/Sunward'/(alias+'.png')).exists()
        assert (assets/'Textures/Sunward'/(canonical+'.png')).is_file()
    assert len(list((assets/'Materials/Coachwork').glob('*.xml')))==fleet['materials']
    path=assets/'Scenes/Sunward.xml'
    root=ET.parse(path).getroot()
    comps=collections.Counter(c.get('type') for c in root.iter('component'))
    for kind in ['Octree','PhysicsWorld','Zone','SkyAtmosphere','VolumetricCloud','SkyLightCapture','Camera','DepthOfField']:
        assert comps[kind]==1,kind
    temporal=read(base/'.project/engine.json')['shadows']['temporal']
    assert temporal['enabled'] and temporal['static_cache'], 'temporal shadow configuration'
    suns=[fields(c) for c in root.iter('component') if c.get('type')=='Light' and fields(c).get('Light Type')=='Directional']
    assert len(suns)==1 and suns[0].get('Temporal Shadows')=='true', 'temporal sun'
    assert suns[0]['Temporal Shadow Intervals']=='1 1 2 4' and suns[0]['Cast Shadows']=='true'
    zone=fields(root.find(".//component[@type='Zone']"))
    assert zone.get('Tonemap Mode')=='LUT' and zone.get('Tonemap LUT Enabled')=='true'
    kind,path_lut=zone['Tonemap LUT'].split(';')
    assert kind=='ColorLUT' and path_lut=='Textures/Sunward/SeaGlass.cube'
    lut=assets/path_lut
    assert lut.is_file() and read(lut.with_suffix('.cube.meta'))['uuid'] in uuids
    assert ET.parse(assets/'Materials/Sunward/plateGlass.xml').find('surfaceshader').get('name')=='Shaders/BLGL/SW_Window.shader'
    glass_owners=set()
    player_fov=float(fields(root.find(".//component[@type='Camera']"))['FOV'])
    assert abs(player_fov-63.453048375)<.0001
    assert comps['Light']==155 and comps['StaticModel']==4204
    assert comps['RigidBody']==comps['CollisionShape']==1081
    seen=set();num=instances=0
    placed=collections.Counter()
    bundled=collections.Counter()
    for node in root.iter('node'):
        comp=node.find("component[@type='StaticModel']")
        if comp is None:continue
        aa,cc=fields(node),fields(comp)
        model=cc['Model'].split(';uuid://')[1]
        name=uuids[model].stem
        index=int(aa['Name'].rsplit('  ',1)[1])-1
        assert index not in seen and 0<=index<4204
        seen.add(index)
        materials=[uuids[k.removeprefix('uuid://')].stem for k in cc['Material'].split(';')[1:]]
        assert len(materials)==model_info[name][0],name
        if name in batches:
            assert materials==batches[name]['materials'],(name,materials)
            bundled[name]+=1
        if name in plants:
            source_mats=batches[name]['source_materials'] if name in batches else materials
            assert source_mats==plants[name]['materials'],name
            placed[name]+=1
        number=index+1
        if 1451<=number<=1464:
            half=(number-1451)%2
            bay=by_bay[number-half]
            part=fleet['geometry'][bay['kind']][half]
            assert name==part['stem'] and aa['Name'].split('  ')[0]==bay['name']+('_Glass' if half else '')
            assert aa['Rotation']==bay['orientation'] and aa['Scale']=='1 1 1'
            assert all(abs(x-y)<1.e-5 for x,y in zip(map(float,aa['Position'].split()),bay['position']))
            assert fields(node.find("component[@type='CollisionShape']"))['LOD Level']=='2'
            if not half:
                assert abs(float(aa['Position'].split()[1])-.001)<1.e-5
                paint=materials[part['materials'].index('Coach')]
                mat=ET.parse(assets/'Materials/Coachwork'/(paint+'.xml'))
                env=mat.find("surfacetexture[@name='bay_map']")
                assert env.get('texture')==f'Textures/Coachwork/Bay{number}.png'
        elif 4198<=number<=4204:
            assert name=='Contact' and node.find("component[@type='CollisionShape']") is None
        if 'plateGlass' in materials:glass_owners.add(name)
        assert materials.count('windowFrame')==int(name in FRONTS),name
        num+=len(materials);instances+=model_info[name][1]
        shape=node.find("component[@type='CollisionShape']")
        if shape is not None:
            assert fields(shape)['Model']==cc['Model'] and fields(shape)['Shape Type']=='TriangleMesh'
    assert glass_owners=={k+'_Crystal' for k in FRONTS}
    assert placed=={k:rec['instances'] for k,rec in plants.items()}
    assert bundled=={k:rec['instances'] for k,rec in batches.items()}
    saved=foliage['slots_saved']+streets['slots_saved']
    assert len(seen)==4204 and num==31585-saved and instances==46595068
    assert set(loose)==set(re.findall(r'uuid://([\w-]+)',path.read_text(encoding='utf8')))
    result=dict(project=key['name'],scene_sha256=sha(path),verified_native_ids=len(uuids),scene_bindings=len(loose),
                models=len(model_info),model_triangles=sum(v[1] for v in model_info.values()),instance_triangles=instances,
                placements=len(seen),material_slots=num,materials=len(mats),shaders=len(shaders),maps=tex_count,
                optimized_meshes=len(placed),optimized_instances=sum(placed.values()),
                batched_meshes=len(bundled),batched_instances=sum(bundled.values()),slot_reduction=saved,
                editor_start_fov_y=player_fov,tonemap_lut=path_lut,tonemap_sha256=sha(lut),
                glazed_frontages=sorted(glass_owners),
                parked_cars=len(by_bay),grounded_unique_wheels=sum(wheels.values()),
                static_colliders=comps['CollisionShape'],lights=comps['Light'],
                sun_intervals=suns[0]['Temporal Shadow Intervals'],temporal_shadow_budget=temporal['max_atlas_bytes'])
    return result
if __name__=='__main__':
    result=verify()
    print(json.dumps(result,indent=2))
    if '--save' in sys.argv:make_json(cache/'scene.json',result)
