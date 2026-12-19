"""Read completed user/model pairs only. Desktop actions require a direct local intent."""
import re
import dshsession,samechat,brain
from desktop import Halt

def last(items):
    start=max((i for i,e in enumerate(items) if e['type']=='turn/start'),default=-1)
    if start<0:raise Halt('没有完整的会话轮次。')
    turn=items[start]['data']['turn']
    request=None;answer='';tools=False
    for e in items[start+1:]:
        data=e['data']
        if e['type']=='tool/call':tools=True
        if e['type']=='user/message' and data.get('source',{}).get('kind')=='user':
            if request or data.get('role')!='user':raise Halt('问题来源不唯一。')
            request=e
        if e['type']=='assistant/message' and data['turn']==turn:
            m=data['message'];src=m.get('source',{})
            answer=''
            if m['role']=='assistant' and src.get('kind')=='model' and src.get('model')==brain.ID and src.get('provider')=='basalt-qwen4-abl':
                answer=samechat.plain(m['content'])
        if e['type']=='turn/end' and data['turn']==turn and data['reason']['kind']=='completed' and request and answer:
            return dict(request,tools=tools),answer
    raise Halt('上一轮还没有完整的 Basalt 回答。')

def recent(j):
    sid=dshsession.current(not j.remember)
    if not sid:raise Halt('还没有关联 DSH 会话。')
    before=samechat.state(sid)
    if before['running'] or before['pendingInput'] or before['queue']:raise Halt('网页正在处理，请等这一轮结束。')
    j.read_cursor=before['cursor']
    pair=last(samechat.events(sid,20))
    if samechat.state(sid)!=before or sid!=dshsession.current(not j.remember):raise Halt('会话发生变化，请再试一次。')
    j.check(False)
    j.dsh_session_id=sid;j.dsh_shared=True
    return pair

def visible(j,pair=None):
    from frontdesk import _PRIVATE
    import dshroute
    answer=(pair or recent(j))[1].replace('\r\n','\n')
    if _PRIVATE.search(answer) or dshroute._PRIVATE.search(answer.casefold()):raise Halt('回答可能有敏感内容，请在原会话里查看。')
    return answer

def handle(engine,j,t):
    import localreply
    local=getattr(engine.ui,'localReply',False) is True
    def previous():
        return localreply.latest(engine,j,'dsh' in t or '深度助手' in t) if local else visible(j)
    if re.fullmatch(r'(?:执行|接手)(?:刚才|上条|上一条)?的?(?:dsh|网页|深度助手)?的?桌面(?:指令|请求)',t):
        return take(engine,j)
    if re.fullmatch(r'(?:请|帮我)?(?:读一下|读出|念一下|念出|朗读|复述)(?:刚才|上一条|上条|最新|刚刚)?(?:的)?(?:dsh|深度助手)?的?(?:回答|回复|答案)',t):
        j.chat=True
        return previous()

    edit=re.fullmatch(r'(?:请|帮我|请帮我)?(?:把|将)?(?:刚才|上一条|上条|最新|刚刚|上轮)?的?(?:dsh|深度助手)?的?(?:回答|回复|答案|回答内容)(整理成[一二两三四五六七八九十\d]+[点条句]|精简|总结|翻译成(?:中文|英文)|改成表格|整理成清单)(?:后|然后|再|并)?(?:保存到|写入|写到|存到)记事本(?:里)?(?:并保存)?((?:然后|并|再)?打开(?:所在)?文件夹)?',t)
    if edit:
        import flows,frontdesk
        if local:
            j.extract=previous()
            j.expected_session=j.dsh_session_id
            j.expected_cursor=j.read_cursor
            text=frontdesk.delegate(engine,j,'仅将待处理原文'+edit[1]+'，直接给正文。','followup')
            if not localreply.clean(text):raise Halt('结果可能含敏感内容，未保存。')
            if j.expected_session and samechat.state(j.expected_session)['cursor']!=j.expected_cursor:
                raise Halt('网页内容已变，未保存。')
            j.chat=False
            return flows.save_reply(j,text,bool(edit[2]),engine.ui)
        visible(j)
        starting=j.dsh_session_id
        j.expected_session=starting
        frontdesk.delegate(engine,j,'请将上一条回答'+edit[1]+'，只输出整理后的正文。','followup')
        j.check(bool(j.hwnd))
        pair=recent(j)
        text=visible(j,pair)
        if j.dsh_session_id!=starting or pair[0]['data']['source'].get('rpcId')!=j.live_id:
            raise Halt('会话已有新消息，未保存。')
        j.chat=False
        return flows.note(j,text,bool(edit[2]),engine.ui)
    save=re.fullmatch(r'(?:请|帮我|请帮我)?(?:把|将)?(?:刚才|上一条|上条|最新|刚刚|上轮)?的?(?:dsh|深度助手)?的?(?:回答|回复|答案|回答内容)(?:保存到|写入|写进|写到|存到|放到|保存进)(?:新)?记事本(?:里)?(?:并保存)?((?:然后|并|再)?打开(?:所在)?文件夹)?',t)
    if save:
        import flows
        engine.ui.status(j,'正在核对 DSH 最新回答','只写入空白新文档')
        text=previous()
        if local:return flows.save_reply(j,text,bool(save[1]),engine.ui)
        if len(text)>1800:raise Halt('回答超过 1800 字。请先让 DSH 精简，没有截断保存。')
        return flows.note(j,text,bool(save[1]),engine.ui)

def take(engine,j):
    # Triggered locally, only accept an exact, fresh, standalone desktop request.
    import time
    request=recent(j)[0]
    data=request['data']
    parts=data['content']
    msg=samechat.plain(parts)
    rid=data['source'].get('rpcId')
    m=re.fullmatch(r'仅记录[，, ]*不要调用工具[。 ]*哆沐[，, ]*桌面[：:]\s*(打开记事本|打开资源管理器|打开摘录文件夹|打开计算器|显示编号|显示网格)[。！]?',msg)
    if request.get('tools'):raise Halt('DSH 已调用过工具，未重复执行。')
    if len(parts)!=1 or not m or not rid:raise Halt('请在共享会话中单独输入「仅记录，不要调用工具。哆沐，桌面：打开记事本」等支持的动作。')
    if not 0<=time.time()-request['time']/1000<300:raise Halt('桌面请求超过五分钟，请重新指定。')
    if getattr(engine,'taken_id',None)==rid:raise Halt('这条指令已经接过了。')
    j.check(False)
    engine.taken_id=rid
    engine.ui.status(j,'接手桌面 · '+m[1],'按 F8 立即停止')
    return engine.step(j,m[1])
