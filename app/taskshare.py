"""Explicit, single-task context handoff. Never replay the model's answer as a command."""
import hashlib,json,re,time,threading
from types import SimpleNamespace
_LOCK=threading.RLock()
import dshrelay,longrun,taskbook,taskhistory
from desktop import Halt

# No user strings are interpolated into the prompt. These phrases are also
# accepted without punctuation for speech-recognition transcripts.
_ACTIONS={'预览任务摘要':'preview','预览长任务摘要':'preview','查看任务摘要':'preview',
          '查看任务回执':'show','查看长任务回执':'show','清除任务回执':'drop','清除长任务回执':'drop'}
_INTENTS={
    '总结进度':'请简短总结当前进度和剩余事项',
    '总结一下进度':'请简短总结当前进度和剩余事项',
    '总结任务进度':'请简短总结当前进度和剩余事项',
    '总结当前进度':'请简短总结当前进度和剩余事项',
    '分析进度':'请指出目前进展和可能的阻塞点',
    '分析剩余步骤':'请简短概括剩余工作，未知步骤不得推测',
    '下一步怎么做':'请仅给出下一步建议',
    '给出下一步建议':'请仅给出下一步建议',
    '建议下一步':'请仅给出下一步建议',
    '检查风险':'请提示继续前需要核实的风险',
    '总结进度并给出下一步建议':'请简短总结进度并给出下一步建议',
}
_COARSE={'launch':'打开应用','wait':'等待界面目标','break':'暂停检查点','control':'定位或操作控件',
         'plan':'桌面规划','advice':'只读咨询','research':'公开资料检索','skill':'个人技能','simple':'窗口导航'}
_PUBLIC={x:x for x in ('打开浏览器','打开微信','打开记事本','打开资源管理器','打开演示网页','打开摘录文件夹',
                      '显示编号','隐藏编号','最大化窗口','还原窗口','滚到顶部','滚到底部','向上滚动','向下滚动')}
_RELAY=re.compile(r'^(?:交给|委托给|委派给)(?:dsh|迪艾斯艾奇|迪艾斯艾尺)[，,:：]*(?:请|帮我)?结合(?:长任务|长期任务|长程任务)[，,:：]*',re.I)
_BAD=('invalid','','')
def request(s):
    t=re.sub(r'\s+','',s).rstrip('。？！!?')
    t=re.sub(r'^(?:请帮我|帮我|请)','',t)
    for prefix,op in _ACTIONS.items():
        if t.startswith(prefix):
            return op,t[len(prefix):].lstrip('，,：:'),''
    m=_RELAY.match(t)
    if not m:return
    body=t[m.end():]
    pieces=re.split('[，,：:；;]',body,maxsplit=1)
    if len(pieces)==2:
        name,question=pieces
    else:
        question=next((q for q in sorted(_INTENTS,key=len,reverse=True) if body.endswith(q)),None)
        if not question:return _BAD
        name=body[:-len(question)]
    if not name or question not in _INTENTS:return _BAD
    return 'share',name,question

def _file(engine):return engine.book.path.with_name('taskshare.bin')
def _read(engine,j):
    if not j.remember:return list(getattr(engine,'tempReceipts',[]))
    rows=taskhistory.read_blob(_file(engine))
    for r in rows:
        if not isinstance(r,dict) or any(not isinstance(r.get(k),str) for k in ('name','uid','when','answer','progress')):
            raise Halt('任务回执格式异常，已保留原文件')
    return rows
def _write(engine,j,rows):
    if not j.remember:engine.tempReceipts=rows;return
    if rows:taskhistory.write_blob(_file(engine),rows)
    else:_file(engine).unlink(missing_ok=True)
def _pending(engine):
    if not hasattr(engine,'_taskshare_pending'):engine._taskshare_pending={}
    return engine._taskshare_pending
def invalidate(engine):
    # A transition between storage modes invalidates even a request that was
    # started before a quick disable/re-enable sequence.
    with _LOCK:_pending(engine).clear()
def clear(engine):
    with _LOCK:
        invalidate(engine)
        engine.tempReceipts=[]
        _file(engine).unlink(missing_ok=True)
def forget(engine,j,name):
    if not name:return False
    with _LOCK:
        mode=SimpleNamespace(remember=j.remember)
        _pending(engine).pop((mode.remember,name),None)
        rows=_read(engine,mode)
        keep=[row for row in rows if row['name']!=name]
        if len(keep)==len(rows):return False
        _write(engine,mode,keep)
        return True
