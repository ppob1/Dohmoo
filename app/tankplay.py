"""Model-led tank sessions. Epochs invalidate pending commands on interruption or transition."""
import json,time,math,statistics,re
from concurrent.futures import ThreadPoolExecutor
import tankvision as vis,tankmap as maps,tankmotor as motor,tankdesk as game
import visualqueue,brain,desktop as d
GOAL='优先存活并尽可能连续过关'
class NoAction(d.Halt):pass
def horizon(seconds,cleared,extend):
 return min(900,seconds+30*cleared) if extend else seconds
def finished(text):
 return bool(re.search('全部通关|全部关卡完成|最终胜利|全关卡通关',text or ''))
def decide(j,im,info):
 prompt=('你指挥绿色坦克，对战红坦克，保护星星。自行看图选择移动、开火、目标和模式。若长期无进展，可切换方向、目标或模式。坐标0至623，左上原点，每格48。'
 '攻、守、避授权本机按各自优先级逐帧调整移动瞄准和躲弹，直仅执行指定方向。每次授权最多700毫秒。'
 '只输出一行紧凑的四个字符，依次是方向开火模式目标序号，不要标点或解释。方向只填上、下、左、右、停之一，开火为1或0，模式只填攻、守、避、直之一，红方序号从1起，0为不指定。'
 +json.dumps(info,ensure_ascii=False,separators=(',',':')))
 raw=brain.ask(j,lambda *a:None,prompt,im,24)
 return parse(raw,info['红方'])

def parse(raw,foes):
 try:
  m=re.fullmatch(r'([上下左右停])([01])([攻守避直])(\d{1,2})',re.sub(r'[ ,，\s]', '',raw.strip(' `')))
  if m:
   k,f,a,n=m.groups();obj=[k,int(f),a,int(n)]
  else:obj=json.loads(raw.strip().removeprefix('```json').strip('`'))
  if isinstance(obj,list) and len(obj)==1 and isinstance(obj[0],list):obj=obj[0]
  if not isinstance(obj,list) or len(obj)!=4:return
  k,fire,mode,idx=obj
  if k not in motor.DIR or mode not in ('攻','守','避','直') or type(fire)!=int or fire not in (0,1) or type(idx)!=int:return
  return k,bool(fire),mode,foes[idx-1] if 0<idx<=len(foes) else None
 except (ValueError,TypeError,KeyError):return

