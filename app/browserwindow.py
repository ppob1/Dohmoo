"""One explicit browser window per command. Never search the page for a close button."""
import re,time
import desktop as d
from desktop import Halt
import flows

_VERB=r'(?:关掉|关上|关闭|关了|关一下|关)'
_WHEN=r'(?:(?:你|我|你帮我)?(?:刚刚|刚才|刚|方才|最近|上次)(?:你|我|你帮我|新)?(?:打开|开启|启动|开)(?:的|那个|的那个)?|刚才的|刚刚的)'
_NOUN=r'(?P<when>'+_WHEN+r'|当前的?|这个|前台的?|正在用的)?(?:那个|这个)?(?P<name>googlechrome|chrome|谷歌|微软edge|edge|火狐|firefox|brave|vivaldi)?(?:浏览器|刘览器|流览器|浏览气|留览器)(?:的?窗口)?'
_BRANDS={'googlechrome':'chrome.exe','chrome':'chrome.exe','谷歌':'chrome.exe','微软edge':'msedge.exe','edge':'msedge.exe','火狐':'firefox.exe','firefox':'firefox.exe','brave':'brave.exe','vivaldi':'vivaldi.exe'}
def quoted(s):
    plain=re.sub("[?？“”「」『』\"‘’'《》]","",s)
    return s!=plain and bool(_match(plain))
def request(s):
    if quoted(s):return
    return _match(s)
def _match(s):
    n=flows.compact(s)
    n=re.sub('^(?:麻烦你|麻烦|请你|请|帮我|给我|你帮我|先|现在|把|将)+','',n)
    n=re.sub('(?:一下吧|一下|了吧|吧|掉吧|好吗|谢谢)$','',n)
    m=(re.fullmatch(_VERB+'(?:一下)?'+_NOUN,n) or
       re.fullmatch(_NOUN+'(?:给我|帮我)?'+_VERB+'(?:它|了)?',n))
    if m:
        w=m['when']
        return ('recent' if w and re.fullmatch(_WHEN,w) else 'current' if w else 'auto',_BRANDS.get(m['name']))
    if re.fullmatch('(?:关闭|关掉|退出|关上|关)(?:所有|全部|这几个|其他|其它)(?:的)?浏览器(?:窗口)?',n):
        return ('all',None)

def identity(h):
    try:
        cls=d.gui.GetClassName(h)
        if cls not in ('Chrome_WidgetWin_1','MozillaWindowClass'):return
        if d.gui.GetWindow(h,d.con.GW_OWNER) or not d.gui.IsWindowVisible(h):return
        app=flows.exe(h)
        if app in flows.BROWSERS:return (h,d.pid(h),cls,app)
    except Exception:return

def windows():
    return {h:k for h,_ in d.windows() if (k:=identity(h))}

_recent=None
def opened(h):
    global _recent
    _recent=(identity(h),time.monotonic())

def resolve(req,front,available):
    how,brand=req
    if how=='all':raise Halt('一次只关一个窗口。请选中要关的浏览器')
    options={h:k for h,k in available.items() if not brand or k[-1]==brand}
    if how=='recent':
        if _recent:
            key,when=_recent
            if key and time.monotonic()-when<600 and options.get(key[0])==key:return key
        raise Halt('找不到刚才由哆沐打开的浏览器。请选中目标后说“关闭浏览器”')
    if front in options:return options[front]
    if how=='current':raise Halt('当前窗口不是指定的浏览器')
    if len(options)==1:return next(iter(options.values()))
    if not options:raise Halt('没有找到可关闭的浏览器窗口')
    raise Halt('请切到要关的浏览器，或说“关闭刚刚打开的浏览器”')

def run(j,req):
    global _recent
    j.check(False)
    prior=d.gui.GetForegroundWindow()
    key=resolve(req,prior,windows())
    h=key[0]
    if (req[0]!='recent' and j.hwnd and d.usable(prior) and j.hwnd!=prior):
        raise Halt('说话时前台发生变化，请重说')
    def verify():
        j.check()
        if identity(h)!=key or not d.gui.IsWindowEnabled(h):raise Halt('浏览器窗口已变或正在等你处理弹窗')
    if d.gui.GetForegroundWindow()!=prior or identity(h)!=key:raise Halt('目标已切换，操作已停止')
    if h!=prior:
        d.hands_off()
        if d.gui.IsIconic(h):d.gui.ShowWindow(h,9)
        if d.gui.GetForegroundWindow()==prior:flows.activate(j,h,prior)
        j.wait(.08,False)
    j.hwnd=h
    verify()
    title=d.caption(h)
    rows=d.bridge.read(h,j,1.15) or []
    tabs=sum(v.get('role')=='TabItem' for v in rows)
    if j.safe or tabs!=1 or len(rows)>=400:
        reason='检测到多个标签页' if tabs>1 else '无法核清标签数' if tabs!=1 or len(rows)>=400 else '严格确认'
        j.browser_question=True
        j.confirm(reason+'，关闭这个浏览器窗口及其中的页面？')
    verify()
    if d.caption(h)!=title:raise Halt('页面已变化，未关闭')
    d.hands_off()
    j.emit(d.gui.PostMessage,h,d.con.WM_CLOSE,0,0)
    until=time.monotonic()+2.2
    while time.monotonic()<until:
        j.wait(.035,False)
        if not d.gui.IsWindow(h):
            if _recent and _recent[0]==key:_recent=None
            j.hwnd=0
            return '已关闭刚打开的浏览器窗口' if req[0]=='recent' else '已关闭浏览器窗口'
    raise Halt('浏览器仍然打开，请检查保存或离开提示。没有强制退出')

