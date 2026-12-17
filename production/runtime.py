"""Windows local launch and verification. Uses the latest installed paired Runtime only."""
from project_io import *
import subprocess, re, time, ctypes as ct, argparse, datetime
from ctypes import wintypes as w
def installations():
    # An explicit install root is useful on workstations with several editor channels.
    custom=os.environ.get('URHOX_EDITOR_HOME')
    if custom:
        yield Path(custom).expanduser()
        return
    # Prefer the system drive and standard per-machine / per-user install folders.
    roots=[Path(os.environ.get('SystemDrive','C:') + '/')/'Maker', Path.home()/'Applications']
    for variable in ('ProgramFiles','ProgramW6432','LOCALAPPDATA'):
        if os.environ.get(variable):
            folder=Path(os.environ[variable])
            roots.extend([folder,folder/'Programs'])
    for root in set(roots):
        for folder in root.glob('UrhoXEditor*'):
            yield folder
            yield from folder.glob('UrhoXEditor*')

def installed():
    roots=list(installations())
    options={}
    for home in set(roots):
        if not (home/'installation.json').is_file():continue
        inst=read(home/'installation.json')
        for p in (home/'versions').glob('*'):
            if not (p/'urhox-editor-build.json').is_file():continue
            data=read(p/'urhox-editor-build.json')
            if not all((p/x).is_file() for x in ['UrhoXEditor.exe','UrhoXRuntime.exe']):continue
            assert data['release_id']==p.name==data['version']+'_'+data['build_id']
            if data['platform']!='windows-x64':continue
            version=tuple(map(int,re.findall(r'\d+',data['version'])))
            key=(version,tuple(map(int,data['build_id'].split('.')[:2])))
            options[key]=(p,data,inst)
    if not options:raise FileNotFoundError('Set URHOX_EDITOR_HOME to the local Editor installation directory')
    p,data,inst=options[max(options)]
    assert inst['current_release']==data['release_id'],(inst['current_release'],data['release_id'])
    assert data['commit'] in data['build_id']
    for n in ('UrhoXEditor.exe','UrhoXRuntime.exe'):
        with (p/n).open('rb') as f:assert f.read(2)==b'MZ'
    return p
def env():
    out=os.environ.copy()
    for key,name in (('TEMP','temp'),('TMP','temp'),('TMPDIR','temp'),('LOCALAPPDATA','local'),('APPDATA','roaming'),('XDG_CACHE_HOME','local')):
        d=cache/name
        d.mkdir(parents=True,exist_ok=True)
        out[key]=str(d)
    out.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8',PYTHONUTF8='1')
    return out
def meta():
    lib=installed()/'project-tools'/'project_builder.py'
    log=cache/'meta.log'
    with log.open('wb') as f:
        proc=subprocess.run([sys.executable,'-B',str(lib),'--project',str(base),'--meta-only'],cwd=base,env=env(),stdout=f,stderr=subprocess.STDOUT)
    print(log.read_text('utf-8-sig',errors='replace')[-620:])
    proc.check_returncode()
def identity(proc):
    kernel=ct.WinDLL('kernel32',use_last_error=True)
    handle=w.HANDLE(int(proc._handle))
    filename=ct.create_unicode_buffer(32768)
    count=w.DWORD(len(filename))
    start,stop,krn,usr=(w.FILETIME() for _ in range(4))
    if not kernel.QueryFullProcessImageNameW(handle,0,filename,ct.byref(count)):raise ct.WinError(ct.get_last_error())
    if not kernel.GetProcessTimes(handle,ct.byref(start),ct.byref(stop),ct.byref(krn),ct.byref(usr)):raise ct.WinError(ct.get_last_error())
    pid=kernel.GetProcessId(handle)
    assert pid==proc.pid
    assert '-tapcode_dir='+base.as_posix() in proc.args
    return dict(pid=pid,created=(start.dwHighDateTime<<32)+start.dwLowDateTime,project=str(base),executable=filename.value)
def log_run(event,data):
    path=cache/'runtime.jsonl'
    t=datetime.datetime.now().astimezone().isoformat(timespec='milliseconds')
    with path.open('a',encoding='utf8') as f:
        print(json.dumps(dict(event=event,at=t,**data),ensure_ascii=False),file=f,flush=True)
def paired(editor):
    # The stock desktop Runtime writes logs and compiled shader caches next to its executable.
    # Stage its exact binaries and shipped resources locally, leaving the installation alone.
    import shutil
    local=cache/('runtime-'+editor.name)
    local.mkdir(parents=True,exist_ok=True)
    for p in [editor/'UrhoXRuntime.exe',*editor.glob('*.dll')]:
        target=local/p.name
        if not target.exists():shutil.copy2(p,target)
        assert sha(p)==sha(target)
    if not (local/'Res').exists():shutil.copytree(editor/'Res',local/'Res')
    # Desktop tool_mode mounts just Res and ResCache, not Data/CoreData.
    if not (local/'assets-ready').exists():
        for name in ('Data','CoreData'):shutil.copytree(editor/name,local/'ResCache',dirs_exist_ok=True)
        (local/'assets-ready').write_text(editor.name,encoding='ascii')
    return local
