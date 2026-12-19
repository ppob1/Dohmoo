"""One decision per observation. Never run model output as a script."""
import time,json,re,os,hashlib,math
from playwright.sync_api import TimeoutError
from pathlib import Path
import desktop as d,brain,gameeyes,gameplan,gem

DANGER=re.compile(r'重置|删除|清空|重新开店|销毁|放弃存档|注销|退出游戏|重新开始|重开|登录|注册|支付|充值|广告|跳过关卡|人民币|购买会员|提现|分享|下载|客服|授权|绑定|启用通知|邀请好友|排行榜|联机|[¥￥$]|reset|restart|new game|solve|subscribe|login|sign in|register|payment|delete|share|help|download|hint|leaderboard|account|invite|cookie|privacy|terms|logout|upgrade|purchase|advert|reward|donate|premium|install|support|https?:|social',re.I)
KEYBOARD=set(gameplan.KEYS)
def clean(text,n=120):
    return ' '.join(str(text).split())[:n]

def log(row,name='game-events.jsonl'):
    path=d.ROOT/name
    if path.is_file() and path.stat().st_size>1_500_000:os.replace(path,path.with_suffix('.prev.jsonl'))
    with path.open('a',encoding='utf8') as f:
        f.write(json.dumps(dict(time=int(time.time()),pid=os.getpid(),**row),ensure_ascii=False)+'\n')
def read(p,url):
    if p.url!=url:raise d.Halt('游戏页面地址已变化，已停手')
    for i in range(3):
        try:return gameeyes.observe(p,url)
        except (RuntimeError,TimeoutError):
            if p.url!=url:break
            p.wait_for_timeout(160)
    raise d.Halt('画面不稳定，无法安全识别游戏')
def summary(obs):
    return clean(' | '.join(re.findall(r'(?:\bscore|得分|分数|关卡|等级|\bLv\.?|第\s*\d+\s*天)[:：\s]*[\d,]*|[0-9]+ / [0-9]+ moves',obs['text'],re.I)),105)
def label(obs,a):
    if a['action']=='key':return a['key']
    return next((c['label'] for c in obs['controls'] if c['id']==a['id']),a['action'])
def prohibited(obs,a):
    name=label(obs,a)
    if obs['url']!=gem.URL and re.search(r'请先登录|账号登录|扫码登录|登录后|sign in to (?:play|continue)|confirm purchase|payment required',obs['text'],re.I):return '需要账户或付费，停止操作'
    if DANGER.search(name):return '受保护或非游戏操作'
    if a['action']=='key':
        if a.get('key') not in KEYBOARD:return '不支持该按键'
        if not any(c['kind']=='canvas' for c in obs['controls']):return '没有可见的键盘游戏区'
    if obs['url']==gem.URL:
        if re.search(r'重新开店|确认重置|彻底删除',obs['text']) and re.search('确定|继续|是的|确认',name):return '存档保护'
        amounts=[int(x.replace(',','')) for x in re.findall(r'\d[\d,]*',name)]
        if re.search('买下|购买|花费|升级|接单|制作|金币|支付',name) and max(amounts or [0])>7500:return '超出单次游戏金币预算'
    return ''
def perform(j,p,url,obs,a):
    j.check(False)
    if p.url!=url:raise d.Halt('不在原游戏页')
    blocker=prohibited(obs,a)
    if blocker:return blocker
    op=a['action']
    if op=='wait':
        j.wait(a['ms']/1000,False);return ''
    if op=='key':
        latest=read(p,url)
        if latest['key']!=obs['key'] or p.evaluate("()=>!!document.activeElement?.matches('a,input,textarea,button,select,[contenteditable=true]')"):return '页面或焦点变动，未发送按键'
        j.check(False)
        try:
            p.keyboard.down(a['key']);j.wait(min(.23,a['ms']/1000),False)
        finally:p.keyboard.up(a['key'])
        return ''
    if op not in ('click','drag','hold'):return '无效动作'
    pts=a['points']
    live=gameeyes.verify(p,obs,a['id'],url,pts)
    if not live:return '画面、目标位置或遮挡变化，重新看屏'
    j.check(False)
    if op=='click':
        if 'option' in live:
            select=p.locator('select').nth(live['select'])
            rect=select.bounding_box()
            if not rect or abs(rect['x']+rect['width']/2-live['x'])>2 or abs(rect['y']+rect['height']/2-live['y'])>2:return '下拉框已变化'
            j.check(False);select.select_option(label=live['option'],timeout=1050)
            return ''
        p.mouse.click(*(pts[0] if pts else (live['x'],live['y'])),delay=44)
        return ''
    p.mouse.move(*pts[0])
    p.mouse.down()
    try:
        if op=='hold':j.wait(a['ms']/1000,False)
        elif op=='drag':
            steps=max(2,round(a['ms']/18/(len(pts)-1)))
            for (x,y),(u,v) in zip(pts,pts[1:]):
                for i in range(1,steps+1):
                    j.check(False)
                    if p.url!=url:raise d.Halt('拖动时游戏页面变化')
                    p.mouse.move(x+(u-x)*i/steps,y+(v-y)*i/steps)
                    j.wait(a['ms']/1000/steps/(len(pts)-1),False)
    finally:p.mouse.up()
    return ''
