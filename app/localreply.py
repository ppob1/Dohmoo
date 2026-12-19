"""One-way DSH context. This path never submits a prompt or changes permissions."""
import json,re,time
import dshsession,samechat,deskrelay,talk,dshroute,brain
from desktop import Halt

def clean(text):
    from frontdesk import _PRIVATE
    return bool(text and not _PRIVATE.search(text) and not dshroute._PRIVATE.search(text.casefold()))

def pairs(events):
    result=[];start=None
    for i,e in enumerate(events):
        if e['type']=='turn/start':start=i
        if e['type']!='turn/end' or start is None:continue
        try:req,answer=deskrelay.last(events[start:i+1])
        except Halt:continue
        q=samechat.plain(req['data']['content'])
        if q.startswith('【哆沐委派】'):
            try:q=json.loads(q[q.index('{'):])['用户问题']
            except (ValueError,KeyError,TypeError):continue
        if isinstance(q,str) and clean(q) and clean(answer):
            result.append((q[:340],answer[:850]))
    return result[-4:]

def source(sid):
    if not sid:return None,[]
    snapshot=samechat.state(sid)
    v=samechat.rpc('projections',sessionId=sid)['values']
    sel=(v.get('modelSelection') or {}).get('next') or {}
    if sel.get('provider')!='basalt-qwen4-abl' or sel.get('model')!=brain.ID:
        raise Halt('绑定会话模型已变化，暂不引用。')
    events=samechat.events(sid,32)
    if samechat.state(sid)['cursor']!=snapshot['cursor']:raise Halt('网页正在更新，稍后可再问。')
    return snapshot['cursor'],pairs(events)

def respond(engine,j,text):
    sid=dshsession.current(not j.remember)
    engine.ui.status(j,'本机 Basalt · 只读参考','不回写 DSH，可随时插话')
    try:
        cursor,web=source(sid)
    except Halt as exc:
        if getattr(j,'expected_session',None) or re.search('刚才|上条|上一|网页|前面|继续|dsh|深度助手',text,re.I):raise
        cursor,web=None,[]
        j.context_warning=str(exc)
    j.check(False)
    if sid!=dshsession.current(not j.remember):raise Halt('会话已切换，请再说一次。')
    key=(sid,cursor)
    j.dsh_session_id=sid if cursor is not None else ''
    j.local_reply=True
    j.context_key=key
    j.web_context=web
    j.local_history=getattr(engine,'local_turns',[]) if getattr(engine,'local_key',None)==key else []
    if getattr(j,'expected_session',None) and (sid!=j.expected_session or cursor!=j.expected_cursor):
        raise Halt('会话已有新消息，未保存。')
    if not web and not j.local_history and not getattr(j,'extract',None) and re.search('网页|上条回答|上一条回答|刚才.*(?:代号|说的)|继续上次',text):
        raise Halt('没有可安全引用的最近问答，请先在 DSH 查看。')
    try:answer=talk.chat(engine,j,text)
    finally:j.web_context=[]
    j.check(False)
    engine.latest_local=None
    if clean(text) and clean(answer) and not getattr(j,'shared_memory_used',False):
        engine.local_key=key
        engine.local_turns=(j.local_history+[(text[:350],answer[:900])])[-5:]
        engine.latest_local=(key,answer,time.monotonic())
    return answer

def latest(engine,j,explicit=False):
    entry=getattr(engine,'latest_local',None)
    if not explicit and entry and time.monotonic()-entry[2]<900:
        sid=dshsession.current(not j.remember)
        key=(sid,samechat.state(sid)['cursor'] if sid else None)
        if key==entry[0]:
            j.dsh_session_id=sid;j.dsh_shared=True;j.local_reply=True
            j.read_cursor=key[1]
            return entry[1]
    return deskrelay.visible(j)