def run(script='LuaScripts/main.lua',width=1920,height=1080,headless=False,timeout=300,extra=(),label='verify',interactive=False,observe=None):
    editor=installed()
    local=paired(editor)
    exe=local/'UrhoXRuntime.exe'
    hash_exe=sha(exe)
    logs=cache/'logs';logs.mkdir(parents=True,exist_ok=True)
    logfile=logs/(label+'-'+str(time.time_ns()//1000000)+'.log')
    argv=[str(exe),script,'-tapcode_dir='+base.as_posix(),'-log','info']
    # Tool mode hides the Windows window. Play uses the same staged resources
    # in an interactive, local-only session without a login screen.
    if interactive:
        argv+=['-p','ResCache;Res','-skip_login']
    else:
        argv.append('-tool_mode')
    if headless:argv+=['-graphicsheadless']
    else:argv+=['-w','-x',str(width),'-y',str(height),'-nolimit','-width='+str(width),'-height='+str(height)]
    argv+=list(extra)
    startinfo=subprocess.STARTUPINFO()
    if not interactive:
        startinfo.dwFlags|=subprocess.STARTF_USESHOWWINDOW
        startinfo.wShowWindow=subprocess.SW_HIDE
    with logfile.open('wb') as log:
        proc=subprocess.Popen(argv,cwd=base,env=env(),startupinfo=startinfo,
                 creationflags=subprocess.CREATE_NO_WINDOW,stdout=log,stderr=subprocess.STDOUT)
        ref=identity(proc)
        assert Path(ref['executable']).resolve()==exe.resolve()
        launch=dict(**ref,version=editor.name,sha256=hash_exe,script=script,label=label,log=logfile.name,size=[width,height],headless=headless)
        log_run('launch',launch)
        print('UrhoX',editor.name,'PID',proc.pid,'log',logfile.name,flush=True)
        done=threading.Event()
        if observe:
            observer=threading.Thread(target=observe,args=(proc,ref,done),daemon=True)
            observer.start()
        try:
            code=proc.wait(timeout=timeout)
        except (Exception,KeyboardInterrupt):
            if proc.poll() is None and identity(proc)==ref:
                proc.terminate()
                proc.wait(15)
                log_run('stop-owned',dict(**ref,code=proc.returncode))
            raise
        finally:
            done.set()
            if observe:observer.join(3)
        log_run('exit',dict(**ref,code=code))
    lines=logfile.read_text('utf8',errors='replace').splitlines()
    lualogs=sorted((local/'logs/lua').glob('lua-*.log'),key=lambda p:p.stat().st_mtime)
    if lualogs and lualogs[-1].stat().st_mtime>=logfile.stat().st_ctime-1:
        data=lualogs[-1].read_text('utf8',errors='replace')
        logfile.with_suffix('.lua.txt').write_text(data,encoding='utf8')
        lines.extend(data.splitlines())
    # Some screenshot-mode runs write Lua messages directly to the console log.
    events=logfile.with_suffix('.lua.txt')
    if not events.exists() and any('SUNWARD' in line for line in lines):
        events.write_text('\n'.join(line for line in lines if 'SUNWARD' in line)+'\n',encoding='utf8')
    summary=[s.strip()[:380] for s in lines if 'SUNWARD' in s or 'Error:' in s or 'ERROR' in s or 'error:' in s]
    print('Exit',code,'lines',len(lines),'messages',len(summary))
    print('\n'.join((summary[:4]+summary[-4:] if len(summary)>8 else summary) or lines[-6:]))
    if code:raise RuntimeError('Runtime returned '+str(code)+' in '+logfile.name)
    if any('SUNWARD ERROR' in x or 'SUNWARD AUDIT ERROR' in x for x in lines):
        raise RuntimeError('Scene check failed in '+logfile.name)
    if script=='_proc/audit.lua' and not any('SUNWARD AUDIT PASS' in x for x in lines):
        raise RuntimeError('The scene audit did not finish. See '+logfile.name)
    return logfile

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('task',choices=('meta','preview','play','verify','editor-version'))
    parser.add_argument('--script',default='LuaScripts/main.lua')
    parser.add_argument('-demo','--demo',action='store_true',help='Start the 13-shot film immediately')
    parser.add_argument('-free','--free',dest='demo',action='store_false',help='Start in free roam (overrides Play.cmd)')
    parser.add_argument('--size',type=int,nargs=2,default=(1920,1080))
    parser.add_argument('--frames',type=int,default=96)
    parser.add_argument('--timeout',type=int,default=300)
    ns=parser.parse_args()
    if ns.task=='meta':meta()
    elif ns.task=='editor-version':print(installed()/'UrhoXRuntime.exe')
    else:
        args=['-demo'] if ns.demo else []
        if ns.task=='preview':
            args+=['-screenshot='+(cache/'preview.png').as_posix(),'-screenshot-frame='+str(ns.frames)]
        run(ns.script,*ns.size,timeout=None if ns.task=='play' else ns.timeout,extra=args,label=ns.task,interactive=ns.task=='play')