class Session:
    def __init__(self,j,p,url,goal,kind,*,level=35,folder=None,report=None):
        self.j=j;self.p=p;self.url=url;self.goal=goal;self.kind=kind
        self.folder=Path(folder or d.ROOT)
        self.level=level;self.history=[];self.transitions=[];self.report=report or (lambda row:None)
        self.run=f'{os.getpid()}-{time.time_ns()}';self.n=0;self.memory=None;self.book=None
        self.unproductive={};self.selected=None;self.dead_points={}
        if level>=35:
            from gamelearn import Memory
            self.memory=Memory(self.folder/'game-experience.json',url)
            from methodbook import Book
            self.book=Book(self.folder/'game-methods.json',url)
    def step(self):
        j=self.j;p=self.p;url=self.url
        j.check(False)
        obs=read(p,url)
        self.n+=1
        context='\n'.join(self.history[-5:])
        if self.memory:
            context=self.book.hints(obs)+'\n'+self.memory.context(obs)+'\n'+context
        base=dict(run=self.run,n=self.n,game=self.kind,model=brain.ID,stage=self.level,scene=obs['key'][:14],
            screen=hashlib.sha256(obs['image'].tobytes()).hexdigest()[:14],before=summary(obs))
        t=time.monotonic()
        prompt_obs=obs
        if self.level>=35:
            import gamefocus
            prompt_obs,_=gamefocus.annotate(obs)
            base['marks']=len(prompt_obs.get('virtual',{}))
            base['hints']=len(self.book.shown)
            keep=[]
            for c in obs['controls']:
                if c['kind'] in ('button','checkbox'):
                    choice=dict(action='click',id=c['id'],points=[])
                    if self.transitions.count((obs['key'],c['label']))>=2:continue
                    if prohibited(obs,choice) or self.memory.blocked(obs,choice):continue
                keep.append(c)
            if self.transitions and self.transitions[-1][0]==obs['key']:
                context+='\n上次操作没有改变可见控件状态，先核对是否存在未选择的选项。'
            if len(keep)!=len(obs['controls']):
                fresh=obs['original'].copy()
                gameeyes._mark(fresh,keep)
                prompt_obs,_=gamefocus.annotate(dict(obs,image=fresh))
                blocked=[str(c['id'])+' '+c['label'][:22] for c in obs['controls'] if c not in keep]
                context+='\n已排除无进展或超预算的操作，请主动返回换一个目标。不可选：'+'、'.join(blocked[:6])
            prompt_obs=dict(prompt_obs,controls=keep)
            context+='\n只用当前列表中的编号。无效动作请重新核对矩形范围、编号和点数。反复点击无进展时，结合说明尝试拖动或长按，或更换目标。'
        if prompt_obs.get('virtual'):
            excluded=self.unproductive.get(obs['visual'],set())
            # Only offer coordinates on this very same observed board.
            valid={n:v for n,v in prompt_obs['virtual'].items() if n not in excluded}
            tip='当前视觉规则。选择高预期收益的连片，步数增加不能当作胜利。'
            if excluded:tip+='以下编号在当前画面已验证无效，必须换其他编号，禁止按原坐标重试：'+str(sorted(excluded))
            if self.selected and self.selected[0]==obs['visual'] and self.selected[1] in valid:
                tip+='当前仍处于已选中状态，实际得分尚未上升。上一落点为当前格号'+str(self.selected[1])+'。若可见规则支持再次点击确认，可直接使用此编号，避免来回切换。'
            prompt_obs=dict(prompt_obs,virtual=valid,grid=prompt_obs['grid']+'\n'+tip)
        a=gameplan.choose(j,prompt_obs,self.goal,context,lambda *x:None)
        if a.get('action')=='click' and a['points'] and prompt_obs.get('virtual'):
            blocked_pts=self.dead_points.get(base['screen'],[])
            if any(math.dist(pt,a['points'][0])<=12 for pt in blocked_pts):
                import talk
                options={n:v for n,v in prompt_obs['virtual'].items() if not any(math.dist(v[1:],pt)<=12 for pt in blocked_pts)}
                prompt='同一画面刚才点击没有效果。读截图中的规则和网格，选择一个不同位置验证。只回复一个候选编号整数，不确定回复0。禁止重开、提示或离开游戏。候选编号与颜色描述：'+prompt_obs['grid'][-1200:]+'。仅可选择：'+str(list(options))
                answer=brain.ask(talk.ChatHandle(j),lambda *x:None,prompt,prompt_obs['image'],12).strip()
                choice=options.get(int(answer)) if answer.isdecimal() else None
                if choice:
                    a=dict(a,id=choice[0],points=[list(choice[1:])],subgoal='验证替代格子',reason='上次落点无进展',expect='比对实际画面和指标')
                    base['alternate']=True
                else:a=gameplan._stop('未找到可靠的替代落点')
        ms=round((time.monotonic()-t)*1000)
        j.check(False)
        target=clean(label(obs,a),64)
        if prompt_obs.get('virtual') and a['points']:
            k=min(prompt_obs['virtual'],key=lambda k: math.dist(prompt_obs['virtual'][k][1:],a['points'][0]))
            target+=' 此步格号'+str(k)
        row=dict(base,model_ms=ms,subgoal=a['subgoal'],basis=a['reason'],expect=a['expect'],action=a['action'],target=target,points=a['points'])
        if a['action']=='stop':
            info={'result':'stop','note':a['reason']};after=obs;error=''
            if url==gem.URL:
                row['available']=[str(c['id'])+' '+c['label'][:20] for c in prompt_obs['controls'][:20]]
                row['filtered']=[c['label'][:35] for c in obs['controls'] if c not in prompt_obs['controls']][:8]
        else:
            error=prohibited(obs,a) or (self.memory.blocked(obs,a) if self.memory else '')
            if not error:error=perform(j,p,url,obs,a)
            if not error:p.wait_for_timeout(480)
            after=read(p,url)
            if self.memory:
                info=self.memory.record(obs,a,after,error)
                self.book.observe(j,obs,a,after,info,error)
                if info['result']=='progress':self.transitions.clear()
                elif a['action']=='click' and not a['points']:
                    self.transitions.append((obs['key'],label(obs,a)))
                    self.transitions=self.transitions[-32:]
            else:
                info=dict(result='error' if error else 'changed' if (obs['key'],obs['visual'])!=(after['key'],after['visual']) else 'stalled',note=error)
        if a['action']=='click' and a.get('points') and info['result'] in ('stalled','loop'):
            self.dead_points.setdefault(base['screen'],[]).append(a['points'][0])
            if len(self.dead_points)>20:self.dead_points.pop(next(iter(self.dead_points)))
        if prompt_obs.get('virtual') and a['action']=='click' and a.get('points'):
            if math.dist(prompt_obs['virtual'][k][1:],a['points'][0])<=8:
                self.selected=None
                if info['result'] in ('stalled','error','loop'):
                    self.unproductive.setdefault(obs['visual'],set()).add(k)
                    if len(self.unproductive)>20:self.unproductive.pop(next(iter(self.unproductive)))
                elif re.search(r'(?i)(?:selected|已选中?)\s*[:：]\s*[1-9]',after['text']):
                    self.selected=(after['visual'],k)
        row.update(info,after=summary(after),error=error,acted=not error and a['action'] not in ('stop','wait'))
        self.history.append(f"{a['subgoal']} | {a['action']} {target} {a['points']} → {info['result']} {error or info['note']} {row['after']}")
        self.history=self.history[-6:]
        self.report(row)
        return row,after

