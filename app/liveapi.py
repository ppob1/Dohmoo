"""Local DSH transport. Never retry an ambiguous write."""
from pathlib import Path
import subprocess as sp,sys,json,threading,atexit
import brain
from desktop import Halt
_lock=threading.Lock()
_proc=None
def close():
    global _proc
    if _proc:
        p,_proc=_proc,None
        try:p.stdin.close();p.wait(1)
        except (OSError,sp.TimeoutExpired):p.kill()
        p.stdout.close()
atexit.register(close)
class Offline(Halt):pass
READ={'state','projections','events','wait'}
TRANSIENT={'ConnectionAbortedError','ConnectionResetError','ConnectionError','RemoteDisconnected','BrokenPipeError','TimeoutError','ConnectionRefusedError','HTTP-401','HTTP-403','HTTP-502','HTTP-503','HTTP-504','PipeError','CannotSendRequest','ResponseNotReady'}
def record(method,code,retry):
    import time
    p=Path(__file__).with_name('connection.log')
    try:
        if p.exists() and p.stat().st_size>98304:p.replace(p.with_suffix('.old'))
        with p.open('a',encoding='utf8') as f:print(time.strftime('%F %T'),method,code,'retry' if retry else 'final',file=f)
    except OSError:pass
def rpc(method,**request):
    with _lock:
        for attempt in range(2):
            result=_once(method,request)
            if 'fault' not in result:return result['value']
            code=result['fault']
            retry=attempt==0 and method in READ and code in TRANSIENT
            record(method,code,retry)
            if retry:
                close()
                continue
            if code=='WebStopped':raise Offline('DSH 服务未运行，请说“打开 DSH”。')
            why=('本机连接中断' if code in TRANSIENT else '会话接口返回异常')
            action='重连后仍不可用，请检查 DSH。' if retry is False and attempt else '请检查 DSH。' if method in READ else '请到网页核对，未自动重发。'
            raise Halt('DSH '+why+' · '+code+'，'+action)
def _once(method,request):
    global _proc
    try:
        if not _proc or _proc.poll() is not None:
            close()
            _proc=sp.Popen([brain.PY,'-I','-B',str(Path(__file__).with_name('livehost.py'))],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL,creationflags=sp.CREATE_NO_WINDOW)
        _proc.stdin.write(json.dumps([method,request]).encode()+b'\n');_proc.stdin.flush()
        result=json.loads(_proc.stdout.readline())
    except (OSError,ValueError) as ex:
        close()
        return {'fault':'PipeError'}
    return result
