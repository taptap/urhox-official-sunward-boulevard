"""Photograph the seven parking bays for local reflections and check the dressed cars.

Usage from the project root: python -B production/coachwork_bake.py probes [--batch plates]
                         or: python -B production/coachwork_bake.py street [--batch cars]
"""
import argparse
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image
import numpy as np
import runtime

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / '.cache' / 'sunward-cars'
FACES = (('east', 0, 90), ('west', 0, -90), ('top', -90, 0),
         ('ground', 90, 0), ('north', 0, 0), ('south', 0, 180))


def sites():
    scene = ET.parse(ROOT/'assets/Scenes/Sunward.xml')
    places = {}
    for node in scene.iter('node'):
        a = {i.get('name'): i.get('value') for i in node.findall('attribute')}
        number = a.get('Name','').split('  ')[-1]
        if number.isdigit() and int(number) in range(1451,1465,2):
            x, _, z = map(float, a['Position'].split())
            places[int(number)] = (x, 1.05, z)
    assert len(places) == 7
    return places


def look(eye, aim, fov):
    x, y, z = (b-a for a,b in zip(eye, aim))
    return (*eye, -math.degrees(math.atan2(y, math.hypot(x,z))), math.degrees(math.atan2(x,z)), fov)


def sights():
    # The cameras are deliberately separate from the 13 original editorial cuts.
    return {
        'Rosso': look((-35.65,1.03,109.05),(-29.96,.74,105.38),27),
        'Daylight': look((-33.33,.80,107.04),(-31.77,.555,106.13),24),
        'Fender': look((-32.10,.56,107.60),(-31.0,.43,106.35),27),
        'Tail': look((-25.9,1.09,108.85),(-29.95,.70,105.41),32),
        'Spyder': look((31.92,1.17,-1.26),(26.48,.81,-5.16),28),
        'Riviera': look((33.15,1.35,1.92),(38.20,.91,5.07),32),
        'Midnight': look((5.92,1.46,51.30),(9.73,1.06,46.25),32),
        'Cream': look((-6.22,1.08,73.93),(-9.73,.76,78.85),31),
        'Lagoon': look((-40.47,1.49,111.22),(-46.11,1.06,114.89),31),
        'Cobalt': look((-27.05,1.00,108.43),(-22.18,.76,105.11),31),
    }


def shoot(mode, batch, cameras, width, height):
    assert batch.replace('-','').replace('_','').isalnum()
    folder=WORK/batch
    folder.mkdir(parents=True, exist_ok=False)
    lines=[f'{batch} {mode} {width} {height}']
    for i,(name, cam) in enumerate(cameras.items()):
        settle = 50 if i == 0 else (10 if mode=='probe' else 30)
        lines.append(f'{name} {settle} '+' '.join(f'{value:.9f}' for value in cam))
    (WORK/'views.txt').write_text('\n'.join(lines)+'\n',encoding='ascii')
    runtime.cache=WORK
    log=runtime.run('_proc/coachwork.lua',800,450,label=batch,timeout=2400)
    files = list(folder.glob('*.png'))
    assert len(files)==len(cameras),(len(files),log)
    for name in cameras:
        with Image.open(folder/(name+'.png')) as image:
            assert image.size == (width,height)
    print('Exposures',len(files),batch)


