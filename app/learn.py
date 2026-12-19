"""Explicit lessons. Named actions only, never record keys, screenshots, or coordinates on disk."""
import threading,time,re,math,os
import desktop as d,flows,taskbook
from desktop import Halt
ALLOWED={'Button','TabItem','MenuItem','RadioButton','Hyperlink','TreeItem'}
SIMPLE={'显示编号','隐藏编号','向上滚动','向下滚动','最大化窗口','还原窗口'}
LAUNCH={'打开'+k for k in ('记事本','微信','浏览器','计算器','资源管理器','摘录文件夹','演示网页')}
def protect(s):
    import decide
    if not s or len(s)>55 or decide.risky(s) or taskbook.private.search(s) or re.search(r'交易|兑换|清除|订阅|立即|领取|买|卖|签署|发帖|收款|退订|永久|同意|执行|启动|关机|重启|重命名|退回|拒绝|禁用|启用|授权|开通|新建|创建|密码|注销|退出|密码|保密|私密|pay|purchase|order|erase|password|subscribe|approve|accept',s,re.I):
        raise Halt('技能只支持普通导航，不记录敏感、提交或破坏性操作')
    return s
def title(s):
    s=s.strip(' ，。,:：叫“”「」')
    if not re.fullmatch('[一-龥A-Za-z0-9]{2,16}',s):raise Halt('请给技能取 2 到 16 字的名字，例如“开始示范音频导航”')
    return protect(s)
def window(h):
    if not d.usable(h):raise Halt('请先选中示范或使用技能的窗口')
    app=flows.exe(h)
    if not app:raise Halt('无法核实程序名称')
    # Browser lessons are bound to the same visible tab title.
    return [app,d.caption(h) if app in flows.BROWSERS else '']
class Missing(Halt):pass
def unique(j,label,role=''):
    j.check()
    f=d.bridge.read('focus',j)
    if f and f['secret']:raise Halt('当前焦点在密码框，已停止')
    valid=[v for v in d.bridge.controls(j) if v['name']==label and v['role'] in ALLOWED and (not role or v['role']==role)]
    if len(valid)>1:raise Halt('有多个同名控件，已停止')
    if len(valid)!=1:raise Missing('请检查「'+label+'」是否可见且唯一，已停止')
    return valid[0]
class Demo:
    def __init__(self,name,h):
        self.name=name;self.scope=window(h);self.j=d.Run(h)
        self.j.check()
        self.steps=[];self.error='';self.end=threading.Event()
        self.worker=threading.Thread(target=self.watch,daemon=True)
    def watch(self):
        try:
            h=self.j.hwnd;prev=False;start=None
            while not self.end.wait(.008):
                if time.monotonic()-self.j.t0>90:raise Halt('已满 90 秒，示范已停止，请重新示范')
                down=bool(d.u.GetAsyncKeyState(1)&32768)
                if d.pid(d.gui.GetForegroundWindow())==os.getpid():
                    prev=down;start=None;continue
                self.j.check()
                if down and not prev:
                    x,y=d.gui.GetCursorPos()
                    if d.owns(h,x,y):
                        if any(d.u.GetAsyncKeyState(k)&32768 for k in (16,17,18,91,92)):raise Halt('不记录组合键操作')
                        at=d.bridge.read('point %d %d'%(x,y),self.j)
                        if not at or at['secret'] or not at['enabled'] or at['role'] not in ALLOWED:raise Halt('该点击无法可靠识别，不保存这次示范')
                        name=protect(at['name'])
                        start=(x,y,name,at['role'])
                if start and math.dist(start[:2],d.gui.GetCursorPos())>10:raise Halt('示范暂不记录拖动，请改用直接拖动指令')
                if prev and not down and start:
                    if len(self.steps)>=10:raise Halt('每个示范最多十步')
                    self.steps.append(['click',start[2],start[3]]);start=None
                prev=down
            if start:raise Halt('鼠标尚未松开，未保存')
        except Halt as e:self.error=str(e)
        except Exception:self.error='示范时窗口发生变化，请重新示范'
        finally:self.end.set()
