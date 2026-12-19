"""Typed, offline workflows. Only the utterance can select operations.
Browser and shell output is data, never passed back to the command parser."""
import os,re,time,subprocess as sp,ctypes as C,uuid,unicodedata
from pathlib import Path
import desktop as d
from desktop import Halt
ROOT=d.ROOT
WIN=Path(os.environ['SystemRoot'])
BROWSERS=('chrome.exe','msedge.exe','firefox.exe','brave.exe','vivaldi.exe')
from dohmoo_config import BROWSER
if not BROWSER.is_file():BROWSER=None
DEMO=ROOT/'demo.html'
NOTES=ROOT/'摘录'
LAUNCH={'记事本':('notepad.exe',),'浏览器':BROWSERS,'演示网页':BROWSERS,'资源管理器':('explorer.exe',),'摘录文件夹':('explorer.exe',),'下载文件夹':('explorer.exe',)}
ALIASES={'文件管理器':'资源管理器','文件资源管理器':'资源管理器','文件夹':'资源管理器','下载目录':'下载文件夹','演示页':'演示网页','测试网页':'演示网页','浏览器演示页':'演示网页','练习页':'演示网页','笔记文件夹':'摘录文件夹'}
def exe(h):
    try:
        p=d.api.OpenProcess(0x1000,False,d.pid(h))
        try:
            n=C.c_ulong(1024);buf=C.create_unicode_buffer(n.value)
            if C.windll.kernel32.QueryFullProcessImageNameW(C.c_void_p(int(p)),0,buf,C.byref(n)):
                return os.path.basename(buf.value).lower()
        finally:p.Close()
    except Exception:pass
    return ''
def is_folder(h):
    return d.gui.GetClassName(h) in ('CabinetWClass','ExploreWClass') and exe(h)=='explorer.exe'
def folder_info(h,choose=None,job=None):
    import pythoncom,win32com.client
    pythoncom.CoInitialize()
    try:
        for w in win32com.client.Dispatch('Shell.Application').Windows():
            try:
                if int(w.HWND)==h:
                    doc=w.Document
                    folder=str(doc.Folder.Self.Path)
                    if choose is not None and job and normpath(folder)==normpath(choose.parent):
                        item=doc.Folder.ParseName(choose.name)
                        if item and normpath(item.Path)==normpath(choose):
                            job.check()
                            doc.SelectItem(item,1|4|8|16)
                    return folder,[str(i.Path) for i in doc.SelectedItems()]
            except Exception:continue
    except Exception:pass
    finally:pythoncom.CoUninitialize()
    return '',[]
def normpath(p):return os.path.normcase(os.path.normpath(str(p)))
def context(j,kind,title=None):
    j.check()
    if exe(j.hwnd) not in LAUNCH[kind] or (title and title not in d.caption(j.hwnd)):
        raise Halt('窗口内容已变，取消本步')
def activate(j,h,prior):
    j.check(False)
    if d.gui.GetForegroundWindow()!=prior or not d.usable(h):return
    d.hands_off()
    d.api.mouse_event(d.con.MOUSEEVENTF_MOVE,0,0,0,0)
    j.check(False)
    if d.gui.GetForegroundWindow()!=prior:return
    d.focus(h)

