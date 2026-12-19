"""Bounded re-observation for long tasks. No new command generation or blind input retries."""
import re,time
import desktop as d,deskplan,flows,decide
from desktop import Halt

# Only failures known to precede mouse-down are retryable. A pending effect,
# interrupted focus, pointer takeover, strict confirmation or new identity wins.
MOVEMENT=('控件已变化，取消点击','无法再次确认控件，取消点击','窗口位置已变，取消点击',
          '画面已变化，请重新显示编号','目标移动或被遮挡，请移开遮挡窗口')
def guard(j,expected,observe):
    deskplan.guard(j)
    if not expected or observe(j.hwnd)!=expected:
        raise Halt('标题或应用已变化，请切回原页面')

def require_unique(j,expected,observe):
    """Being foreground is insufficient if two windows have the same identity."""
    if not expected or not re.fullmatch('[0-9a-f]{64}',expected[1] or ''):return
    j.check()
    hits=[h for h,_ in d.windows() if observe(h)==expected]
    j.check()
    if hits!=[j.hwnd] or observe(j.hwnd)!=expected:raise Halt('无法唯一识别原窗口，请检查是否有同标题的窗口')

def resume(engine,j,expected,observe):
    """The only focus switch, once on an explicit user resume of a clean checkpoint."""
    if not expected or not re.fullmatch('[a-f0-9]{64}',expected[1] or ''):return False
    j.check(False)
    prior=j.hwnd
    if not prior or d.gui.GetForegroundWindow()!=prior or not d.usable(prior):return False
    if flows.exe(prior) in deskplan.BLOCKED:return False
    focus=d.bridge.read('focus',j,.45)
    if focus and focus.get('secret'):raise Halt('密码框处于焦点，不切换窗口')
    hits=[h for h,_ in d.windows() if observe(h)==expected]
    if len(hits)!=1:return False
    h=hits[0]
    if h==prior or not d.usable(h) or expected[0] in deskplan.BLOCKED or not d.caption(h).strip():return False
    if observe(h)!=expected:return False
    j.check()
    flows.activate(j,h,prior)
    j.wait(.06,False)
    if d.gui.GetForegroundWindow()!=h:return False
    j.hwnd=h
    guard(j,expected,observe)
    require_unique(j,expected,observe)
    j.reattached=True
    engine.ui.status(j,'已找回原窗口','已重新核对应用和窗口标题')
    return True

def target(engine,j,step,kind,expected,observe,pending):
    """Wait for an exact or uniquely resolved UIA target, then re-check before use."""
    goal=step[2:-2] if kind=='wait' else re.sub('^(点击|单击|点开|悬停在|指出)','',step)
    start=time.monotonic();deadline=start+(45 if kind=='wait' else 6)
    stale=misses=0;identity=None
    while True:
        guard(j,expected,observe)
        rows=d.bridge.controls(j)
        guard(j,expected,observe)
        hits=decide.pick(rows,goal)
        if len(hits)>1:raise Halt('有多个同名控件，未点击')
        if not hits:
            remaining=deadline-time.monotonic()
            if remaining<=0:raise Halt('等待超时，未找到「'+goal+'」。界面就绪后可继续')
            misses+=1
            if misses in (2,6,12):
                engine.ui.status(j,'等待界面就绪',f'重新查找「{goal}」 · F8 暂停')
            j.wait(min(remaining,.09*min(misses,4)))
            continue
        item=hits[0]
        if decide.risky(item['name'],item['role']) or item.get('secret') or not item.get('enabled',True):
            raise Halt('此目标需要单独处理')
        current=item['name'],item['role']
        if identity and current!=identity:raise Halt('目标名称或类型已改变，不自动替换')
        identity=current
        if kind=='wait':return '已出现'
        if step.startswith('指出'):
            engine.ui.mark(j,[item],3);return '已指出'
        j.long_target=current
        engine.saved=(j.hwnd,d.rect(j.hwnd),[item],time.monotonic())
        try:
            answer=engine.step(j,'悬停在一号' if step.startswith('悬停在') else '点击一号',fresh=item)
            if misses or stale:j.relocated=getattr(j,'relocated',0)+1
            return answer
        except Halt as ex:
            engine.saved=None
            if pending() or str(ex) not in MOVEMENT or j.safe or stale>=2 or time.monotonic()>=deadline:raise
            guard(j,expected,observe)
            stale+=1
            engine.ui.status(j,'目标移动，重新定位',f'未按下鼠标 · 第 {stale}/2 次')
            j.wait(.115*stale)
        finally:
            # No stale numbered overlay may escape a failed operation.
            engine.saved=None

