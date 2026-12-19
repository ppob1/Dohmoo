"""Foreground conversation bridge. Model answers are display data only."""
import json,re,time
import dshskills,taskbook
from desktop import Halt
from pilotstage import VERSION

_DSH=r'\s*(?:d\s*s\s*h|深度助手|迪艾斯艾(?:尺|奇)|迪埃斯埃(?:尺|奇))\s*'
_SCREEN=re.compile(r'当前(?:画面|屏幕|窗口|界面)|这个(?:屏幕|窗口|画面|界面)|看屏|读屏|屏幕上|当前这张图')
_PRIVATE=re.compile(r'密码|口令|验证码|密钥|私钥|银行卡|身份证|私聊|助记词|账号|地址簿|手机号码|微信聊天|[\w.+-]+@[\w.-]+|https?://\S*[?&]|(?:\d[\s-]?){10}|sk-[\w-]{12,}|(?:token|password|secret|api[-_ ]?key)\s*[:=]|bearer\s+\S+|(?:[A-Za-z]:\\|\\\\)\S+',re.I)
def normalized(s):
    return re.sub(r'[\s，。！？,!?]','',s).casefold()
def sid(remember):
    import dshsession
    return dshsession.current(ephemeral=not remember)

def local_context(engine,j,text):
    if VERSION<37 or not getattr(j,'remember',False):return ''
    import sharedmind
    return sharedmind.context(engine,j,text)

def controls(engine,j,s):
    """Commands scoped to the assistant's own conversation, not other DSH sessions."""
    t=normalized(s)
    import deskrelay,sheetview
    review=sheetview.handle(engine,j,s)
    if review is not None:return review
    receipt=deskrelay.handle(engine,j,t)
    if receipt is not None:return receipt
    local=re.fullmatch(r'(?:仅本地|本地回答|只在本地回答)[，,:：\s]*(.+)',s)
    if local:
        import talk
        j.chat=True
        return talk.chat(engine,j,local[1])
    if re.fullmatch(r'(?:新建|另开|开启新的|切换到新|重开)(?:一个)?'+_DSH+'(?:共享)?(?:会话|对话)',t):
        import dshsession
        if getattr(engine.ui,'localReply',False) is True:raise Halt('当前只读参考已绑定的 DSH 会话，不会另开或解除关联。')
        dshsession.reset()
        j.chat=True;j.dsh_reset=True
        engine.dsh_turn=0
        return '下次分析会新建 DSH 会话。原会话仍保留在 DSH。'
    if re.fullmatch(r'(?:(?:查询|查看|显示|我的|当前|看看)(?:当前)?)?'+_DSH+'(?:共享)?(?:会话|对话)(?:编号|状态|信息)?',t):
        current=sid(j.remember)
        j.chat=True
        if not current:return '还没有关联会话。可以说“交给 DSH，帮我拟个计划”。'
        j.dsh_session_id=current
        return '已关联哆沐的 DSH 会话，编号显示在下面。'
    if VERSION>=37:
        import sharedmind
        req=sharedmind.request(s)
        if req:
            j.chat=True
            return sharedmind.run(engine,j,req)
    return None

def _last_turn(engine):
    pairs=getattr(engine,'dialogue',[])
    if not pairs:raise Halt('还没有可交接的本地对话。')
    question,answer=pairs[-1]
    if not question or not answer or _PRIVATE.search(question+answer) or taskbook.private.search(question+answer):
        raise Halt('上一轮可能含敏感内容，未转交。')
    return json.dumps({'上轮本地提问':question[:320],'上轮本地回答':answer[:380]},ensure_ascii=False)

def _visible(engine,j,question):
    import workreview
    if re.search('整个桌面|所有屏幕|全部屏幕|全屏幕|所有窗口',question):
        raise Halt('共享分析仅支持当前窗口。要在本地查看所有屏幕，请说“查看整个桌面”。')
    j.check()
    engine.ui.status(j,'正在复核当前窗口','截图仅在本机处理')
    observation=workreview.review(engine,j,question,for_dsh=True)
    j.check()
    if not observation.strip() or _PRIVATE.search(observation):
        raise Halt('画面摘要为空或可能含有敏感信息，未转交 DSH。')
    return json.dumps({'当前窗口可见事实，须核对':observation[:480]},ensure_ascii=False)

