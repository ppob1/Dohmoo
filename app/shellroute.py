"""Small, explicit Windows shell intents, independent of the foreground application."""
import re,time
import desktop as d,flows
from desktop import Halt
APPS={'微信':('微信','weixin.exe','wechat.exe'),'任务管理器':('任务管理器','taskmgr.exe'),'资源管理器':('文件资源管理器','explorer.exe'),'文件资源管理器':('文件资源管理器','explorer.exe'),'设置':('设置','systemsettings.exe'),'记事本':('记事本','notepad.exe'),'edge':('Microsoft Edge','msedge.exe'),'微软浏览器':('Microsoft Edge','msedge.exe'),'谷歌浏览器':('Google Chrome','chrome.exe'),'chrome':('Google Chrome','chrome.exe'),'chatgpt':('ChatGPT','chatgpt.exe')}
def request(s):
    t=re.sub(r'[\s，。！!、,「」“”]','',s.lower())
    t=re.sub(r'^(?:请|帮我|请你|麻烦你|给我)+','',t)
    if t in ('显示桌面','返回桌面','回到桌面','切到桌面','切换到桌面'):return ('desktop','')
    m=re.fullmatch(r'(?:点击一下|点击|点一下|点开|点|打开|切换到|切到|切换|调出|启动|按下)(?:一下)?(?:电脑|系统)?(?:的)?(任务栏(?:里面|里|上面|上|中)?的?)?(?:windows|win|微软)?(?:的)?(.+?)(?:图标|按钮|键|窗口)?(?:吧)?',t)
    if not m:return
    name=m[2]
    if name in ('开始','开始菜单','开始栏','开始界面') and (name!='开始' or m[1] or 'win' in t or '开始按钮' in t or '开始键' in t):return ('start','')
    if name=='任务管理器':return ('manager',name)
    if m[1]:
        if name=='显示桌面':return ('desktop','')
        if name=='microsoftedge':name='edge'
        if name=='googlechrome':name='chrome'
        return ('bar',name)
def fg():
    h=d.gui.GetForegroundWindow()
    return h,flows.exe(h),d.gui.GetClassName(h) if h else ''
def matched(kind,name):
    h,exe,cls=fg()
    if kind=='start':
        if exe=='startmenuexperiencehost.exe':return True
        if exe=='searchhost.exe':
            for title in ('开始','Start'):
                h=d.gui.FindWindow('Windows.UI.Core.CoreWindow',title)
                if h and flows.exe(h)=='startmenuexperiencehost.exe' and d.gui.IsWindowVisible(h):
                    cloak=d.C.c_int()
                    if not d.C.windll.dwmapi.DwmGetWindowAttribute(d.C.c_void_p(h),14,d.C.byref(cloak),4) and not cloak.value:return True
        return False
    if kind=='desktop':return exe=='explorer.exe' and cls in ('Progman','WorkerW')
    return exe in APPS[name][1:] and d.usable(h) and (exe!='explorer.exe' or flows.is_folder(h))
class Shell:
    quick=True
    def __init__(self,j,h,origin):
        self.j=j;self.hwnd=h;self.origin=origin;self.cancel=j.cancel
    def check(self,*args):
        self.j.check(False)
        if d.gui.GetForegroundWindow()!=self.origin:raise Halt('前台窗口已改变，取消系统操作')
        if self.hwnd and (self.hwnd!=d.gui.FindWindow('Shell_TrayWnd',None) or flows.exe(self.hwnd)!='explorer.exe'):raise Halt('系统任务栏已变化')
    def wait(self,t,*a):
        self.cancel.wait(t);self.check()
    def emit(self,fn,*args):
        with self.j.guard:
            self.check();fn(*args)
def run(engine,j,req):
    kind,name=req
    if kind=='bar' and name not in APPS:raise Halt('尚不能可靠核实这个任务栏应用，未点击')
    label={'manager':'任务管理器','start':'开始菜单','desktop':'显示桌面'}.get(kind,name)
    j.check(False)
    if matched(kind,name):return label+'已在前台'
    if j.safe:j.confirm('确认切换到「'+label+'」？')
    engine.ui.status(j,'Windows · '+label,'正在核对前台窗口')
    origin=d.gui.GetForegroundWindow()
    if kind in ('desktop','manager','start'):
        if kind=='manager':
            hits=[h for h,t in d.windows() if flows.exe(h)=='taskmgr.exe' and d.gui.GetClassName(h)=='TaskManagerWindow']
            if len(hits)==1:
                j.check(False);d.hands_off()
                if d.gui.IsIconic(hits[0]):d.gui.ShowWindow(hits[0],9)
                d.focus(hits[0]);j.wait(.2,False)
        if not matched(kind,name):
            codes={'start':(91,),'desktop':(91,68),'manager':(17,16,27)}[kind]
            d.key(Shell(j,None,origin),*codes)
    else:
        h=d.gui.FindWindow('Shell_TrayWnd',None)
        if not h:raise Halt('未找到主任务栏')
        proxy=Shell(j,h,origin);app=APPS[name][0]
        rows=d.bridge.controls(proxy)
        exact=[v for v in rows if v['role']=='Button' and re.fullmatch(re.escape(app)+r'(?: - 1 个运行窗口(?: 已固定)?| - 1 running window(?: pinned)?| 已固定)',v['name'],re.I)]

        if len(exact)!=1:raise Halt('任务栏没有唯一可验证的应用按钮，未点击')
        v=exact[0];x,y=v['cx'],v['cy']
        def verify():

            if not any(all(q[k]==v[k] for k in ('name','role','cx','cy')) for q in d.bridge.controls(proxy)):raise Halt('任务栏目标变化，已取消')
        d.click(proxy,x,y,verify)
    if kind=='start':j.wait(.52,False)
    for _ in range(45):
        j.check(False)
        if matched(kind,name):
            j.hwnd=d.gui.GetForegroundWindow()
            return '已核实 · '+label
        j.wait(.075,False)
    raise Halt('没有核实到「'+label+'」，不重复点击')





