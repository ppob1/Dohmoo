"""User-directed, resumable multi-stage workflows. Never execute model-generated command strings."""
import re,time,json,os,hashlib,copy,tempfile,uuid
import recovery
import win32crypt
import desktop as d,flows,deskplan,research,decide,taskbook
from desktop import Halt
BEGIN=re.compile(r'^(?:请|帮我|请帮我)?(?:开始|新建|执行|安排)?(?:长任务|长程任务|长期任务)[ ，,：:]*')
CONTINUE=('继续长任务','恢复长任务','继续长程任务','继续长期任务','续做长任务')
CHECK=('长任务进度','查看长任务','查看长任务进度','长程任务进度','长期任务进度')
PAUSE=('暂停长任务','暂停长程任务','暂停长期任务')
RESOLVE=('本步已完成继续长任务','这一步已完成继续长任务','重试当前步骤','重试长任务当前步骤')
DROP=('放弃长任务','结束长任务')
COMMANDS=tuple(sorted(CONTINUE+CHECK+PAUSE+RESOLVE+DROP,key=len,reverse=True))
LIST=re.compile(r'^(?:列出长任务|长任务列表|查看长任务列表)(?:第?([一二三四五六七八九十两零〇\d]{1,7})页)?$')
def intent(s):
    t=taskbook.clean(s)
    return bool(BEGIN.match(s) or t.startswith(COMMANDS) or LIST.fullmatch(t))

def safe_name(text):
    n=text.strip(' ：:「」“”').casefold()
    if (not re.fullmatch(r'[A-Za-z0-9一-龥]{2,20}',n) or not taskbook.eligible(n)
            or re.search('不要|不用|不想|不必|暂停|取消|别|然后|接着|之后|重试|放弃|清空|继续|开始|^默认$|^列表$|^进度',n)):
        raise Halt('请用 2 到 20 个汉字、字母或数字取一个不含指令或隐私信息的任务名')
    return n

def parse(s):
    t=taskbook.clean(s)
    page=LIST.fullmatch(t)
    if page:
        from actions import number
        try:index=number(page[1]) if page[1] else 1
        except ValueError:raise Halt('页码无效')
        return 'list','',index
    for cmd in COMMANDS:
        if t.startswith(cmd):
            tail=t[len(cmd):]
            return cmd,safe_name(tail) if tail not in ('','默认') else '',None
    m=BEGIN.match(s)
    if not m:raise Halt('未识别长任务口令')
    body=s[m.end():].strip()
    # A comma *after* a name denotes a named workflow. A leading separator
    # preserves old anonymous commands, even when the first step is a phrase.
    if not m[0].rstrip().endswith(('，',',','：',':')):
        named=re.fullmatch(r'(?:名叫|名字叫|叫做|名为)?([^，,：:；;]+)[，,：:]\s*(.+)',body,re.S)
        # With an explicit creation verb, the separator can disambiguate a
        # name beginning with an action, e.g. 搜索资料. A following conjunction
        # still separates steps of an anonymous workflow.
        if named and '新建' in m[0] and not re.match(r'^(?:然后|接着|之后|接下来|最后|再)',named[2]):
            return 'new',safe_name(named[1]),split(named[2])
        if not named and '新建' in m[0]:
            named=re.fullmatch(r'([一-龥A-Za-z0-9]{2,20}?)(先?打开(?:微信|浏览器|记事本|资源管理器|演示网页|摘录文件夹).*)',body,re.S)
        if named and not re.match(r'^(?:先)?(?:点击|单击|打开|点开|等待|等候|等到|等我|在当前|在这个|在整个|自主操作|查一下|查找资料|上网搜索|搜索|联网|执行技能|暂停|显示|隐藏|最大化|还原|滚到|向上|向下|指出|用|参考|交给|悬停)',body):
            return 'new',safe_name(named[1]),split(named[2])
    return 'new','',split(body)
def split(s):
    return [re.sub(r'^先','',x.strip(' ，,。')) for x in re.split(r'(?:然后再?|接着|之后再?|接下来|最后|再(?=点击|打开|等待|切换|显示)|[;；\n])',s) if x.strip(' ，,。')]