class Lessons:
    def __init__(self,folder=None):
        self.store=taskbook.Book(folder)
        self.store.path=self.store.path.with_name('lessons.bin')
        self.demo=None
    def cancel(self):
        demo=self.demo;self.demo=None
        if demo:demo.end.set()
    def status(self):
        m=self.demo
        if not m:return ''
        if m.error:return '示范已停 · '+m.error
        return '● 示范中 · '+m.name+' · '+str(len(m.steps))+' 步 · 说“结束示范”或 F8 放弃'
    def save(self,j,name,scope,steps):
        if not 1<=len(steps)<=10:raise Halt('没有可保存的步骤')
        rows=self.store.read()
        if any(v['name']==name for v in rows):raise Halt('已有同名个人技能，请另取名字或先删除旧技能')
        j.check(False)
        self.store.write([dict(name=name,scope=scope,steps=steps)]+rows)
        return '已记住「'+name+'」：'+' → '.join(x[1] for x in steps)+'。说“执行技能'+name+'”就能调用。'
    def teach(self,j,name,raw):
        from actions import split
        name=title(name);items=split(raw);steps=[]
        for s in items:
            s=re.sub(r'^先','',s)
            if s in ('点击指定按钮','点击目标按钮','点击指定选项'):steps.append(['slot','指定按钮',''])
            elif re.fullmatch('等(?:待|到).+出现',s):steps.append(['wait',protect(s[2:-2]),''])
            elif s in SIMPLE or s in LAUNCH:steps.append(['simple',s,''])
            elif re.fullmatch(r'(?:点击|单击|点一下).+',s):
                steps.append(['click',protect(re.sub('^(点击|单击|点一下)','',s)),''])
            else:raise Halt('口述支持打开常用应用、点击具名控件、滚动和显示编号。请用“然后”分步')
        if sum(x[0]=='slot' for x in steps)>1:raise Halt('一个技能只支持一个可变按钮')
        if sum(x[1] in LAUNCH for x in steps)>3:raise Halt('每次最多切换三个应用')
        if not steps:raise Halt('请说具体步骤')
        scope=None if steps[0][1] in LAUNCH else window(j.hwnd)
        return self.save(j,name,scope,steps)
    def replay(self,engine,j,v,arg=None):
        j.lesson=True
        scope=v['scope'];steps=v['steps']
        variable=any(x[0]=='slot' for x in steps)
        if variable and not arg:raise Halt('请说“执行技能'+v['name']+'，目标是”再加具体按钮名')
        if arg and not variable:raise Halt('这个技能没有可变按钮')
        if variable:steps=[['click',protect(arg),role] if op=='slot' else [op,name,role] for op,name,role in steps]
        if j.safe:j.confirm('使用个人技能「'+v['name']+'」：'+' → '.join(x[1] for x in steps))
        for i,(op,label,role) in enumerate(steps):
            j.check(False)
            engine.ui.status(j,'个人技能 · '+v['name'],f'{i+1}/{len(steps)}  {label}  ·  F8 停止')
            if op=='simple' and label in LAUNCH:
                if i:j.check()
                response=engine.step(j,label)
                if i==len(steps)-1:return response
                expect={'打开微信':('wechat.exe','weixin.exe'),'打开计算器':('calculatorapp.exe','calculator.exe')}.get(label,flows.LAUNCH.get(label[2:],()))
                for _ in range(40):
                    h=d.gui.GetForegroundWindow()
                    if flows.exe(h) in expect and d.usable(h):break
                    j.wait(.075,False)
                else:raise Halt('目标应用未进入前台，已停止')
                j.hwnd=h;scope=window(h);j.wait(.20);continue
            j.check()
            if window(j.hwnd)!=scope:raise Halt('窗口与示范时不一致，请选中原应用再试')
            if op=='wait':
                deadline=time.monotonic()+6
                while True:
                    try:unique(j,protect(label),role);break
                    except Missing:
                        if time.monotonic()>=deadline:raise Halt('等候超时，未找到「'+label+'」')
                        j.wait(.18)
                continue
            if op=='simple' and label in SIMPLE:engine.step(j,label)
            elif op=='click':
                protect(label)
                for retry in range(4):
                    try:target=unique(j,label,role);break
                    except Missing:
                        if retry==3:raise
                        j.wait(.16)
                def verify():
                    if window(j.hwnd)!=scope:raise Halt('应用发生变化')
                    obj=d.bridge.read('point %d %d'%(target['cx'],target['cy']),j)
                    if not obj or obj['secret'] or not obj['enabled'] or any(obj[k]!=target[k] for k in ('x','y','w','h','role','name')):raise Halt('按钮位置变化，已停止')
                d.click(j,target['cx'],target['cy'],verify)
            else:raise Halt('不支持的操作，已停止')
            j.wait(.20,False)
        return '已执行「'+v['name']+'」共 '+str(len(steps))+' 步。'
    def handle(self,engine,j,s):
        t=re.sub('[，,。！：: ]','',s)
        if self.demo:
            if t in ('放弃示范','取消示范','取消学习'):
                self.cancel();return '已放弃这次示范'
            if t not in ('结束示范','结束学习','示范结束','完成示范','记住示范'):raise Halt('示范中，请说“结束示范”保存，或按 F8 放弃')
            m=self.demo;m.end.set();m.worker.join(2);self.demo=None
            if m.worker.is_alive() or m.error:raise Halt(m.error or '示范尚未结束，未保存')
            return self.save(j,m.name,m.scope,m.steps)
        if t in ('开始示范','开始演示技能'):return '请在开始示范后加名字，例如“开始示范音频导航”。'
        if t.startswith(('开始示范','开始演示技能')):
            name=title(re.sub('^(开始示范|开始演示技能)(?:技能)?','',t))
            if any(x['name']==name for x in self.store.read()):raise Halt('已有同名技能，请另取名字')
            m=Demo(name,j.hwnd);self.demo=m;m.worker.start()
            if j.cancel.is_set():self.cancel();j.check(False)
            return '开始示范「'+name+'」。只记录当前窗口的普通单击，完成后说“结束示范”。'
        if t in ('结束示范','示范结束','结束学习'):raise Halt('当前没有示范')
        if t.startswith(('记住技能','记住一个技能','教你一个技能','记住新技能')):
            m=re.fullmatch(r'(?:记住(?:一个|新)?技能|教你一个技能)(?:名字叫|叫做|叫)?(.{2,16}?)(?:步骤是|先|就是|操作是|(?=打开|点击|显示编号|向上滚动|向下滚动))(.+)',t)
            if not m:return '例如“记住技能晨间准备，先打开记事本，然后显示编号”。也可以说“开始示范音频导航”。'
            return self.teach(j,m[1],m[2])
        if t in ('我的技能','个人技能','列出我的技能','查看我的技能','已学技能','查看个人技能','我教过你什么'):
            return '内置技能：宝石小镇 · 说“帮我玩宝石小镇一单”\n我的技能：'+('、'.join(x['name'] for x in self.store.read()) or '还没有。试试说“开始示范音频导航”。')
        # Make a demonstrated click a runtime parameter, never a command string.
        change=re.fullmatch(r'把技能(.+?)的第([一二三四五六七八九十0-9]{1,2})步(?:设为|改成)(?:变量|可变按钮|指定按钮)',t)
        if change:
            from actions import number
            rows=self.store.read();v=next((x for x in rows if x['name']==change[1]),None)
            i=number(change[2])-1
            if not v or not 0<=i<len(v['steps']) or v['steps'][i][0]!='click':raise Halt('只能设置已经学过的单击步骤')
            if any(x[0]=='slot' for x in v['steps']):raise Halt('这个技能已有一个可变按钮')
            v['steps'][i]=['slot','指定按钮',v['steps'][i][2]]
            j.check(False);self.store.write(rows)
            return '已设为可变按钮。执行时在技能名后加“目标是”加按钮名。'
        m=re.fullmatch('(执行技能|运行技能|使用我的技能|用我的技能|调用我的技能|查看我的技能|忘记技能|删除技能|执行个人技能)(.+)',t)
        if not m:return None
        rows=self.store.read()
        key,sep,arg=m[2].partition('目标是') if m[1] not in ('忘记技能','删除技能','查看我的技能') else (m[2],'','')
        v=next((v for v in rows if v['name']==key),None)
        if not v:raise Halt('找不到这个个人技能。可以说“查看我的技能”')
        if m[1] in ('忘记技能','删除技能'):
            j.confirm('删除个人技能「'+v['name']+'」？');j.check(False)
            self.store.write([x for x in rows if x!=v]);return '已删除这个技能'
        if m[1]=='查看我的技能':return v['name']+'：'+' → '.join(x[1] for x in v['steps'])
        return self.replay(engine,j,v,arg if sep else None)
