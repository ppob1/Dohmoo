"""Win32 operations. Every action is bound to one foreground window and a revocable run."""
import ctypes as C, os,sys,time,math,threading as th,subprocess as sp,queue,json,re
from pathlib import Path
import win32gui as gui, win32api as api, win32con as con, win32process as proc
from PIL import Image,ImageGrab,ImageChops,ImageStat

ROOT=Path(__file__).resolve().parent
u=C.windll.user32
try:u.SetProcessDpiAwarenessContext(C.c_void_p(-4))
except Exception:pass
class Halt(Exception):pass
class Cancelled(Exception):pass

class Run:
    def __init__(self,hwnd):
        self.hwnd=hwnd
        self.cancel=th.Event()
        self.guard=th.Lock()
        self.voice_hold=False
        self.net=None
        self.bound_title=None
        self.cursor_lock=None
        self.t0=time.monotonic()
    def check(self,foreground=True):
        if self.cancel.is_set():raise Cancelled()
        if self.cursor_lock and math.dist(gui.GetCursorPos(),self.cursor_lock)>22:raise Halt('检测到鼠标接管，停止剩余操作')
        if foreground and self.bound_title and self.bound_title not in caption(self.hwnd):raise Halt('记事本标签页已切换，停止写入')
        if foreground and (not usable(self.hwnd) or gui.GetForegroundWindow()!=self.hwnd):
            raise Halt('目标窗口已切换，操作已停止')
    def wait(self,t,foreground=True):
        self.cancel.wait(t)
        self.check(foreground)
    def stop(self):
        self.cancel.set()
        if self.net:
            try:self.net.sock.shutdown(2)
            except Exception:pass
    def await_voice(self):
        # Pause before final observation; never sleep between button-down and release.
        until=time.monotonic()+8
        while self.voice_hold:
            self.wait(.025)
            if time.monotonic()>until:raise Halt('插话尚未结束，已暂停桌面动作。')
        self.check()
    def emit(self,fn,*args):
        with self.guard:
            self.check()
            if self.voice_hold:raise Halt('正在核对插话，未继续操作。')
            if getattr(self,'before_effect',None) and fn!=api.SetCursorPos:
                self.before_effect();self.check()
            if self.voice_hold:raise Halt('正在核对插话，未继续操作。')
            fn(*args)
def pid(h):
    try:return proc.GetWindowThreadProcessId(h)[1]
    except Exception:return -1
def usable(h):
    return bool(h and gui.IsWindow(h) and gui.IsWindowVisible(h) and not gui.IsIconic(h) and pid(h)!=os.getpid() and gui.GetClassName(h) not in ('Progman','WorkerW','Shell_TrayWnd','Shell_SecondaryTrayWnd'))
def caption(h):
    try:return gui.GetWindowText(h) if usable(h) else ''
    except Exception:return ''
def focus(h):
    if usable(h) and gui.GetForegroundWindow()!=h:
        try:gui.SetForegroundWindow(h)
        except Exception:pass
def windows():
    out=[]
    def add(h,_):
        if not gui.IsWindowVisible(h) or pid(h)==os.getpid() or not gui.GetWindowText(h):return True
        if gui.GetWindowLong(h,con.GWL_EXSTYLE)&con.WS_EX_TOOLWINDOW:return True
        if gui.GetClassName(h) in ('Progman','WorkerW','Shell_TrayWnd'):return True
        cloaked=C.c_int()
        C.windll.dwmapi.DwmGetWindowAttribute(C.c_void_p(h),14,C.byref(cloaked),4)
        if not cloaked.value:out.append((h,gui.GetWindowText(h)))
        return True
    gui.EnumWindows(add,None)
    return out
def rect(h):
    l,t,r,b=gui.GetWindowRect(h)
    x,y,w,z=[api.GetSystemMetrics(i) for i in (76,77,78,79)]
    box=max(l,x),max(t,y),min(r,x+w),min(b,y+z)
    if box[2]-box[0]<30 or box[3]-box[1]<25:raise Halt('请将目标窗口移到屏幕内')
    return box
