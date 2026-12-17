"""Resume complete frames only. Always photograph the actual editable project."""
from project_io import *
from render import render,TAKES
import argparse,struct,re

def next_frame(batch,track,w,h,limit):
    directory=cache/batch
    if not directory.is_dir():return 0
    assert directory.resolve()==directory and directory.parent==cache
    with os.scandir(directory) as entries:
        files=sorted((e for e in entries if e.name.startswith(track+'_') and e.name.endswith('.bmp')),key=lambda e:e.name)
    for i,entry in enumerate(files):
        assert entry.name==f'{track}_{i:05d}.bmp' and i<limit,(i,entry.name)
        assert entry.is_file(follow_symlinks=False) and entry.stat().st_size==54+w*h*3,entry.name
    if files:
        with open(files[-1].path,'rb') as fp:header=fp.read(54)
        assert header[:2]==b'BM' and struct.unpack_from('<iiHHI',header,18)==(w,h,1,24,0)
    return len(files)

def shoot(track,batch,until=None):
    w,h,limit=(3840,2160,1043) if track=='film' else (1920,1080,1019)
    stops=[t['first']+t['frames'] for t in TAKES] if track=='film' else [510,1019]
    if until:stops=[i for i in stops if i<until]+[until]
    n=next_frame(batch,track,w,h,limit)
    assert until is None or 0<until<=limit
    # Avoid mixing revisions when resuming a shoot.
    tag=cache/batch/'capture-inputs.json'
    capture=[base/p for p in ['production/negative.py','production/render.py','production/takes.json',
        'scripts/LuaScripts/Stage.lua','scripts/LuaScripts/Lenses.lua','scripts/_proc/record.lua',
        'scripts/LuaScripts/Visibility.lua','scripts/LuaScripts/StreetCells.lua',
        'scripts/LuaScripts/LocalBindings.lua','.project/engine.json']]
    capture.extend(p for p in assets.rglob('*') if p.is_file() and p.suffix!='.meta')
    digest=hashlib.sha256()
    for p in sorted(capture):
        digest.update(p.relative_to(base).as_posix().encode('utf8')+b'\0'+sha(p).encode('ascii'))
    signature=dict(track=track,size=[w,h],count=limit,inputs=digest.hexdigest())
    if n:
        if not tag.is_file() or read(tag)!=signature:
            raise ValueError('Scene or camera sources differ. Use a new --edition name instead of mixing frames.')
    else:make_json(tag,signature)
    for last in stops:
        if n>=last:continue
        assert last<=limit
        print('Shooting',track,n,'through',last-1,'in',batch,flush=True)
        render(batch,track,range(n,last),w,h,40,0,'bmp',28800,0)
        n=last
    assert next_frame(batch,track,w,h,limit)>=stops[-1]

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('track',choices=('film','walk','both'))
    a.add_argument('--until',type=int)
    a.add_argument('--edition',help='Use a new frame directory under .cache')
    ns=a.parse_args()
    assert ns.edition is None or re.fullmatch('[A-Za-z0-9_-]{1,48}',ns.edition)
    tag=('-'+ns.edition) if ns.edition else ''
    if ns.track in ('film','both'):shoot('film','feature'+tag,ns.until)
    if ns.track in ('walk','both'):shoot('walk','promenade'+tag,ns.until)