def octahedron(folder, number, size):
    # Project around +Y, keeping seams off the sky and the horizontal facades.
    u = ((np.arange(size,dtype=np.float32)+.5)/size)*2-1
    x,z = np.meshgrid(u,u)
    y = 1-np.abs(x)-np.abs(z)
    low = y<0
    x[low],z[low] = (1-abs(z[low]))*np.sign(x[low]),(1-abs(x[low]))*np.sign(z[low])
    result = np.zeros((size,size,3),dtype=np.float32)
    weight = np.zeros((size,size),dtype=np.float32)
    maxdir=np.maximum.reduce([abs(x),abs(y),abs(z)])
    # Image coordinates: +right, +down, optical axis. A guard band permits
    # blending the six plate edges before trilinear filtering.
    axes = ((-z,-y,x),(z,-y,-x),(x,z,y),(x,-z,-y),(x,-y,z),(-x,-y,-z))
    for (right,down,d),(face,_,_) in zip(axes,FACES):
        pix=np.asarray(Image.open(folder/f'{number}_{face}.png').convert('RGB')).astype('f')/255
        use=d>maxdir*.967
        t = .5/math.tan(math.radians(46.2))/d[use]
        sx = np.clip((.5+right[use]*t)*pix.shape[1]-.5,0,pix.shape[1]-1.01)
        sy = np.clip((.5+down[use]*t)*pix.shape[0]-.5,0,pix.shape[0]-1.01)
        ix,iy = sx.astype('i'),sy.astype('i')
        a,b = (sx-ix)[:,None],(sy-iy)[:,None]
        color = (1-b)*((1-a)*pix[iy,ix]+a*pix[iy,ix+1])+b*((1-a)*pix[iy+1,ix]+a*pix[iy+1,ix+1])
        w=np.clip((d[use]/maxdir[use]-.967)/.033,0,1)
        result[use]+=color*w[:,None]
        weight[use]+=w
    assert weight.min()>.98
    rgb=result/weight[:,:,None]
    return Image.fromarray(np.clip(np.rint(rgb*255),0,255).astype('uint8'))


# Hand-composed physical camera moves for the local inspection reel.
# Each shot specifies frame count, start/end eye, start/end aim, vertical FOV,
# focus plane in metres, and f-stop. No renders or external footage are inputs.
MOVES=[
 ('Spyder',  60, (32.48,1.32,-1.87), (31.49,1.02,-.74), (26.48,.80,-5.16), (26.44,.76,-5.12), 28,5.35,3.5),
 ('Riviera', 48, (33.75,1.41,1.17), (32.56,1.13,2.60), (38.18,.83,5.07), (38.23,.76,5.06),31,5.02,3.2),
 ('Midnight',56, (5.17,1.29,50.84), (6.48,1.13,51.85), (9.69,1.02,46.28), (9.78,.97,46.27),32,5.20,3.8),
 ('Cream',   42, (-6.91,1.27,73.43), (-5.60,1.06,74.36), (-9.73,.80,78.85), (-9.77,.74,78.87),30,5.03,3.0),
 ('Lagoon',  44, (-40.99,1.24,110.56), (-40.13,1.45,111.90), (-46.11,1.0,114.89), (-46.10,1.06,114.89),29,5.50,3.6),
 ('Cobalt',  54, (-27.64,1.21,107.62), (-26.66,.88,109.21), (-22.22,.76,105.11), (-22.17,.73,105.11),31,4.76,3.5),
 ('Fender',  36, (-32.36,.56,107.51), (-31.89,.68,107.75), (-31.06,.381,106.29), (-31.08,.387,106.31),30.0,1.74,4.0),
 ('Daylight',40, (-33.23,.89,107.21), (-33.01,.71,106.82), (-31.72,.56,106.13), (-31.72,.531,106.21),24,1.66,4.4),
 ('Tail',    44, (-25.46,1.24,108.54), (-26.08,1.01,109.42), (-29.81,.76,105.43), (-29.80,.72,105.44),33,4.29,3.4),
 ('Rosso',   72, (-36.36,1.12,108.49), (-34.81,.87,110.05), (-30.05,.76,105.52), (-30.03,.72,105.47),29,5.12,3.4),
]


def tour():
    keys=[]
    starts={}
    for shot,(tag,count,start,end,aim0,aim1,fov,focus,stop) in enumerate(MOVES,1):
        starts[tag]=len(keys)
        lens=10.125/math.tan(math.radians(fov*.5))
        for i in range(count):
            x=i/(count-1)
            w=x*.74+(.5-.5*math.cos(math.pi*x))*.26
            def lerp(a,b):return tuple(l+(r-l)*w for l,r in zip(a,b))
            eye,aim=lerp(start,end),lerp(aim0,aim1)
            if tag in ('Daylight','Fender'):
                focus=math.dist(eye,aim)
            keys.append((*look(eye,aim,fov),focus,shot,lens,stop))
    return keys,starts