def inside(box,x,y):
    return box[0]<=x<box[2] and box[1]<=y<box[3]
def owns(h,x,y):
    target=gui.WindowFromPoint((int(x),int(y)))
    return target and u.GetAncestor(target,2)==h
def screenshot(job):
    job.check()
    box=rect(job.hwnd)
    img=ImageGrab.grab(bbox=box,all_screens=True)
    job.check()
    return img,box
def sample(x,y):
    # Copy only the small target, independent of the desktop resolution.
    dc=gui.GetDC(0)
    mem=bmp=old=None
    try:
        mem=gui.CreateCompatibleDC(dc)
        bmp=gui.CreateCompatibleBitmap(dc,90,42)
        old=gui.SelectObject(mem,bmp)
        gui.BitBlt(mem,0,0,90,42,dc,x-45,y-21,con.SRCCOPY)
        buf=C.create_string_buffer(90*42*4)
        if C.windll.gdi32.GetBitmapBits(C.c_void_p(int(bmp)),len(buf),buf)!=len(buf):
            return ImageGrab.grab(bbox=(x-45,y-21,x+45,y+21),all_screens=True).convert('L')
        return Image.frombytes('RGB',(90,42),buf.raw,'raw','BGRX',0,1).convert('L')
    finally:
        if old:gui.SelectObject(mem,old)
        if mem:gui.DeleteDC(mem)
        if bmp:gui.DeleteObject(bmp)
        gui.ReleaseDC(0,dc)
def changed(prev,x,y):
    diff=ImageChops.difference(prev,sample(x,y))
    return ImageStat.Stat(diff).mean[0]>16