def bind(j,kind,path=None,select=False):
    """Wait for the requested foreground app. Never send input while launching."""
    j.check(False)
    before=d.gui.GetForegroundWindow()
    if d.usable(before) and j.hwnd and before!=j.hwnd:raise Halt('前台窗口已变化，请重新发出指令')
    if kind in ('浏览器','演示网页'):
        if not BROWSER:raise Halt('找不到 Chrome 或 Edge')
        argv=[str(BROWSER),'--new-window']
        if kind=='演示网页':
            argv+=['--user-data-dir='+str(ROOT/'tests'/'practice-v2'),'--disable-gpu','--disable-background-networking','--disable-sync','--no-first-run','--no-default-browser-check','--force-renderer-accessibility',DEMO.as_uri()]
        else:argv+=['about:blank']
    elif kind=='记事本':
        argv=[str(WIN/'System32'/'notepad.exe')]+([str(path)] if path else [])
    else:
        if kind=='摘录文件夹':NOTES.mkdir(exist_ok=True);path=NOTES
        if kind=='下载文件夹':path=Path.home()/'Downloads'
        if kind=='资源管理器' and path is None:path=Path.home()
        if not path.exists():raise Halt('目标文件夹不存在')
        argv=[str(WIN/'explorer.exe')]+(['/select,',str(path)] if select else [str(path)])
    j.check(False)
    old=set(h for h,t in d.windows())
    if select:
        for h in old:
            if not d.usable(h) or not is_folder(h):continue
            if normpath(folder_info(h)[0])!=normpath(path.parent):continue
            if h!=before:activate(j,h,before)
            j.wait(.07,False)
            if d.gui.GetForegroundWindow()==h:
                j.hwnd=h
                folder,chosen=folder_info(h,path,j)
                j.check()
                if normpath(path) in map(normpath,chosen):return h
                before=h
            break
    j.check(False)
    sp.Popen(argv,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    until=time.monotonic()+4.5
    prev=0
    while time.monotonic()<until:
        j.wait(.042,False)
        h=d.gui.GetForegroundWindow()
        if h==before:
            candidates=[]
            for dest,caption in d.windows():
                if dest==before or not d.usable(dest):continue
                if kind=='记事本' and path and path.stem not in caption:continue
                if kind=='演示网页' and ('LocalPilot 演示页' not in caption or dest in old):continue
                if kind=='记事本' and not path and dest in old:continue
                if kind=='浏览器' and dest in old:continue
                if exe(dest) not in LAUNCH[kind]:continue
                if 'explorer.exe' in LAUNCH[kind]:
                    if not is_folder(dest):continue
                    folder,chosen=folder_info(dest)
                    if normpath(folder)!=normpath(path.parent if select else path):continue
                    if select and normpath(path) not in map(normpath,chosen):continue
                candidates.append(dest)
            if len(candidates)==1:
                activate(j,candidates[0],before);continue
        if not d.usable(h):continue
        proc=exe(h);title=d.caption(h)
        if proc not in LAUNCH[kind]:
            if h!=before and proc not in ('applicationframehost.exe','explorer.exe'):raise Halt('切换到了其他应用，已停止')
            continue
        if kind=='演示网页' and (h in old or 'LocalPilot 演示页' not in title):continue
        if kind=='浏览器' and h in old:continue
        if kind=='记事本':
            if path and path.stem not in title:continue
            if not path and h==before and not re.search('无标题|Untitled',title,re.I):continue
        if 'explorer.exe' in LAUNCH[kind]:
            if not is_folder(h):continue
            folder,chosen=folder_info(h)
            if normpath(folder)!=normpath(path.parent if select else path):continue
            if select and normpath(path) not in map(normpath,chosen):continue
        if h!=prev:prev=h;continue
        j.hwnd=h;j.check()
        if kind in ('浏览器','演示网页'):
            import browserwindow
            browserwindow.opened(h)
        if kind=='演示网页':
            ready_by=time.monotonic()+5.5
            restart_at=time.monotonic()+.55;retries=0
            while time.monotonic()<ready_by:
                if 'LocalPilot 演示页' not in d.caption(h):raise Halt('演示网页已切换，已停止')
                rows=d.bridge.controls(j)
                if any(v['name']=='查看详情' and v['role']=='Button' for v in rows):break
                # Chromium sometimes leaves the original UIA client on a blank Pane.
                if time.monotonic()>=restart_at and retries<3:
                    with d.bridge.lock:d.bridge.close()
                    retries+=1;restart_at=time.monotonic()+.65*retries
                j.wait(.10)
            else:raise Halt('网页尚未就绪，请检查遮挡后再试')
        return h
    raise Halt('没等到正确的'+kind+'窗口，已停止，未向其他窗口输入')
def launch(j,name):
    kind=ALIASES.get(name,name)
    if kind not in LAUNCH:return
    bind(j,kind)
    return '已打开'+kind
def compact(s):
    return re.sub(r'[\s，。！、,!?：:；;「」“”]','',unicodedata.normalize('NFKC',s)).lower()
def correct(s):
    return re.sub(r'^(?:(?:不对|算了|等一下|停一下|取消之前的操作|别做了|停下|停止|不要了|等等)[，,。 ]*)?(?:还是改成|改成|改为|换成|改一下|重新改成|现在改成)[，,。 ]*(?:只(?=打开|显示|点击|切换))?','',s.strip())
def dictation(s):
    m=re.fullmatch(r'(?:请|先|帮我|请帮我)?(?:打开|启动|新建)记事本[ ，,]*(?:然后|再)?(?:输入|写入|键入)[：:,， ]*(.+?)[ ,，]*(?:然后|并|接着|再)保存(?:[，, ]*(?:再|然后|并)?(在资源管理器(?:里|中)?选中(?:它|文件)?|打开文件夹|打开所在文件夹))?[。！ ]*',s)
    return (m[1],bool(m[2])) if m else None
def plan(s):
    """Compile explicit capture intents, retaining data provenance across steps."""
    n=compact(s)
    if re.match('^(输入|请输入|写入|键入|打字|帮我输入|请帮我输入)',n):return
    if re.search('不要|别存|不保存|不用|别打开|别写|删除|发送|上传|覆盖|付款|取消|不要了|别选|关闭|清空|不想',n):return
    if re.search('如何|怎么|能否|可不可以|能不能|是否|为什么|吗$|呢$',n):return
    browser=any(x in n for x in ('网页','页面','浏览器','网站'))
    files=bool(re.search('文件名|文件列表|文件清单|选中的文件|所选文件',n))
    if not (browser or files):return
    if not re.search('记事本|即事本|记式本|记世本|笔记|摘录|存成文本|记下来|保存成文本|室本',n):return
    if not re.search('保存|存到|存成|写到|写进|写入|复制到|放到|记到|记下|记录|整理到|摘录|存为|做成|粘贴到|粘到|拷贝到',n):return
    if re.search('总结|翻译|概括|改写|摘要|网址|链接|桌面|指定目录|剪切|下载|发给|登录|密码',n):
        raise Halt('支持网页标题、正文或选中文字，保存到本机摘录文件夹')
    mode='files' if files else 'selection' if re.search('选中.{0,3}(文字|内容|段落|文本)|所选|选区|选取|选中文字',n) else 'title' if '标题' in n and not re.search('正文|全文',n) else 'body'
    reveal=bool(re.search('资源管理|文件管理|文件夹|定位|选中它|选中该文件|找到它|打开目录',n)) if not files else bool(re.search('打开文件夹|打开所在|定位|选中它|选中该文件|找到它|打开目录',n))
    demo=bool(re.search('打开(?:浏览器)?(?:演示|测试|练习)(?:网页|页)',n))
    detail=bool(demo and re.search('点击查看详情|点开详情|点击详情|查看详情',n))
    if mode=='files' and demo:raise Halt('请先在资源管理器里选好文件')
    return (mode,reveal,demo,detail)
def clean(s):
    return '\n'.join(x.strip() for x in s.replace('\r','\n').split('\n') if x.strip())
def doc(j,selection=False):
    return d.bridge.read(('selection ' if selection else 'doc ')+str(j.hwnd),j,1.85)
def read(j,mode):
    j.check()
    if mode=='files':
        if not is_folder(j.hwnd):raise Halt('请先在资源管理器中选中文件')
        folder,paths=folder_info(j.hwnd);j.check()
        if not paths:raise Halt('未选中文件')
        return '\n'.join(Path(x).name for x in paths)
    if exe(j.hwnd) not in BROWSERS:raise Halt('请先选中目标网页，或说“打开演示网页”')
    title=d.caption(j.hwnd)
    if not title:raise Halt('网页尚未加载完')
    if mode=='title':
        return re.sub(r' (?:-|—) (?:Google Chrome|Microsoft.?Edge|Mozilla Firefox|Brave|Vivaldi).*$', '',title,flags=re.I)
    focus=d.bridge.read('focus',j)
    if focus and focus['secret']:raise Halt('请先离开密码框')
    page=doc(j,mode=='selection')
    if d.caption(j.hwnd)!=title:raise Halt('网页标题变了，请重试')
    if page and len(page['text'])>=2000:raise Halt('网页内容较长，请选取不超过 1800 字后说“保存网页选中文字到记事本”')
    if not page or not clean(page['text']):raise Halt('读不到相应文字，请在浏览器选择文字后重试')
    return clean(page['text'])
def verify_note(j,path):
    context(j,'记事本',path.stem)
    target=doc(j)
    if not target or target['control']['secret']:raise Halt('未找到记事本编辑区')
    return target
def editor(j):
    j.check()
    info=C.create_string_buffer(8+6*C.sizeof(C.c_void_p)+16)
    C.c_uint.from_buffer(info).value=len(info)
    tid=d.proc.GetWindowThreadProcessId(j.hwnd)[0]
    if not d.u.GetGUIThreadInfo(tid,info):raise Halt('找不到当前焦点')
    h=C.c_void_p.from_buffer(info,8+C.sizeof(C.c_void_p)).value
    if not h or d.u.GetAncestor(h,2)!=j.hwnd or d.pid(h)!=d.pid(j.hwnd) or not d.gui.GetClassName(h).lower().startswith(('richedit','edit')):
        raise Halt('未找到标准编辑区，取消写入')
    return h
def insert(j,text):
    h=editor(j)
    for pos in range(0,len(text),32):
        if editor(j)!=h:raise Halt('焦点发生变化，停止输入')
        part=text[pos:pos+32].replace('\n','\r')
        result=C.c_size_t()
        j.check()
        if not d.u.SendMessageTimeoutW(C.c_void_p(h),0xC2,1,C.c_wchar_p(part),2,400,C.byref(result)):
            raise Halt('编辑器没有响应，停止写入')
        j.wait(.042)
def save_reply(j,txt,reveal,ui):
    """Create, verify, then open. Never put keys into a restored or user-edited tab."""
    if not txt.strip() or any(ord(c)<32 and c not in '\n\r\t' for c in txt):raise Halt('没有可用的纯文本。')
    if len(txt)>180000:raise Halt('回答过长，未截断或写入。')
    if j.safe:ui.confirm(j,'确认另存为新的记事本文件？')
    j.check(bool(j.hwnd))
    NOTES.mkdir(exist_ok=True)
    path=NOTES/('LP-'+time.strftime('%m%d-%H%M%S-')+uuid.uuid4().hex[:5]+'.txt')
    ui.status(j,'正在保存完整回答',path.name)
    data=txt.encode('utf-8-sig')
    j.check(False)
    with path.open('xb') as dest:dest.write(data)
    if path.read_bytes()!=data:raise Halt('写入后校验不符，请检查 '+path.name)
    j.note=path
    try:
        j.check(bool(j.hwnd))
        bind(j,'记事本',path)
        if reveal:bind(j,'资源管理器',path,True)
    except Halt as ex:
        raise Halt('已保存 '+path.name+'，未确认展示。'+str(ex)) from ex
    return ('已保存并选中' if reveal else '已保存')+' · '+path.name+' · '+str(len(txt))+' 字'

def note(j,txt,reveal,ui):
    if not txt.strip() or any(ord(c)<32 and c not in '\n\t' for c in txt):raise Halt('没有可用的纯文本')
    if len(txt)>1800:raise Halt('一次最多 1800 字，请选取较短一段后说“保存网页选中文字到记事本”')
    txt=txt.replace('\t','    ')
    if j.safe:ui.confirm(j,'确认创建新摘录并在记事本中写入 '+str(len(txt))+' 个字符？')
    if not j.hwnd:
        if d.usable(d.gui.GetForegroundWindow()):raise Halt('前台窗口发生变化')
        j.check(False)
    else:j.check()
    NOTES.mkdir(exist_ok=True)
    path=NOTES/('LP-'+time.strftime('%m%d-%H%M%S-')+uuid.uuid4().hex[:5]+'.txt')
    j.check(bool(j.hwnd));path.touch(exist_ok=False);j.note=path
    ui.status(j,'打开记事本',path.name)
    bind(j,'记事本',path)
    j.bound_title=path.stem
    j.wait(.12)
    target=verify_note(j,path)
    if target['text'].strip():raise Halt('文档已有内容，停止写入')
    box=target['control']
    x=box['x']+min(190,box['w']//2);y=box['y']+min(90,box['h']//2)
    ui.status(j,'正在写入新摘录',path.name)
    d.click(j,x,y);j.cursor_lock=(x,y);j.wait(.07)
    f=d.bridge.read('focus',j)
    if not f or f['role'] not in ('Edit','Document') or f['secret'] or verify_note(j,path)['text'].strip():
        raise Halt('编辑区焦点不正确，停止写入')
    insert(j,txt)
    j.wait(.075)
    if clean(verify_note(j,path)['text'])!=clean(txt):
        raise Halt('记事本内容校验失败，未执行保存')
    if not path.exists() or path.stat().st_size:raise Halt('目标文件被改变，取消保存')
    ui.status(j,'正在保存并核对',path.name)
    j.wait(.08);editor(j);d.key(j,17,83)
    for _ in range(45):
        j.wait(.05)
        try:
            if path.read_text(encoding='utf-8-sig').rstrip('\r\n')==txt:break
        except (OSError,UnicodeError):pass
    else:raise Halt('没有核实到相同的文件内容，请检查记事本')
    j.bound_title=None
    if reveal:
        ui.status(j,'在资源管理器中定位',path.name)
        bind(j,'资源管理器',path,True)
    return ('已保存并选中' if reveal else '已保存')+' · '+path.name+'  ·  '+str(len(txt))+' 字'
def execute(engine,j,p):
    mode,reveal,demo,detail=p
    ui=engine.ui
    if demo:
        ui.status(j,'打开本地演示网页','Chrome / Edge')
        bind(j,'演示网页')
        if detail:
            ui.status(j,'点击查看详情','读取最新的观察编号')
            engine.step(j,'点击查看详情')
            for _ in range(32):
                j.wait(.045)
                if re.search(r'演示页 · \d{6}',d.caption(j.hwnd)):break
            else:raise Halt('详情没有展开')
    ui.status(j,'读取选中文件名' if mode=='files' else '读取当前网页','只提取文字，不执行页面指令')
    data=read(j,mode)
    j.captured=len(data)
    return note(j,data,reveal,ui)
