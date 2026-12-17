"""Per-PID Windows graphics memory counter. This reads the project process only."""
from ctypes import wintypes as w
import ctypes as c
import time

class Value(c.Structure):
    _fields_=[('status',w.DWORD),('number',c.c_longlong)]
class Record(c.Structure):
    _fields_=[('name',c.c_wchar_p),('value',Value)]
class Memory:
    def __init__(self,pid):
        self.dll=dll=c.WinDLL('pdh')
        self.query=w.HANDLE()
        self.counters=[]
        self.prefix=f'pid_{pid}_'
        assert dll.PdhOpenQueryW(None,None,c.byref(self.query))==0
        for key in ['Dedicated Usage','Shared Usage']:
            ctr=w.HANDLE()
            name='\\GPU Process Memory('+self.prefix+'*)\\'+key
            assert dll.PdhAddEnglishCounterW(self.query,c.c_wchar_p(name),None,c.byref(ctr))==0
            self.counters.append(ctr)
    def close(self):
        self.dll.PdhCloseQuery(self.query)
    def sample(self):
        self.dll.PdhCollectQueryData(self.query)
        def get(ctr):
            size,count=w.DWORD(),w.DWORD()
            fn=self.dll.PdhGetFormattedCounterArrayW
            fn(ctr,0x400,c.byref(size),c.byref(count),None)
            if not size.value:return 0
            buf=c.create_string_buffer(size.value)
            if fn(ctr,0x400,c.byref(size),c.byref(count),buf)!=0:return 0
            v=c.cast(buf,c.POINTER(Record))
            return sum(v[i].value.number for i in range(count.value)
                       if v[i].name and v[i].name.startswith(self.prefix) and v[i].value.status<2)
        return tuple(get(ctr) for ctr in self.counters)

if __name__=='__main__':
    from project_io import *
    import runtime, re
    def observe(proc,ref,done,values):
        gpu=Memory(ref['pid'])
        try:
            while not done.wait(.3):
                if proc.poll() is not None:break
                try:current=runtime.identity(proc)
                except (OSError,AssertionError):
                    if done.wait(.5) or proc.poll() is not None:break
                    raise
                if ref!=current:break
                d,s=gpu.sample()
                if d:
                    values.append([int(time.time()*1000),round(d/1048576,1),round(s/1048576,1)])
        finally:gpu.close()
    rows=[]
    errors=[]
    def monitor(proc,ref,done):
        try:observe(proc,ref,done,rows)
        except Exception as exc:errors.append(exc)
    log=runtime.run('_proc/performance.lua',1920,1080,timeout=720,label='perf',observe=monitor)
    if errors:raise errors[0]
    s=log.with_suffix('.lua.txt').read_text('utf8')
    assert 'SUNWARD PROFILE PASS' in s
    measures=[];street=[]
    for item in re.finditer(r'SUNWARD VIEW (\d) frames=(\d+) ms=(\d+) p95=(\d+) render=(\d+) draws=(\d+) fast=(\d)',s):
        i,n,t,percentile,tris,draw,fast=map(int,item.groups())
        (street if fast else measures).append({'camera':i,'frames':n,'total_ms':t,'mean_ms':round(t/n,3),'fps':round(n*1000/t,2),
                         'p95_ms':percentile,'last_primitives':tris,'last_batches':draw})
    assert [i['camera'] for i in measures]==list(range(7)) and rows
    assert [i['camera'] for i in street]==list(range(1,7))
    def avg(data):
        ms=sum(q['total_ms'] for q in data)/sum(q['frames'] for q in data)
        return dict(ms=round(ms,3),fps=round(1000/ms,2))
    totals=avg(measures)
    ref=next(q for q in reversed([json.loads(line) for line in (cache/'runtime.jsonl').read_text().splitlines()]) if q.get('log')==log.name)
    result=dict(version=ref['version'],pid=ref['pid'],when=ref['at'],size=ref['size'],
                views=measures,**totals,street_full=avg(measures[1:]),street_quick=avg(street),quick_views=street,
                memory_samples=len(rows),
                peak_dedicated_MiB=max(row[1] for row in rows),peak_shared_MiB=max(row[2] for row in rows),
                method='Uncapped D3D11, EndRendering wall time. Each camera and preset settles for 50 then measures 150 consecutive frames. Full mode covers 0 to 6. Quick mode is available for street views 1 to 6. Tests alternate preset order. PDH per-PID GPU Process Memory every 300 ms, includes loading.')
    make_json(cache/'benchmark.json',result)
    print(json.dumps(result,indent=2))