def settle(j,answer,before,observe,next_step=''):
    """Observe a delayed UI transition. Never send another input here."""
    browser=flows.exe(j.hwnd) in flows.BROWSERS
    j.wait(.125 if browser else .022)
    verify='未检测到变化' in answer
    prior=observe(j.hwnd)
    expected=getattr(j,'long_target',None)
    if not verify and not browser:return
    # Some sites paint the next button and set the new caption asynchronously.
    # Only a click can start this short transition window. No automatic re-click.
    probe=re.fullmatch(r'(?:点击|单击|点开|悬停在|指出)(.{1,40})',next_step) if browser and '点击' in answer else None
    deadline=time.monotonic()+(2.2 if verify or probe else .85)
    while True:
        deskplan.guard(j)
        if verify:
            f=d.bridge.read('focus',j,.35)
            if f and f.get('secret'):raise Halt('焦点在敏感控件，无法核对结果')
            if f and f.get('focus') and (f.get('name'),f.get('role'))==expected:
                verify=False
                if not browser:return
        if time.monotonic()>=deadline:
            raise Halt('已点击，但没有核实结果。没有重复点击')
        j.wait(.085)
        current=observe(j.hwnd)
        if current and current==prior:
            if probe:
                scan=decide.pick(d.bridge.controls(j),probe[1])
                j.check()
                if not scan and time.monotonic()<deadline-.35:
                    j.wait(.09);continue
                probe=None
                if observe(j.hwnd)!=current:
                    prior=current;continue
            if not verify:return
            if browser and current!=before and d.caption(j.hwnd).strip():return
        prior=current


def evidence(j,goal,item,op,rows):
    """Only a single navigation mouse-down with a previously absent label can qualify."""
    end=deskplan.end_label(goal)
    if not end or op!='click' or not item:return
    if not re.match(r'^(?:请|帮我)?在(?:当前窗口|这个窗口|这个界面|这个页面)(?:查看|查找|找到|找出|看看|定位)',goal):return
    if re.search('输入|编辑|更改|新建|清空|保存|发送|确认|选择|点击|切换|启用|下载|创建|修改|自动填写|关闭|执行|设置为',goal):return
    if item['role'] not in ('Button','MenuItem','TabItem','TreeItem','Hyperlink'):return
    if decide.risky(item['name']) or decide.risky(end):return
    if any(decide.clean(r['name'])==decide.clean(end) for r in rows):return
    if not (item['role'] in ('TabItem','TreeItem') or (len(item['name'])>=2 and item['name'] in goal)):return
    return [end,j.hwnd,d.pid(j.hwnd),time.time()]

def prove(j,obj,context):
    stamp=obj.get('screen_proof')
    if not isinstance(stamp,list) or len(stamp)!=4:return False
    end,h,pid,when=stamp
    if not isinstance(when,(int,float)) or not 0<=time.time()-when<1800:return False
    if (h,pid)!=(j.hwnd,d.pid(j.hwnd)) or end!=deskplan.end_label(obj['steps'][obj['next']]):return False
    guard(j,obj['context'],context)
    require_unique(j,obj['context'],context)
    first=None
    for i in range(3):
        if i:j.wait(.12)
        guard(j,obj['context'],context)
        f=d.bridge.read('focus',j,.55)
        if not f or f.get('secret') is not False:return False
        matches=[(r['role'],r['cx'],r['cy']) for r in d.bridge.controls(j) if decide.clean(r['name'])==decide.clean(end)]
        if len(matches)!=1 or first and first!=matches:return False
        first=matches
    guard(j,obj['context'],context)
    return True