class Bridge:
    def __init__(self):
        self.lock=th.Lock()
        self.p=None
    def close(self):
        if self.p:
            try:self.p.kill()
            except Exception:pass
            self.p=None
    def read(self,k,job,timeout=1.25):
        with self.lock:
            job.check()
            if not self.p or self.p.poll()!=None:
                self.p=sp.Popen([str(ROOT/'Controls66.exe')],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL,encoding='utf8',creationflags=sp.CREATE_NO_WINDOW)
            result=queue.Queue()
            def fetch(p):
                try:
                    p.stdin.write(str(k)+'\n');p.stdin.flush()
                    result.put(json.loads(p.stdout.readline()))
                except Exception:result.put(None)
            th.Thread(target=fetch,args=(self.p,),daemon=True).start()
            end=time.monotonic()+timeout
            try:
                while time.monotonic()<end:
                    try:
                        data=result.get(timeout=.025)
                        job.check()
                        return data
                    except queue.Empty:job.check()
            except Exception:
                self.close();raise
            self.close()
            return None
    def controls(self,job):
        box=rect(job.hwnd);seen=set();items=[]
        query='nav '+str(job.hwnd) if getattr(job,'ribbon_nav',False) is True else job.hwnd
        for v in self.read(query,job,1.65) or []:
            if not v['enabled'] or v['secret'] or v['role']=='Document':continue
            x,y=v['x']+v['w']//2,v['y']+v['h']//2
            if (x,y) in seen or not inside(box,x,y):continue
            if v['w']*v['h']>(box[2]-box[0])*(box[3]-box[1])*.45:continue
            if not owns(job.hwnd,x,y):continue
            seen.add((x,y));v.update(cx=x,cy=y)
            items.append(v)
        items.sort(key=lambda v:(v['cy']//12,v['cx']))
        for i,v in enumerate(items):v['id']=i+1
        return items
bridge=Bridge()
def hands_off():
    if any(u.GetAsyncKeyState(k)&32768 for k in (16,17,18,91,92,1,2)):
        raise Halt('请松开鼠标按键和修饰键，再试一次')
def glide(job,x,y):
    hands_off()
    a,b=gui.GetCursorPos()
    start=time.perf_counter()
    distance=math.hypot(x-a,y-b)
    dur=min(.23,.086+distance/9200) if getattr(job,'quick',False) else min(.40,.145+distance/6800)
    prev=(a,b)
    while True:
        job.check()
        if math.dist(gui.GetCursorPos(),prev)>18:raise Halt('检测到你移动了鼠标，已让出控制')
        t=min(1,(time.perf_counter()-start)/dur)
        q=t*t*(3-2*t)
        prev=(round(a+(x-a)*q),round(b+(y-b)*q))
        job.emit(api.SetCursorPos,prev)
        if t>=1:break
        job.wait(.008)
def click(job,x,y,verify=None):
    job.check()
    if not owns(job.hwnd,x,y):raise Halt('目标被遮挡，请移开遮挡窗口再试')
    glide(job,x,y)
    job.wait(.028)
    if verify:verify()
    if math.dist(gui.GetCursorPos(),(x,y))>3 or not owns(job.hwnd,x,y):raise Halt('目标位置发生变化，取消点击')
    hands_off()
    job.emit(api.mouse_event,con.MOUSEEVENTF_LEFTDOWN,0,0,0,0)
    try:job.cancel.wait(.023)
    finally:api.mouse_event(con.MOUSEEVENTF_LEFTUP,0,0,0,0)
def key(job,*codes):
    job.check()
    hands_off()
    down=[]
    try:
        for k in codes:
            job.emit(api.keybd_event,k,0,0,0);down.append(k)
    finally:
        for k in reversed(down):api.keybd_event(k,0,2,0)
def scroll(job,sign,n=5):
    x,y=gui.GetCursorPos()
    if not owns(job.hwnd,x,y):
        l,t,r,b=rect(job.hwnd)
        x,y=(l+r)//2,(t+b)//2
        if not owns(job.hwnd,x,y):raise Halt('请先把鼠标放到要滚动的区域')
        glide(job,x,y)
    for i in range(n):
        hands_off()
        if math.dist(gui.GetCursorPos(),(x,y))>22 or not owns(job.hwnd,*gui.GetCursorPos()):raise Halt('鼠标已离开目标窗口')
        job.emit(api.mouse_event,0x0800,0,0,sign*120,0)
        job.wait(.042)
class KBD(C.Structure):
    _fields_=[('vk',C.c_ushort),('scan',C.c_ushort),('flags',C.c_uint),('time',C.c_uint),('extra',C.c_size_t)]
class INPUT(C.Structure):
    _fields_=[('type',C.c_uint),('pad',C.c_uint),('kb',KBD),('tail',C.c_ulonglong)]
def type_chars(job,s):
    def pair(unit):
        buf=(INPUT*2)(*[INPUT(1,0,KBD(0,unit,flag,0,0),0) for flag in (4,6)])
        if u.SendInput(2,buf,C.sizeof(INPUT))!=2:raise Halt('系统拒绝输入，请检查目标权限')
    job.check()
    for i,ch in enumerate(s):
        hands_off()
        raw=ch.encode('utf-16-le')
        for j in range(0,len(raw),2):job.emit(pair,int.from_bytes(raw[j:j+2],'little'))
        if i%4==3:job.wait(.012)
def listen_keys(callback,exit_event):
    from ctypes import wintypes as wt
    msg=wt.MSG()
    combos=[(1,0x4003,32,'voice'),(2,0x4003,ord('J'),'type'),(3,0x4003,ord('M'),'marks'),(4,0x4000,0x77,'stop')]
    ok={}
    for id,mod,k,op in combos:
        if u.RegisterHotKey(None,id,mod,k):ok[id]=op
        else:callback('failed:'+op)
    last=0;held=False
    try:
        while not exit_event.wait(.011):
            while u.PeekMessageW(C.byref(msg),None,0x312,0x312,1):
                if msg.wParam in ok:callback(ok[msg.wParam])
            now=time.monotonic();esc=bool(u.GetAsyncKeyState(27)&32768)
            if esc and not held:
                if now-last<.48:callback('stop');last=0
                else:last=now
            held=esc
    finally:
        for id in ok:u.UnregisterHotKey(None,id)