def classify(s):
    if s in ('暂停','暂停一下','等我','等我确认','等我回来'):return 'break'
    if re.fullmatch('执行技能[一-龥a-zA-Z0-9]{2,40}',s) and taskbook.eligible(s[2:]):return 'skill'
    if not taskbook.eligible(s):raise Halt('长任务不保存敏感或危险指令。请把该步单独处理')
    if s in ('打开微信','打开记事本','打开浏览器','打开资源管理器','打开演示网页','打开摘录文件夹'):return 'launch'
    if re.fullmatch(r'等(?:候|待|到).{1,46}出现',s) and not decide.risky(s[2:-2]):return 'wait'
    if s.startswith(('用','参考','交给DSH','交给 DSH')):
        import dshskills
        r=dshskills.request(s)
        if r and r[0] in ('use','relay'):return 'advice'
    if deskplan.matches(s) and not re.search('输入|复制|粘贴|双击|拖动|保存|授权|切换开关|回车|勾选|启用|禁用|编号|发送|别点|不要',s):return 'plan'
    if re.match('^(上网搜索|联网搜索|搜索|查一下|查找资料)',s) and research.intent(s):return 'research'
    if s in ('显示编号','隐藏编号','最大化窗口','还原窗口','滚到顶部','滚到底部','向上滚动','向下滚动'):return 'simple'
    if re.fullmatch(r'(?:点击|单击|点开|悬停在|指出).{1,40}',s) and not re.search(r'号$|数字键|不要|取消|第\d|点击\d+$',s) and not decide.risky(s):return 'control'
    raise Halt('请拆分或改写这一步：'+s[:35]+'。支持应用启动、具名点击、等待、窗口规划、技能及公开搜索')
def filename(engine):
    return engine.book.path.with_name('longrun.bin')
def validate(obj,name=''):
    if not (isinstance(obj,dict) and obj.get('version')==1 and isinstance(obj.get('steps'),list)
            and obj['steps'] and all(isinstance(step,str) and step for step in obj['steps'])
            and type(obj.get('next')) is int and 0<=obj['next']<=len(obj['steps'])
            and type(obj.get('pending')) is bool and (not obj['pending'] or obj['next']<len(obj['steps']))
            and 'context' in obj):
        raise ValueError('invalid workflow')
    if 'uid' not in obj:
        # Old v1/v2 data stays read-only until the next normal checkpoint.
        legacy=json.dumps([name,obj['steps']],ensure_ascii=False,separators=(',',':')).encode()
        obj['uid']=hashlib.sha256(legacy).hexdigest()[:32]
    if not isinstance(obj['uid'],str) or not re.fullmatch('[0-9a-f]{32}',obj['uid']):
        raise ValueError('invalid task identifier')
    return obj

def registry(engine,j):
    # All requests execute under Engine.lock. Return independent copies to
    # prevent a failed mutation from modifying an in-memory checkpoint.
    try:
        if not j.remember:obj=copy.deepcopy(getattr(engine,'tempPlan',None))
        else:
            path=filename(engine)
            if not path.exists():return {}
            obj=json.loads(win32crypt.CryptUnprotectData(path.read_bytes(),None,None,None,1)[1])
        if obj is None and not j.remember:return {}
        if obj.get('version')==1:return {'':validate(obj)}
        if obj.get('version')!=2 or not isinstance(obj['tasks'],dict):raise ValueError
        for name,task in obj['tasks'].items():
            if name and safe_name(name)!=name:raise ValueError
            validate(task,name)
        return obj['tasks']
    except Exception as ex:raise Halt('长任务进度无法解密或格式异常，不自动重放') from ex

def read(engine,j,name=''):
    return registry(engine,j).get(name)

def save(engine,j,obj,name=''):
    if getattr(j,'storage_mode',j.remember)!=j.remember:raise Halt('记忆开关已改变，长任务暂停。请核对已执行步骤')
    if name:name=safe_name(name)
    tasks=registry(engine,j)
    old=tasks.get(name)
    if obj is None:tasks.pop(name,None)
    else:tasks[name]=validate(obj,name)
    def detach():
        if obj is None or (old and old['uid']!=obj['uid']):
            import taskshare
            taskshare.forget(engine,j,name)
    envelope=dict(version=2,tasks=tasks) if tasks else None
    if not j.remember:
        engine.tempPlan=copy.deepcopy(envelope);detach();return
    p=filename(engine)
    if not tasks:
        p.unlink(missing_ok=True);detach();return
    data=win32crypt.CryptProtectData(json.dumps(envelope,ensure_ascii=False).encode(),'Dohmoo long task',None,None,None,1)
    f=tempfile.NamedTemporaryFile(dir=p.parent,prefix='longrun-',suffix='.tmp',delete=False)
    try:
        with f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(f.name,p)
    finally:
        if os.path.exists(f.name):os.unlink(f.name)
    detach()