def reel(batch,width,samples):
    import render
    assert batch.startswith('coachwork-') and batch.replace('-','').isalnum()
    assert width%32==0 and samples in (2,4,6,8,12,16)
    out=ROOT/'.cache'/batch
    out.mkdir(parents=True,exist_ok=False)
    keys,starts=tour()
    with (out/'camera.keys').open('x',encoding='ascii') as f:
        for key in keys:
            print(' '.join(f'{v:.10g}' for v in key),file=f)
    runtime.cache=WORK
    render.TAKES=[{'first':frame} for frame in starts.values()]
    render.render(batch,'film',range(len(keys)),width,width*9//16,24,0,
                  samples=samples,timeout=7200)
    print('Finished vehicle reel',len(keys),'frames')
    master(batch)


def master(batch):
    """Encode a mute BT.709 master and decode every frame before reporting it."""
    import subprocess
    import finish
    import json
    assert batch.startswith('coachwork-') and batch.replace('-','').isalnum()
    out=ROOT/'.cache'/batch
    keys,starts=tour()
    with Image.open(out/'film_00000.bmp') as frame:
        width,height=frame.size
    for i in range(len(keys)):
        assert (out/f'film_{i:05d}.bmp').stat().st_size==width*height*3+54
    movie=out/'Sunward_Cars.mp4'
    if not movie.exists():
        draft=out/'encoding.mp4'
        subprocess.run(['ffmpeg','-nostdin','-hide_banner','-v','error','-xerror','-n',
            '-framerate','24','-start_number','0','-i',str(out/'film_%05d.bmp'),
            '-frames:v',str(len(keys)),'-an','-vf','scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p',
            '-c:v','libx264','-crf','14','-preset','medium','-profile:v','high','-threads','7',
            '-g','72','-force_key_frames','expr:'+'+'.join('eq(n,'+str(k)+')' for k in starts.values()),
            '-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
            '-metadata','title=Sunward Boulevard | Coachwork','-movflags','+faststart',str(draft)],check=True)
        draft.rename(movie)
    finish.META['film']=(batch,width,height,24,len(keys),movie.name)
    finish.TAKES=[{'first':n} for n in starts.values()]
    finish.KEYS=tuple(starts[tag]+n//2 for tag,n,*_ in MOVES)
    info=finish.summary('film',movie)
    (out/'reel.json').write_text(json.dumps(info,indent=2)+'\n',encoding='utf8')
    print('Verified',info['decoded_frames'],'frames at',width,height,info['sha256'])
    return movie


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode', choices=['probes','street','project','reel','boards','master'])
    ap.add_argument('--batch')
    ap.add_argument('--width',type=int,default=1920)
    ap.add_argument('--samples',type=int,default=6)
    args=ap.parse_args()
    if args.mode=='master':
        master(args.batch or 'coachwork-feature')
        return
    if args.mode=='reel':
        reel(args.batch or 'coachwork-feature',args.width,args.samples)
        return
    if args.mode=='boards':
        keys,starts=tour()
        shots={}
        for tag,n,*_ in MOVES:
            for marker,i in [('A',0),('B',n-1)]:
                shots[tag+marker]=keys[starts[tag]+i][:6]
        shoot('street',args.batch or 'boards',shots,args.width,args.width*9//16)
        return
    if args.mode=='street':
        shoot('street',args.batch or 'cars',sights(),args.width,args.width*9//16)
        return
    batch=args.batch or 'plates'
    if args.mode=='probes':
        cams={f'{k}_{face}': (*p,pitch,yaw,92.4) for k,p in sites().items() for face,pitch,yaw in FACES}
        shoot('probe',batch,cams,640,640)
    for k in sites():
        octahedron(WORK/batch,k,1536 if k==1451 else 1024).save(WORK/batch/f'Bay{k}.png')


if __name__=='__main__':
    main()