def delegate(engine,j,text,kind,*,prior=False,isolated=False):
    import dshrelay
    j.chat=True
    if _PRIVATE.search(text):raise Halt('内容可能包含隐私或凭据，未转交 DSH。')
    if not text or len(text)>1500:raise Halt('请说明要分析的问题，限 1500 字。')
    if isolated and kind=='visual':raise Halt('独立文字会话不附带画面，请说“交给 DSH，分析当前窗口”。')
    file_request=bool(re.match(r'^(?:查看|阅读|读取|分析)文件',text))
    j.dsh_shared=not (isolated or file_request)
    j.dsh_web=True
    j.dsh_ephemeral=not j.remember
    j.dsh_kind=kind
    if kind=='followup' and not sid(j.remember) and not getattr(engine,'local_turns',[]):
        raise Halt('找不到可继续的哆沐会话，请先说明要分析的内容。')
    engine.ui.status(j,'DSH · '+{'visual':'看屏分析','followup':'继续上轮','analysis':'自动分析','explicit':'语音与文字委派'}[kind],
                     '本机回答 · 不回写网页' if getattr(engine.ui,'localReply',False) is True and j.dsh_shared else '本机只读 · DSH 保留会话文字 · 随时可打断')
    notes=[]
    if not file_request:
        if prior:notes.append(_last_turn(engine))
        if kind=='visual':
            notes.append(_visible(engine,j,text))
        if j.dsh_shared:
            fact=local_context(engine,j,text)
            if fact:notes.append(fact)
    j.dsh_context='\n'.join(notes)[:2350]
    j.check(False)
    try:
        if j.dsh_shared and getattr(engine.ui,'localReply',False) is True:
            import localreply
            result=localreply.respond(engine,j,text)
        else:result=dshrelay.run(engine,j,text)
    finally:j.dsh_context=''
    j.check(False)
    if j.dsh_shared:
        j.shared_turn=True
        engine.dsh_turn=time.monotonic()
    return result

def route(engine,j,s,req):
    if getattr(j,'amended',False) or getattr(j,'resumed',False):return None
    if req and req[0]=='list':return None
    if req and req[0]=='relay':
        text=req[1]
        single=re.match(r'^(?:单独分析|独立会话|新建独立会话)[，,:：\s]*',text)
        if single:text=text[single.end():]
        visual=bool(_SCREEN.search(text) and not re.search(r'不要|无需|不用|别看|不读|禁止|如何|怎么让',text))
        return delegate(engine,j,text,'visual' if visual else 'explicit',isolated=bool(single))
    continuation=re.fullmatch(r'(?:继续|接着|追问)'+_DSH+r'(?:会话|对话)?[，,:：\s]*(.+)',s,re.I)
    if continuation:
        body=continuation[1].strip('，,:： 。')
        if not body or body in ('会话','对话'):raise Halt('请说“继续 DSH”加上要追问的内容。')
        return delegate(engine,j,body,'visual' if _SCREEN.search(body) else 'followup')
    sync=re.fullmatch(r'(?:把|将)?(?:刚才|上轮|上一轮|上次)(?:的)?(?:回答|对话|聊天)(?:交给|同步到|转给)'+_DSH+r'[，,：:\s]*(.*)',s,re.I)
    if sync:return delegate(engine,j,sync[1] or '概括上轮对话并提炼要点','explicit',prior=True)
    if VERSION<38:return None
    import deskplan
    if not req and deskplan.matches(s):return None
    import dshroute
    auto=getattr(engine.ui,'autoDSH',True)
    active=bool((auto or getattr(engine.ui,'chatDSH',False) is True) and getattr(engine,'dsh_turn',0) and time.monotonic()-engine.dsh_turn<300)
    raw=getattr(j,'original',s)
    mode=dshroute.decide(raw,active)
    if not mode and not req and getattr(engine.ui,'chatDSH',False) is True and dshroute.dialogue(raw):
        import apps
        if not apps.mic_question(normalized(s)):return delegate(engine,j,raw,'explicit')
    if not mode:return None
    if not auto and mode!='followup':
        if req:return None
        if mode=='visual':
            import workreview
            j.chat=True
            return workreview.review(engine,j,s)
        import talk
        return talk.chat(engine,j,s)
    if req and req[0]=='use':
        # Only recognized named DSH skills may be delegated as native skills.
        name,_,question=req[1].partition(' ')
        catalog=dshskills.catalog()
        key=next((k for k in catalog if name.casefold() in (k.casefold(),dshskills.TITLES.get(k,'').casefold())),None)
        if not key or not question:return None
        s='用'+key+'技能，'+question
    if mode=='followup':s=raw
    return delegate(engine,j,s,mode)
