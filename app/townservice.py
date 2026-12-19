"""Single-instance local town worker. The parent starts it but does not own its lifetime."""
from contextlib import contextmanager
from pathlib import Path
import ctypes as C
from ctypes import wintypes as W
import json,os,sys,time,tempfile,threading,subprocess
import win32event as event,win32api as api
from desktop import Run,Cancelled,Halt

ROOT=Path(__file__).resolve().parent
SCRIPT=Path(__file__).resolve()
NAME=r'Local\Dohmoo.LocalPilot.Town.GemProfile.v1'
_kernel=C.WinDLL('kernel32',use_last_error=True)
_create=_kernel.CreateMutexW
_create.argtypes=[C.c_void_p,W.BOOL,W.LPCWSTR]
_create.restype=W.HANDLE

def _write(filename,**data):
    data.update(pid=os.getpid(),time=time.time())
    with tempfile.NamedTemporaryFile(dir=ROOT,prefix='.town-',suffix='.tmp',delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write(json.dumps(data,ensure_ascii=False).encode('utf-8'));f.flush();os.fsync(f.fileno())
        except BaseException:
            f.close();tmp.unlink(missing_ok=True);raise
    try:
        for attempt in range(4):
            try:os.replace(tmp,ROOT/filename);return
            except PermissionError:
                if attempt==3:raise
                time.sleep(.025)
    finally:tmp.unlink(missing_ok=True)

def _read(filename):
    try:
        with (ROOT/filename).open('rb') as f:data=json.loads(f.read(65536).decode('utf-8-sig'))
        if isinstance(data,dict):return data
    except (ValueError,OSError):pass
    return {}

def _event(access):
    try:return event.OpenEvent(access,False,NAME+'.stop')
    except api.error:return None

def running():
    # Both objects are process-owned. An old PID or JSON alone is not evidence
    # of a live worker. During interpreter startup the inherited handles exist.
    stop_event=_event(event.SYNCHRONIZE)
    if stop_event is None:return False
    try:
        try:lock=event.OpenMutex(event.SYNCHRONIZE,False,NAME)
        except api.error:return False
        lock.Close()
        return True
    finally:stop_event.Close()

@contextmanager
def profile_lock():
    """Wrap foreground game sessions in this same lock to prevent a launch race."""
    C.set_last_error(0)
    handle=_create(None,False,NAME)
    error=C.get_last_error()
    if not handle:raise Halt('无法锁定宝石小镇存档，未启动')
    try:
        if error==183:
            raise Halt('宝石小镇正在后台经营，请勿重复启动' if running() else '宝石小镇存档正在使用，请先结束当前游戏')
        # Chromium holds this file exclusively on Windows. Never delete or
        # replace a stale lockfile or attempt to close a user's browser.
        try:
            with (ROOT/'GemProfile'/'lockfile').open('rb'):pass
        except FileNotFoundError:pass
        except OSError:raise Halt('宝石小镇浏览器仍在使用存档，请先结束当前游戏')
        yield handle
    finally:api.CloseHandle(handle)

def _pythonw():
    p=Path(sys.executable)
    for candidate in (p.with_name('pythonw.exe'),p):
        if candidate.name.lower() in ('pythonw.exe','python.exe') and candidate.is_file():return str(candidate)
    raise Halt('没有找到当前助手使用的 Python 解释器')

def start():
    """Hand the named objects to pythonw at process creation. No polling gap for F8."""
    try:
        with profile_lock() as mutex:
            stop_event=event.CreateEvent(None,True,False,NAME+'.stop')
            try:
                handles=[mutex,int(stop_event)]
                startup=subprocess.STARTUPINFO(lpAttributeList={'handle_list':handles})
                try:
                    for h in handles:os.set_handle_inheritable(h,True)
                    child=subprocess.Popen([_pythonw(),'-B','-X','utf8',str(SCRIPT),'--town-worker',*map(str,handles)],
                        cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                        creationflags=subprocess.CREATE_NO_WINDOW,close_fds=True,startupinfo=startup)
                finally:
                    for h in handles:os.set_handle_inheritable(h,False)
                if child.poll() is not None:return '后台进程启动失败，请查看宝石小镇状态'
                return '已启动宝石小镇后台经营。说“宝石小镇状态”查看，F8 停止'
            finally:stop_event.Close()
    except Halt as exc:return str(exc)
    except (OSError,ValueError,api.error):return '未能启动宝石小镇后台进程，请检查本机 Python 和存档'

def stop():
    handle=_event(event.EVENT_MODIFY_STATE)
    if handle is None:return '宝石小镇未在后台运行'
    try:
        event.SetEvent(handle)
        return '已通知宝石小镇停止，正在退出本轮操作'
    finally:handle.Close()

def status():
    active=running()
    meta=_read('townservice.json')
    state=_read('townstate.json')
    phase=str(state.get('phase') or '')[:90]
    if active:
        handle=_event(event.SYNCHRONIZE)
        try:stopping=bool(handle and event.WaitForSingleObject(handle,0)==event.WAIT_OBJECT_0)
        finally:
            if handle:handle.Close()
        label='正在停止' if stopping else ('后台经营中' if meta.get('state')=='running' else '启动中')
    elif meta.get('state')=='error':
        err=_read('townerror.json')
        label='已暂停 · '+(str(err.get('message',''))[:130] if err.get('pid')==meta.get('pid') else '后台异常')
    elif meta.get('state')=='running':label='后台已退出，未自动重启'
    else:label='后台已停止'
    def number(key):
        n=state.get(key)
        return f'{n:,}' if type(n) is int else str(n)[:20] if isinstance(n,str) else '—'
    details='第 '+number('day')+' 天 · 金币 '+number('coins')+' · 加工 '+number('orders')+' 单 · 交付 '+number('deliveries')+' 单'
    if state.get('vision'):details='第 '+number('day')+' 天 · 最近可见金币 '+number('coins')+' · 自主决策 '+number('steps')+' 步'
    chapter=' '.join(str(state.get('chapter','')).split())[:50]
    if chapter:details+='\n'+chapter
    if phase:details+=' · '+phase
    return '宝石小镇 · '+label+('\n'+('' if active else '上次进度 · ')+details if state else '')

def _worker(mutex,signal,run=None):
    """Called only with handles inherited by a new process. Stop never force-kills Chromium."""
    job=Run(0);job.background=True;job.gaming=True
    def deny(*args):
        raise Halt('本轮需要人工处理，已暂停。未切换正在使用的模型')
    job.confirm=deny
    done=threading.Event()
    def monitor():
        while not done.is_set():
            if event.WaitForSingleObject(signal,40)==event.WAIT_OBJECT_0:
                job.stop();return
    watcher=threading.Thread(target=monitor,daemon=True,name='Town-stop')
    try:
        if not running() or event.WaitForSingleObject(mutex,0) not in (event.WAIT_OBJECT_0,event.WAIT_ABANDONED):return 2
        # Chromium and any helper processes must not inherit the service lease.
        for h in (mutex,signal):os.set_handle_inheritable(h,False)
        watcher.start()
        _write('townservice.json',state='running')
        try:
            if event.WaitForSingleObject(signal,0)==event.WAIT_OBJECT_0:job.stop()
            job.check(False)
            if run is None:
                import townlogic
                run=townlogic.run
            job.check(False);run(job)
        except Cancelled:pass
        except Exception as exc:
            if not job.cancel.is_set():
                message=str(exc)[:160] if isinstance(exc,Halt) else '后台异常 · '+type(exc).__name__
                _write('townerror.json',message=message)
                _write('townservice.json',state='error')
                return 1
        _write('townservice.json',state='stopped')
        return 0
    finally:
        done.set()
        if watcher.is_alive():watcher.join(.25)
        api.CloseHandle(signal);api.CloseHandle(mutex)

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--town-worker':
        sys.exit(_worker(int(sys.argv[2]),int(sys.argv[3])))
    elif len(sys.argv)==1:start()

