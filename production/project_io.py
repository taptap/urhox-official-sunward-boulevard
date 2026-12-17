"""Project paths and checked writes for local scene and capture tools."""
from pathlib import Path
import os, sys, json, hashlib, threading
base=Path(__file__).resolve().parents[1]
cache=base/'.cache'
assets=base/'assets'
scripts=base/'scripts'
delivery=base/'deliverables'
cache.mkdir(exist_ok=True)
def read(p):
    return json.loads(p.read_text('utf-8-sig'))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
journal=cache/'built.jsonl'
baseline=base/'production'/'lighting.json'
known=read(baseline) if baseline.exists() else {}
if journal.exists():
    for line in journal.read_text('utf8').splitlines():
        k,value=json.loads(line)
        known[k]=value
guard=threading.Lock()
def check(p):
    assert p.resolve()==p and base in p.parents,p
    key=p.relative_to(base).as_posix()
    if p.exists() and (key not in known or sha(p)!=known[key]):
        raise RuntimeError('Refuse to replace a modified or untracked output: '+key)
    return key
def record(p):
    k=p.relative_to(base).as_posix()
    digest=sha(p)
    with guard:
        with journal.open('a',encoding='utf8') as fd:print(json.dumps([k,digest]),file=fd)
        known[k]=digest
    return digest
def put(p,data):
    if isinstance(data,str):data=data.encode('utf-8')
    key=check(p)
    h=hashlib.sha256(data).hexdigest()
    if known.get(key)==h and p.exists():return
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.writing')
    assert not tmp.exists()
    tmp.write_bytes(data)
    check(p)
    tmp.replace(p)
    assert record(p)==h
def fmt(val):
    if isinstance(val,(list,tuple)):return ' '.join(fmt(x) for x in val)
    return ('%.9g'%val) if isinstance(val,float) else str(val)
def xyz(v):return (v[1],v[2],v[0])
def make_json(p,v):put(p,json.dumps(v,ensure_ascii=False,indent=2)+'\n')