def clear(engine):
    import taskshare
    engine.tempPlan=None;filename(engine).unlink(missing_ok=True)
    taskshare.clear(engine)

def listing(tasks,index):
    if not tasks:return '没有已保存的长任务'
    pages=(len(tasks)+5)//6
    if not 1<=index<=pages:raise Halt(f'长任务列表共 {pages} 页')
    rows=[f'长任务共 {len(tasks)} 条 · 第 {index}/{pages} 页']
    for name,obj in list(tasks.items())[(index-1)*6:index*6]:
        i=obj['next'];n=len(obj['steps'])
        state='待核实' if obj['pending'] else '完成' if i==n else '待续'
        rows.append(f'「{name or "默认"}」{i}/{n} · {state}')
    if pages>index:rows.append(f'说“列出长任务第{index+1}页”翻页')
    return '\n'.join(rows)
def context(h):
    if not d.usable(h):return None
    app=flows.exe(h)
    if not app:return None
    title=d.caption(h)
    return [app,hashlib.sha256(title.encode()).hexdigest() if title.strip() else '']

def compatible(saved,current):
    # Legacy non-browser records only carry the app name, never auto-focus these.
    return bool(saved and current and (saved==current or
                (saved[1]=='' and saved[0]==current[0] and saved[0] not in flows.BROWSERS)))
def progress(obj,name=''):
    label='长任务'+('「'+name+'」' if name else '')
    if not obj:return '未找到'+label+'，请说“列出长任务”。' if name else '没有待续的长任务。可说“列出长任务”查看已命名流程。'
    i=obj['next'];n=len(obj['steps'])
    if i==n:return f'{label}已完成 {n}/{n} 步。'
    reminder=f'请先核实本步，再说“本步已完成，继续长任务{name}”或“重试当前步骤{name}”。' if obj['pending'] else f'说“继续长任务{name}”续做。'
    if obj['pending'] and obj.get('screen_proof'):reminder=f'说“继续长任务{name}”核对目标，无法核实时会保持暂停。'
    return f'{label}已完成 {i}/{n} 步。下一步「{obj["steps"][i][:50]}」。'+reminder
def perform(engine,j,kind,s):
    if kind in ('control','wait'):
        return recovery.target(engine,j,s,kind,j.stage_context,context,lambda:j.stage_pending)
    if kind in ('simple','launch'):
        if kind=='simple':deskplan.guard(j)
        return engine.step(j,s)
    if kind=='plan':
        j.attempted=set()
        return deskplan.run(engine,j,s)
    if kind=='skill':
        result=engine.lessons.handle(engine,j,s)
        if result is None:raise Halt('没有找到个人技能')
        return result
    if kind=='advice':
        import dshskills
        return dshskills.consult(engine,j,dshskills.request(s))
    if kind=='research':
        j.reuse=False;j.phase_t0=time.monotonic()
        if not engine.agent:engine.agent=research.Agent(engine.ui)
        return engine.agent.run(j,s)
    raise Halt('无法识别这一步')
