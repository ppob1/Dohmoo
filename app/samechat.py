"""Single writer. DSH web owns the session, Pilot is a local client."""
import uuid,time,re
import brain,dshsession
from desktop import Halt,Cancelled
from liveapi import rpc,Offline

def state(sid):
    if not isinstance(sid,str) or not dshsession.ID.fullmatch(sid):raise Halt('会话编号不正确。')
    return rpc('state',sessionId=sid)
def ensure(sid):
    s=state(sid)
    if s['running'] or s['queue'] or s['pendingInput']:
        raise Halt('这条会话正在回答或等待处理，未插队。')
    p=rpc('projections',sessionId=sid)
    v=(p or {}).get('values',{})
    chosen=(v.get('modelSelection') or {}).get('next') or {}
    if chosen.get('model')!=brain.ID or chosen.get('provider')!='basalt-qwen4-abl':
        raise Halt('会话未选用本机 Basalt，未提交语音。')
    if (v.get('permissions') or {}).get('currentValue')!='read-only':
        raise Halt('语音连接需要只读会话，请在 DSH 中选择“仅可查看”。')
    if v.get('subagent') or v.get('goal') and v['goal'].get('status')=='active':
        raise Halt('该会话有独立目标，请选普通对话。')
    return s
def events(sid,limit=16):
    r=rpc('events',address=dict(kind='session',sessionId=sid),maxMessages=limit)
    return [item['event'] for item in r['records'] if item.get('type')=='event']
def plain(parts):
    return ''.join(p.get('text','') for p in parts if p.get('type')=='text').strip()
def decode(items,rid,skill=''):
    """Match a durable user input and its own completed turn. Never take the latest arbitrary answer."""
    found=False;answer='';turn=None;calls=set();loaded=False
    for e in items:
        k=e['type'];data=e['data']
        if k=='turn/start':turn=data['turn']
        if k=='user/message' and data.get('source',{}).get('kind')=='user':
            if found:raise Halt('这轮混入了另一条消息，请核对 DSH。')
            found=data['source'].get('rpcId')==rid
        if found and k=='tool/call':
            if not skill or data.get('name')!='skill' or data.get('skill')!=skill:raise Halt('DSH 调用了预期外的工具，请检查原会话。')
            calls.add(data['callId'])
        if found and k=='tool/result':
            if data.get('callId') not in calls or not data.get('ok'):raise Halt('DSH 技能调用未成功。')
            calls.remove(data['callId']);loaded=True
        if found and k=='assistant/message' and data['turn']==turn:
            answer=plain(data['message']['content'])
        if found and k=='turn/end':
            if data['turn']!=turn or data.get('reason',{}).get('kind')!='completed':
                raise Halt('该轮未正常完成，已保留原会话。')
            if skill and (not loaded or calls):raise Halt('未确认 DSH 已读取指定技能。')
            return answer
    return ''

_launcher=None
_interrupted={}
def ready(j,sid):
    global _launcher
    try:return ensure(sid)
    except Offline:pass
    import subprocess as sp
    j.check(False)
    if not _launcher or _launcher.poll() is not None:
        _launcher=sp.Popen([brain.PY,'-X','utf8',brain.CONTROL,'Basalt','--web-only','--no-open'],stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,creationflags=sp.CREATE_NO_WINDOW)
    deadline=time.monotonic()+72
    while _launcher.poll() is None:
        j.wait(.1,False)
        if time.monotonic()>deadline:raise Halt('DSH 仍在启动，本轮没有送出。')
    if _launcher.returncode:raise Halt('DSH 未能启动，保留原会话。')
    j.check(False)
    return ensure(sid)

def _send(j,sid,text):
    cut=_interrupted.pop(sid,0)
    if cut and time.monotonic()-cut<90:
        # A native cancellation may acknowledge before the abort event is journaled.
        deadline=time.monotonic()+.55
        while time.monotonic()<deadline:
            s=state(sid)
            if not s['running'] or s['queue'] or s['pendingInput']:break
            j.wait(.035,False)
    before=ready(j,sid)
    if cut and time.monotonic()-cut<90:
        ends=[e for e in events(sid,12) if e['type']=='turn/end']
        if ends and ends[-1]['data']['reason']['kind']=='aborted':
            text='【改口】上一条请求已作废，不得继续、补写或重复。仅回答下方的新问题。\n'+text+'\n只答新问题，不要补全已取消任务。'
    j.check(False)
    rid=str(uuid.uuid4())
    rec=rpc('prompt',requestId=rid,sessionId=sid,mode='queue',content=[dict(type='text',text=text)],clientTimeZone='Asia/Shanghai')
    if not rec.get('accepted'):raise Halt('DSH 未接收本轮，未重复提交。')
    j.live_id=rid
    next_check=time.monotonic()+.35
    until=time.monotonic()+75
    while time.monotonic()<until:
        j.check(False)
        value=rpc('wait',sessionId=sid,afterSeq=before['cursor'],timeoutMs=110,maxMessages=3)
        if value['reason']=='input-required':raise Halt('请在 DSH 处理这轮问题，哆沐不会自动批准。')
        if value['reason']=='idle' and value['state']['cursor']>before['cursor']:
            answer=decode(events(sid,24),rid,getattr(j,'expected_skill',''))
            if answer:
                j.check(False)
                return answer
        if value['state']['running'] and time.monotonic()>=next_check:
            next_check=time.monotonic()+.3
            # Stop extra tool loops, including the case where the web model treats speech as a command.
            try:decode(events(sid,24),rid,getattr(j,'expected_skill',''))
            except Halt:
                cancel_own(sid,rid)
                raise
        j.wait(.025,False)
    cancel_own(sid,rid)
    raise Halt('DSH 等待超时，请在原会话查看进度。')

def cancel_own(sid,rid):
    if not rid:return
    s=state(sid)
    for item in s['queue'] or []:
        if item.get('rpcId')==rid:
            rpc('updateQueue',sessionId=sid,itemId=item['id'],action={'kind':'remove'})
            return
    if not s['running'] or s['queue'] or s['pendingInput']:return
    for e in reversed(events(sid,40)):
        if e['type'] in ('turn/start','turn/end'):return
        if e['type']=='user/message' and e['data'].get('source',{}).get('kind')=='user':
            if e['data']['source'].get('rpcId')!=rid:return
            now=state(sid)
            if now['running'] and not now['queue'] and now['cursor']==s['cursor']:rpc('cancel',sessionId=sid)
            return

def submit(j,sid,text):
    j.live_id=''
    try:return _send(j,sid,text)
    except Cancelled:
        if j.live_id:_interrupted[sid]=time.monotonic()
        try:cancel_own(sid,j.live_id)
        except Exception:pass
        raise

TITLE='哆沐 · 语音与桌面'
def name_new(sid,ephemeral):
    if dshsession.current(ephemeral)!=sid:raise Halt('新建会话编号变化，未命名。')
    ensure(sid)
    reply=rpc('rename',sessionId=sid,title=TITLE)
    if reply.get('title')!=TITLE:raise Halt('DSH 未确认会话名称。')
