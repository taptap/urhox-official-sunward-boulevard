"""Linear-light integration of native UrhoX exposures. One output per source frame."""
from project_io import *
import time, struct, ctypes
import numpy as np

def add_native(total, data, linear):
    for i in range(total.size):
        total[i]+=linear[data[i]]
def round_native(out, total, code, count):
    for i in range(out.size):
        out[i]=code[(total[i]+count//2)//count]
def integrator():
    x=np.arange(256)/255
    linear=np.rint(65535*np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)).astype('u4')
    y=np.arange(65536)/65535
    code=np.rint(255*np.where(y<=.0031308,y*12.92,1.055*y**(1/2.4)-.055)).clip(0,255).astype('u1')
    assert np.all(code[linear]==np.arange(256))
    try:
        from numba import njit
        plus=njit(nogil=True,cache=False)(add_native)
        finish=njit(nogil=True,cache=False)(round_native)
        a=np.zeros(256,'u4');b=np.arange(256,dtype='u1')
        plus(a,b,linear);plus(a,b,linear);finish(b,a,code,2)
        assert (b==np.arange(256)).all()
    except ImportError:
        def plus(total,data,linear):total+=linear[data]
        def finish(out,total,code,count):out[:]=code[(total+count//2)//count]
    return plus,finish,linear,code

def reserve(target):
    # Tell Windows Cache Manager the sample will be consumed immediately and
    # need not be flushed to the SSD under normal memory pressure.
    assert cache in target.parents and target.resolve()==target
    with target.open('xb'):pass
    if os.name=='nt':
        fn=ctypes.WinDLL('kernel32',use_last_error=True).SetFileAttributesW
        fn.argtypes=[ctypes.c_wchar_p,ctypes.c_uint32]
        if not fn(str(target),0x100):raise ctypes.WinError(ctypes.get_last_error())
    return (target,target.stat().st_ino)

def combine(plan,w,h,done,functions):
    add,finish,linear,code=functions
    size=w*h*3
    assert w%4==0
    total=np.empty(size,'u4')
    data=np.empty(size,'u1')
    hdr=bytearray(54)
    for output,samples in plan:
        total.fill(0)
        for sample,identity in samples:
            while sample.stat().st_size<size+54:
                if done.wait(.015):
                    if sample.stat().st_size>=size+54:break
                    raise RuntimeError('Interrupted while waiting for '+sample.name)
            stat=sample.stat()
            assert stat.st_ino==identity and stat.st_size==size+54,(sample,stat.st_size)
            with sample.open('rb',buffering=0) as f:
                assert f.readinto(hdr)==54 and hdr[:2]==b'BM'
                assert struct.unpack_from('<I',hdr,10)==(54,)
                assert struct.unpack_from('<iiHHI',hdr,18)==(w,h,1,24,0)
                assert f.readinto(data)==size
            add(total,data,linear)
            assert sample.resolve()==sample and cache in sample.parents and sample.stat().st_ino==identity
            for attempt in range(40):
                try:sample.unlink();break
                except PermissionError:
                    if attempt==39:raise
                    time.sleep(.02)
        finish(data,total,code,len(samples))
        assert int(data.max())>32 and int(data.min())<170,output.name
        # A stopped session must never expose a partial master as a complete frame.
        draft=sample.parent/output.name
        with draft.open('xb') as f:
            f.write(hdr);f.write(data)
        assert draft.stat().st_size==size+54 and not output.exists()
        draft.rename(output)
        if (int(output.stem.split('_')[-1])+1)%12==0:
            print('Resolved',output.name,'samples',len(samples),flush=True)