def run(e,j,goal=GOAL,seconds=45,visible=False,method='',lessons=None,on_level=None,extend=False):
 if not brain.ready():raise d.Halt('Basalt 未就绪。')
 j.gaming=True
 with game.session(visible) as page,ThreadPoolExecutor(1) as pool:
  camera=vis.Camera(page);start=time.monotonic();held=set();epoch=0;future=None
  prev=None;intent=None;paused=False;ended=False;events=maps.Evidence()
  stages=[];rows=[];intervals=[];last_frame=None;last_ui=-1
  frames=hits=stale=bad=0;applications=0;lag=[];mode='无';action='停'
  shots=red=control=None
  def reset():
   nonlocal epoch,intent,action,mode,shots,red,control
   epoch+=1;intent=None;action='停';mode='无'
   shots=vis.Tracker();red=vis.Tracker();control=motor.Motor()
   events.recent.clear();events.anchor=None
  try:
   won=False
   while time.monotonic()-start<horizon(seconds,max(0,len(stages)-1),extend):
    j.check(False)
    if bad>=8:raise NoAction('连续八次未获得有效指令。')
    if getattr(j,'requires_memory128',False) and not (getattr(j,'remember',False) and e.ui.remember):
     raise d.Halt('已关闭记忆，训练停止。')
    if j.voice_hold:
     if not paused:reset();paused=True
     held=game.apply(page,held,['停',False]);j.wait(.025,False);continue
    paused=False
    stamp,hud,end,im=camera.get();t=time.monotonic()-start
    frames+=1
    if last_frame is not None:intervals.append(round((t-last_frame)*1000,2))
    last_frame=t
    transition=prev is None or prev[1]!=hud[1]
    loss=max(0,prev[2]-hud[2]) if prev else 0
    won=finished(end)
    if prev and (loss or (end and not won)):events.lost(t,board,loss,bool(end))
    if transition or loss or prev[0]!=hud[0]:progress=t
    if transition or loss or end:
     held=game.apply(page,held,['停',False]);reset()
    if transition:
     if prev and hud[1]!=prev[1]+1:raise d.Halt('计分栏关卡变化异常。')
     board=maps.Board(hud[1])
     stages.append(dict(level=hud[1],entered=round(t,2),points=hud[0],lives=hud[2],modes={},corrected=0,dodged=0))
     if on_level:on_level(page,hud[1])
    stage=stages[-1]
    stage.update(score=hud[0],left=hud[2],time=round(t-stage['entered'],2))
    prev=hud
    if end:
     ended=True;break
    pos,foes,dots=vis.detect(im);hits+=int(bool(pos))
    paths=shots.step(stamp,dots);vel=red.step(stamp,foes,False)
    board.update(im,t,pos);board.stalled=t-progress
    stage.update(visited=len(board.visits),changes=board.changes)
    if not pos:
     if intent:reset()
     held=game.apply(page,held,['停',False]);continue
    events.observe(t,board,pos,foes,paths,action,mode)
    if future and future.done():
     answer=future.result();future=None
     bad=bad+1 if not answer else 0
     if tag==epoch and answer and t-sent<.88 and math.dist(pos,origin)<210:
      intent=answer;expires=t+(.17 if answer[2]=='直' else .70);lag.append(round(1000*(t-sent)))
      mode=answer[2];stage['modes'][mode]=stage['modes'].get(mode,0)+1
      rows.append(dict(choice=[answer[0],answer[1],round(1000*(expires-t)),mode],xy=pos,at=round(t,2),hud=hud))
     else:stale+=1
    if future is None and not j.voice_hold:
     info={'目标':goal,'关卡':hud[1],'生命':hud[2],'我方':pos,'红方':foes,'分数':hud[0],
      '无得分秒数':round(board.stalled,1),'近期损命线索':events.events[-2:],'记忆':board.context(pos,t),'上一动作':[mode,action]}
     if method:info['实战建议']=method
     if lessons:info['历史统计仅供参考']=lessons.get(str(hud[1]),lessons.get('*',{}))
     tag=epoch;origin=pos;sent=t
     future=pool.submit(visualqueue.attempt,decide,j,.88,im,info,foreground=False)
    if getattr(j,'observe128',None):j.observe128(im,stage,t)
    cmd=['停',False]
    if intent and t<expires:
     a,b=control.dodges,control.corrections
     cmd=control.choose(t,board,pos,foes,vel,paths,intent)
     stage['dodged']+=control.dodges-a;stage['corrected']+=control.corrections-b
     applications+=1
    j.check(False)
    if j.voice_hold:cmd=['停',False]
    held=game.apply(page,held,cmd);action=cmd[0]
    if int(t)!=last_ui:
     last_ui=int(t)
     e.ui.status(j,getattr(j,'phase128','坦克大战')+' · 第 '+str(hud[1])+' 关',f'{hud[0]} 分 · 生命 {hud[2]} · {len(rows)} 次决策 · F8 停止')
   j.check(False)
   if not rows:raise NoAction('没有及时收到可执行的模型指令。')
   j.game_history=rows;j.game_stats=prev;j.decisions=len(rows)
   j.metrics=dict(engine=128,elapsed=round(time.monotonic()-start,2),frames=frames,hits=hits,ended=ended,
    steps=len(rows),stale=stale,lag_ms=round(statistics.mean(lag)),fps=round(frames/max(.1,t),1),
    p95=sorted(intervals)[int(.95*len(intervals))] if intervals else 0,applied=applications,
    blocked=events.stalls,corrected=sum(s['corrected'] for s in stages),dodged=sum(s['dodged'] for s in stages),
    stages=stages,events=events.events,clears=len(stages)-1+int(won),won=won)
   return f'第 {prev[1]} 关，累计过 {j.metrics["clears"]} 关，{prev[0]} 分，生命 {prev[2]}。'+('画面显示通关。' if won else '本局已结束。' if ended else '已到试玩时限。')
  finally:
   if not page.is_closed():game.apply(page,held,['停',False])

