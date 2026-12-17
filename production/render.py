"""Render the editable XML in Runtime at native resolution. No video input."""
from project_io import *
from runtime import run
from concurrent.futures import ThreadPoolExecutor
import argparse,time,re,tempfile
from PIL import Image
TAKES=read(base/'production/takes.json')
# More samples for the low focus distances, fewer where the focus approaches infinity.
DEFAULTS=(8,16,24,48,40,8,24,16,48,16,28,8,8)
def weight(i,track,samples):
    if samples:return samples
    if track=='walk':return 4
    if track=='views':return 1
    return next(v for t,v in zip(TAKES,DEFAULTS) if t['first']<=i<t['first']+t['frames'])

def render(label,track,frames,w,h,settle,steps,ext='bmp',timeout=2700,samples=1):
    assert re.fullmatch('[A-Za-z0-9_-]+',label)
    assert w%4==0 and h>0 and w>0
    target=cache/label
    assert target.resolve()==target and cache in target.parents
    target.mkdir(exist_ok=True)
    starts={i['first'] for i in TAKES}
    records=[];prev=None;files=[];plan=[];count=0
    suffix=""
    if samples!=1:
        assert ext=='bmp' and track in ('film','walk')
        from negative import integrator,combine,reserve
        funcs=integrator()
        buffer=Path(tempfile.mkdtemp(prefix='exposures-',dir=target))
        suffix=' '+buffer.name
    for n in frames:
        assert n>=0 and n<{'film':1043,'walk':1019,'views':7}[track]
        f=target/(track+'_%05d.'%n+ext)
        if f.exists() or f in files:raise FileExistsError(f)
        files.append(f)
        cut=prev is None or n!=prev+1 or (track=='film' and n in starts) or track=='views'
        ns=weight(n,track,samples)
        assert ns==1 or (2<=ns<=512 and ns%2==0)
        records.append(f'{track} {n} {settle if cut else steps} {ext} {ns}')
        if ns>1:
            stems=(buffer/(f.stem+f'_s{i:03d}.bmp') for i in range(1,ns+1))
            plan.append((f,[reserve(s) for s in stems]))
        prev=n;count+=ns
    put(cache/'camera.job',label+f'\n{w} {h}{suffix}\n'+'\n'.join(records)+'\n')
    began=time.monotonic()
    print('Batch',label,'frames',len(files),'exposures',count,'output',w,h,flush=True)
    done=threading.Event()
    with ThreadPoolExecutor(max_workers=1) as pool:
        if plan:result=pool.submit(combine,plan,w,h,done,funcs)
        try:log=run('_proc/record.lua',800,450,label=label,timeout=timeout)
        finally:done.set()
        if plan:
            result.result()
            assert buffer.resolve()==buffer and buffer.parent==target
            buffer.rmdir()
    lua=log.with_suffix('.lua.txt').read_text('utf8')
    assert 'SUNWARD RECORDED '+str(len(files)) in lua and 'SUNWARD ERROR' not in lua
    missing=[f.name for f in files if not f.is_file() or f.stat().st_size<500]
    if missing:raise RuntimeError(f'Missing {len(missing)} frames, first: {missing[0]}')
    for path in (files if ext=='png' else [files[0],files[-1]]):
        with Image.open(path) as im:assert im.size==(w,h),(path,im.size)
    duration=round(time.monotonic()-began,3)
    print('Recorded',len(files),'in',duration,'s',target.name)
    receipt=dict(label=label,track=track,first=frames[0],last=frames[-1],frames=len(files),
                 exposures=count,transport="temporary BMP",seconds=duration,resolution=[w,h],log=log.name,
                 camera_job=sha(cache/'camera.job'),scene=sha(assets/'Scenes/Sunward.xml'))
    with (cache/'renders.jsonl').open('a',encoding='utf8') as file:print(json.dumps(receipt),file=file)
    return log

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('batch')
    p.add_argument('track',choices=['film','walk','views'])
    p.add_argument('indices',type=int,nargs='*')
    p.add_argument('--range',type=int,nargs=2)
    p.add_argument('--size',type=int,nargs=2,default=(1280,720))
    p.add_argument('--warm',type=int,default=24)
    p.add_argument('--hold',type=int,default=0)
    p.add_argument('--samples',type=int,default=1,help='1 for viewport, 0 for the preset, even number for fixed integration')
    p.add_argument('--png',action='store_true')
    p.add_argument('--timeout',type=int,default=7200)
    a=p.parse_args()
    ids=range(*a.range) if a.range else a.indices
    assert ids
    render(a.batch,a.track,ids,*a.size,a.warm,a.hold,'png' if a.png else 'bmp',a.timeout,a.samples)