def run(engine,j,s):
    j.long=True;j.chat=True
    j.storage_mode=j.remember
    t,name,steps=parse(s)
    if t=='list':return listing(registry(engine,j),steps)
    obj=read(engine,j,name)
    label='长任务'+('「'+name+'」' if name else '')
    j.long_name=name;j.long_uid=obj.get('uid') if obj else None
    if t in CHECK+PAUSE:return progress(obj,name)
    if t in DROP:
        if not obj:return progress(None,name)
        j.confirm('放弃'+label+'进度？已完成的操作不会撤回。')
        j.check(False);save(engine,j,None,name)
        return '已放弃'+label
    if t in CONTINUE+RESOLVE:
        if not obj or obj['next']==len(obj['steps']):return progress(obj,name)
        if obj['pending']:
            if t not in RESOLVE:
                if classify(obj['steps'][obj['next']])!='plan' or not recovery.prove(j,obj,context):raise Halt(progress(obj,name))
                t='本步已完成继续长任务'
                j.proven_step=obj['next']+1
                engine.ui.status(j,'已核实上一步','目标连续三次可见，跳过重复点击')
            j.check(False)
            # Do not clear an uncertain click against a different foreground window.
            prior=classify(obj['steps'][obj['next']])
            if prior in ('control','simple','plan','wait') and not compatible(obj['context'],context(j.hwnd)):
                raise Halt('请先选回该任务的原应用和页面，再核实这个步骤')
            if prior in ('control','simple','plan','wait'):recovery.require_unique(j,obj['context'],context)
            if t.startswith(('本步','这一步')):
                obj['next']+=1;obj['context']=context(j.hwnd)
            obj.pop('screen_proof',None)
            obj['pending']=False;save(engine,j,obj,name)
        elif t in RESOLVE:raise Halt(f'没有待核实步骤，请说“继续长任务{name}”')
    else:
        if not steps:raise Halt('例：新建长任务晨间，打开浏览器然后暂停一下然后显示编号')
        if obj and obj['next']<len(obj['steps']):raise Halt('已有待续长任务，请先继续或放弃。'+progress(obj,name))
        for text in steps:classify(text)
        obj=dict(version=1,uid=uuid.uuid4().hex,steps=steps,next=0,context=context(j.hwnd),pending=False)
        j.long_uid=obj['uid']
        j.check(False);save(engine,j,obj,name)
    replies=[];count=len(obj['steps'])
    resume_once=t in CONTINUE
    while obj['next']<count:
        j.check(False)
        if j.remember!=j.storage_mode:raise Halt('记忆开关已改变，请核对原来的任务进度')
        i=obj['next'];step=obj['steps'][i];kind=classify(step)
        j.stage=i+1;j.total=count;j.phase_t0=time.monotonic()
        engine.ui.status(j,f'{label} · {i+1}/{count}',step[:75]+'  ·  F8 暂停')
        j.check(False)
        if kind in ('control','wait','simple','plan'):
            if not compatible(obj['context'],context(j.hwnd)):
                if not (resume_once and recovery.resume(engine,j,obj['context'],context)):
                    raise Halt(f'请选回刚才的应用和页面，再说“继续长任务{name}”')
            elif resume_once:recovery.require_unique(j,obj['context'],context)
            j.check()
        resume_once=False
        j.stage_context=context(j.hwnd);j.stage_pending=False
        j.nav_proof=None
        def pending():
            if obj['pending'] and 'screen_proof' in obj:
                obj.pop('screen_proof')
                save(engine,j,obj,name)
            if not obj['pending']:
                if kind=='plan' and j.nav_proof:obj['screen_proof']=j.nav_proof
                if kind=='control':recovery.guard(j,j.stage_context,context)
                j.stage_pending=True
                obj['pending']=True;save(engine,j,obj,name)
                if kind=='control':recovery.guard(j,j.stage_context,context)
        j.before_effect=pending
        try:
            if kind=='break':answer='暂停'
            else:
                if kind in ('launch','skill') or (kind=='research' and research.saving(step)):pending()
                answer=perform(engine,j,kind,step)
            if kind in ('research','advice'):replies.append(answer[:320])
            if kind=='control':recovery.settle(j,answer,j.stage_context,context,obj['steps'][i+1] if i+1<count else '')
            elif kind in ('launch','simple','skill','plan'):
                j.wait(.09,kind!='skill')
            if kind not in ('advice','break'):
                obj['context']=context(j.hwnd)
            obj.pop('screen_proof',None)
            obj.update(next=i+1,pending=False)
            save(engine,j,obj,name)
            if kind=='break':return progress(obj,name)
        except Halt as ex:
            # A delayed completion may arrive after a UI observation timeout.
            # Never resume after takeover, safety denial, ambiguous input or cancellation.
            recoverable=str(ex).startswith(('未看到目标控件「','界面持续变化，已停止。','本阶段已到 ','两次重新观察后仍不可靠，未再尝试。控件在执行前'))
            if kind=='plan' and recoverable and obj['pending'] and obj.get('screen_proof') and not j.voice_hold:
                engine.ui.status(j,'复核迟到的页面结果','仅观察，不重发点击')
                j.wait(.22)
                if recovery.prove(j,obj,context) and not j.voice_hold:
                    j.check()
                    obj.pop('screen_proof',None)
                    obj.update(next=i+1,pending=False,context=context(j.hwnd))
                    save(engine,j,obj,name)
                    j.proven_step=i+1
                    engine.ui.status(j,'已自行恢复','三次核验通过，没有重复点击')
                    continue
            raise Halt(str(ex)+'。'+progress(obj,name)) from ex
        finally:
            j.before_effect=None;j.research=False;j.planned=False
    return progress(obj,name)+('\n'+'\n'.join(replies[-2:]) if replies else '')