def _uid(name,obj):
    # Longrun assigns a new uid for a new workflow, even with identical steps.
    # The pre-uid encoding is the same as longrun's on-read migration.
    return obj.get('uid') or hashlib.sha256(json.dumps([name,obj['steps']],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()[:32]
def _get(engine,j,name):
    obj=longrun.registry(engine,j).get(name)
    if obj is None:raise Halt('未找到这个命名长任务。请先说“列出长任务”')
    return obj
def _step(text):
    try:kind=longrun.classify(text)
    except Halt:raise Halt('这个任务包含敏感或不支持的步骤，不生成共享摘要') from None
    if kind not in _COARSE:raise Halt('无法安全归类任务步骤，不共享')
    return _PUBLIC.get(text,_COARSE[kind])
def _progress(obj):
    return f'{obj["next"]}/{len(obj["steps"])} 步'+(f'。前 {obj["next"]} 步已完成，只有第 {obj["next"]+1} 步待核实' if obj['pending'] else '')
def _summary(obj):
    # Never serialize context, raw commands, task names, file paths, skill
    # parameters, previous replies or UI content, even if allegedly safe.
    labels=[_step(x) for x in obj['steps']]
    i=obj['next']
    recent=' → '.join(labels[max(0,i-3):i]) if i else '无'
    following=labels[i] if i<len(labels) else '无，全部完成'
    caution=f'第 {i+1} 步可能已经生效，需先核实该步骤，不能直接重做。' if obj['pending'] else ''
    return f'已完成 {_progress(obj)}。近期步骤：{recent}。下一步：{following}。'+caution

def run(engine,j,req):
    op,name,question=req
    j.chat=True
    if op not in ('share','preview','show','drop') or (op=='share' and question not in _INTENTS):
        raise Halt('可说“交给DSH，结合长任务晨间，总结进度”或“下一步怎么做”。未发送任何内容')
    if not name:raise Halt('请提供长任务名称，例如“预览任务摘要晨间”')
    name=longrun.safe_name(name)

    mode=j.remember
    store=SimpleNamespace(remember=mode)
    key=(mode,name)
    def checked():
        j.check(False)
        if j.remember!=mode or getattr(getattr(engine,'ui',None),'remember',mode)!=mode:
            raise Halt('记忆设置已改变，未保存本次回执')
    checked()
    label=f'「{name}」'
    if op=='drop':
        with _LOCK:
            row=next((v for v in _read(engine,store) if v['name']==name),None)
            if row is None:
                if _pending(engine).pop(key,None):return label+'已取消这次本地回执，DSH 会话单独保留'
                return label+'没有本地回执'
        j.confirm('仅清除'+label+'的本地回执？保留任务进度和 DSH 会话。')
        with _LOCK:
            checked()
            if row not in _read(engine,store):raise Halt('刚才的回执已更新，请重新核对')
            forget(engine,store,name)
        return '已清除'+label+'的本地回执，未删除 DSH 会话'
    with _LOCK:
        checked()
        obj=_get(engine,store,name);uid=_uid(name,obj)
        if op=='show':
            row=next((r for r in _read(engine,store) if r['uid']==uid and r['name']==name),None)
            if not row:return label+'尚无本地回执'
            head='历史回执 · 任务进度已变化' if row['progress']!=_progress(obj) else '最近回执'
            return f'{label}{head} · {row["when"]} · 当时 {row["progress"]}\n{row["answer"]}'
        summary=_summary(obj)
        if op=='preview':
            return label+'共享预览，尚未发送\n'+summary+'\n仅共享概括进度，不含任务名和原始内容。DSH 会单独保留会话。'
        _read(engine,store) # Check local storage before opening a DSH session.
        token=object()
        _pending(engine)[key]=token
    # Do not hold the storage lock while waiting for Basalt or a confirmation.
    try:
        checked()
        prompt='仅根据以下匿名长任务状态作答，不猜测具体内容，不执行操作。严格区分已完成和待核实的步骤编号，不能要求复查已完成的步骤。'+_INTENTS[question]+'。\n'+summary
        answer=dshrelay.run(engine,j,prompt)
        with _LOCK:
            checked()
            if _pending(engine).get(key) is not token:raise Halt('该回执请求已失效，不再写回')
            current=_get(engine,store,name)
            if _uid(name,current)!=uid or _progress(current)!=_progress(obj) or current['steps']!=obj['steps']:
                raise Halt('任务已变化，未将旧回答写入新进度')
            if not isinstance(answer,str) or not answer.strip():raise Halt('DSH 未返回可用回执')
            row=dict(name=name,uid=uid,when=time.strftime('%Y-%m-%d %H:%M'),progress=_progress(obj),answer=answer.strip()[:850])
            rows=[item for item in _read(engine,store) if item['name']!=name]
            checked();_write(engine,store,[row]+rows)
            return label+(' · 本机加密回执' if mode else ' · 回执仅在本次运行保留')+' · DSH 会话独立保留\n'+row['answer']
    finally:
        with _LOCK:
            if _pending(engine).get(key) is token:_pending(engine).pop(key,None)
