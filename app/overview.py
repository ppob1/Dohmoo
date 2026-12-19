"""Opt-in read-only whole desktop and explicitly scoped cross-window navigation."""
import re,time
import desktop as d,brain,flows,decide,deskplan,talk
from desktop import Halt
def request(t):
    t=re.sub(r'^(?:(?:请|请你|帮我|麻烦你)\s*)+','',t.strip(' 。！'))
    if re.fullmatch(r'(?:看|看看|看下|看一下|读|读屏|查看|描述|识别|分析)(?:一下)?(?:整个桌面|所有屏幕|全部屏幕|整个屏幕|全桌面|全屏|所有显示器)(?:上有什么|有什么|的内容)?',t):return 'view',''
    if t in ('列出桌面窗口','有哪些窗口','查看所有窗口'):return 'windows',''
    m=re.fullmatch(r'(?:在|从)(?:整个桌面|全部窗口|所有窗口|整个屏幕)(?:上|中|里)?[，, ]*(?:单击|点击|点一下|点开)(.{1,36})',t)
    if m:return 'click',m[1].strip('“”「」 ')
def run(engine,j,req):
    op,label=req
    j.check(False)
    if op=='windows':
        titles=[t[:55] for h,t in d.windows() if d.usable(h)][:10]
        return '已打开的窗口\n'+'\n'.join(titles) if titles else '未检测到普通窗口'
    origin=d.gui.GetForegroundWindow()
    if op=='view':
        if j.safe:j.confirm('将读取所有显示器上的可见内容，仅交给本机 Basalt 描述。')
        j.check(False)
        if d.usable(origin):
            j.hwnd=origin;deskplan.guard(j)
            field=d.bridge.read('focus',j)
            if field and field['secret']:raise Halt('密码输入区域不读屏')
        engine.ui.status(j,'正在查看整个桌面','所有显示器 · 仅本地分析')
        img=d.ImageGrab.grab(all_screens=True)
        j.check(False)
        j.chat=True
        return brain.describe(talk.ChatHandle(j),lambda a,b:None,'描述整个桌面可见的窗口、任务栏及布局，概括到软件名称即可。不得复述个人、凭据、账号或消息内容。',img)
    if decide.risky(label) or not label:raise Halt('跨窗口只支持普通导航，请先切到目标窗口')
    targets=[];start=time.monotonic()
    class Scan:
        def check(self,*a):
            j.check(False)
            if d.gui.GetForegroundWindow()!=origin:raise Halt('扫描时前台已切换')
            if time.monotonic()-start>7:raise Halt('桌面扫描超时，未进行点击')
    engine.ui.status(j,'在可见窗口中查找',label)
    for h,t in d.windows():
        if not d.usable(h) or flows.exe(h) in deskplan.BLOCKED or re.search(r'密码|验证码|安全验证|password manager',t,re.I):continue
        try:l,y,r,b=d.rect(h)
        except Halt:continue
        if not any(d.owns(h,x,z) for x in range(l+5,r,115) for z in range(y+5,b,95)):continue
        proxy=Scan();proxy.hwnd=h
        for v in d.bridge.controls(proxy):
            if decide.clean(v['name'])==decide.clean(label) and v['role'] in decide.ROLES:
                targets.append((h,v))
                if len(targets)>1:raise Halt('多个窗口或位置存在同名目标，请先选中目标窗口')
    if not targets:raise Halt('没有找到唯一且可见的普通控件，请先展开目标窗口')
    h,found=targets[0];flows.activate(j,h,origin);j.hwnd=h;j.wait(.16)
    deskplan.guard(j)
    current=[v for v in d.bridge.controls(j) if v['name']==found['name']]
    if len(current)!=1 or any(current[0][k]!=found[k] for k in ('role','cx','cy','w','h')):raise Halt('目标变化，已取消点击')
    engine.saved=(h,d.rect(h),current,time.monotonic())
    return engine.step(j,'点击一号')
