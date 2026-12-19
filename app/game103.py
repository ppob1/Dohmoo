"""Isolated game experiment. Basalt chooses moves, firing and per-command permissions for visual correction. No OS key events."""
import io,re,json,time,math,tankaim
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import outcomes,brain,talk,tankdesk as game,desktop as d,motionview,visualqueue
def request(s):
 return re.fullmatch(r'(?:请|帮我)?(?:自主玩|自主挑战|自主试玩|自己玩)(?:桌面上的?)?坦克大战[，, ：:]*(.{0,100})',s)
def decide(j,im,goal,context):
 prompt='你在独立玩坦克大战，控制绿色坦克。任务是'+goal+'。上下左右控制移动和炮口，可同时开火。HUD依次是得分、关卡、生命、敌人、连杀。结合当前图片和上几次反馈独立规划，若受阻请换策略。仅输出一个JSON对象，字段为方向(单字上/下/左/右/停)、开火(布尔值)、坐标按原始624x690像素，时长(按住键的整数毫秒100到650，每次推理约500ms)、目的(12字以内)。'+json.dumps(context,ensure_ascii=False)
 adaptive='直射方向' in context
 if adaptive:
  prompt='控制绿色坦克，'+goal+'。保护金色星星。上下左右同时改变炮口和行进方向，可边走边开火。坐标原图624x690，状态依次为分数、关、生命、敌人数、连杀。推理约半秒，请预测下一步。可授权瞄准，在指令期限内若可直射红坦克，按实时画面临时调整炮口；失去射线后返回你选的方向。一格约48像素，车速约每秒350像素，长按半秒可能冲过三格。你可选短移或原地开炮。优先保持存活，注意受阻和生命变化。只输出JSON，字段方向(上/下/左/右/停)、开火(布尔)、时长(移动100到650的整数毫秒)、瞄准(布尔)、避弹(布尔，建议允许对来袭炮弹短暂侧移)、留守(布尔，授权移动结束后原地保持开火与防御直到本次指令满650毫秒)。'+json.dumps(context,ensure_ascii=False,separators=(',',':'))
 raw=brain.ask(j,lambda *a:None,prompt,im.resize((416,460),Image.Resampling.BILINEAR),95)
 try:
  obj=json.loads(raw.strip().removeprefix(chr(96)*3+'json').strip(chr(96)))
  direction=obj['方向'];fire=obj['开火'];ms=obj['时长']
  if direction in game.KEYS and type(fire)==bool and type(ms)==int and 100<=ms<=650:
   return [direction,fire,ms,str(obj.get('目的',''))[:22]]+([obj.get('瞄准') is True,obj.get('避弹') is True,obj.get('留守') is True] if adaptive else [])
 except (TypeError,ValueError,KeyError):pass
def run(e,j,goal='',seconds=30,visible=True,exam_method=None,adaptive=None):
 j.gaming=True
 if exam_method is None:
  j.study_kind='tank'
  if adaptive is None:
   import tankplay,studylog,studymethod
   method=studymethod.hint(e,j,'tank')
   state=studylog.load(e) if method else {}
   selected=next((x for x in state.get('skills',[]) if x['id']==getattr(j,'used_method',None)),{})
   return tankplay.run(e,j,goal or tankplay.GOAL,seconds,visible,method,selected.get('lessons'))
 if not brain.ready():raise d.Halt('Basalt 当前未就绪。')
 goal=goal or '保住基地并尽可能消灭敌人'
 prior=outcomes.read(e,j,'tank') if exam_method is None else [];j.previous_runs=len(prior)
 if exam_method is None:
  import studymethod
  j.tank_driver=117
  method=studymethod.hint(e,j,'tank')
 else:method=exam_method
 if adaptive is None:adaptive=getattr(j,'tank_driver',117)==118 or goal.startswith('实时避弹')
 with game.session(visible) as page,ThreadPoolExecutor(1) as pool:
  start=time.monotonic();idle=['停',False];held=set();until=0;future=None;track=None
  j.decisions=0;aim_frames=0;ended=False;pos=None;incoming=tankaim.Incoming()
  last_ui=-1;next_probe=0;decisions=[];drops=hits=frames=0;cmd=idle;epoch=0;paused=False
  try:
   while time.monotonic()-start<seconds:
    j.check(False)
    if page.is_closed():raise d.Halt('游戏窗口已关闭。')
    if j.voice_hold:
     if not paused:epoch+=1;paused=True;incoming.reset()
     held=game.apply(page,held,idle);until=0;j.wait(.025,False);continue
    paused=False
    img=Image.open(io.BytesIO(page.screenshot())).convert('RGB')
    state=game.hud(page);now=time.monotonic()-start
    if page.locator('#btnGo').is_visible():ended=True;break
    frames+=1
    if not adaptive and (track is None or track.lost>8) and not future and now>=next_probe and not held:
     track=motionview.acquire(talk.ChatHandle(j),lambda *a:None,img,'绿色坦克');next_probe=now+3
     continue
    if adaptive:pos,foes=game.locate(img)
    else:pos=track.step(img) if track else None
    hits+=int(bool(pos))
    if decisions and state[1:3]!=decisions[-1]['hud'][1:3]:until=0
    if decisions:
     prev=decisions[-1]
     if not prev.get('result') and (now>=until or not pos or state[1:3]!=prev['hud'][1:3] or (adaptive and future and future.done())):
      tankaim.feedback(prev,state,pos)
    if future and future.done():
     answer=future.result();future=None
     if answer and tag==epoch and state[1:3]==before[1:3] and now-t<1.45 and pos and old and math.dist(pos,old)<min(220,75+360*max(0,until_at_request-t)):
      cmd=answer[:2];moving=now+answer[2]/1000;until=now+.65 if adaptive and answer[6] else moving
      decisions.append(dict(at=round(now,3),hud=state,xy=pos,choice=answer,age=round(now-t,3)))
     else:drops+=1
    if future is None and pos and not j.voice_hold:
     info={'状态':state,'跟踪位置':pos,'可见红色目标':foes if adaptive else game.locate(img)[1],'历史':decisions[-4:],'近期试玩统计(相关不等于因果)':prior[-1:]}
     if adaptive:
      info['直射方向']=tankaim.sights(img,pos,foes)
      info['短程障碍']={k:v for k in game.DELTA if (v:=tankaim.line(img,pos,k,52))!='可见'}
      info['历史']=[[r['choice'][:3],r.get('校准'),r.get('避弹'),r.get('result',{})] for r in decisions[-3:]]
     if method:info['可验证的战术建议，当前画面优先']=method
     until_at_request=until;tag=epoch;before=state;old=pos;t=now
     future=pool.submit(visualqueue.attempt,decide,j,1.45,img,goal,info,foreground=False)
    j.check(False)
    if not pos or j.voice_hold:until=0
    move=cmd if now<until else idle
    if adaptive and now<until and now>=moving:move=['停',cmd[1]]
    dodge=incoming.step(img,pos,now,now<until and decisions[-1]['choice'][5]) if adaptive else None
    if dodge:
     decisions[-1]['避弹']=dodge;move=[dodge,cmd[1]]
    elif adaptive and now<until and now<moving:
     move,changed=tankaim.steer(img,pos,foes,decisions[-1]['choice'])
     if changed:decisions[-1]['校准']=move[0];aim_frames+=1
    held=game.apply(page,held,move)
    if int(now)!=last_ui:
     last_ui=int(now);e.ui.status(j,'自主试玩 · '+str(state[0])+' 分',f'模型决策 {len(decisions)} 次 · F8 停止')
    j.wait(.008,False)
   j.game_stats=game.hud(page);j.game_history=decisions;j.decisions=len(decisions)
   j.metrics=dict(frames=frames,hits=hits,stale=drops,steps=len(decisions),elapsed=round(time.monotonic()-start,2))
   if decisions and not decisions[-1].get('result'):tankaim.feedback(decisions[-1],j.game_stats,pos)
   j.metrics.update(ended=ended,engine=118 if adaptive else 117,aim_frames=aim_frames,dodged=sum('避弹' in r for r in decisions),
    evasion_permits=sum(len(r['choice'])>5 and r['choice'][5] for r in decisions),permits=sum(len(r['choice'])>4 and r['choice'][4] for r in decisions),corrected=sum('校准' in r for r in decisions),
    blocked=sum(r.get('result',{}).get('反馈')=='移动受阻' for r in decisions),
    lag_ms=round(1000*sum(r['age'] for r in decisions)/max(1,len(decisions))))
   if not decisions:raise d.Halt('未获得可安全执行的决策，已停。')
   if exam_method is None:outcomes.save(e,j,'tank',outcomes.game(decisions,j.game_stats[0]))
   j.tank_driver=j.metrics['engine']
   return f'自主试玩得分 {j.game_stats[0]}，第 {j.game_stats[1]} 关，生命 {j.game_stats[2]}，敌人栏 {j.game_stats[3]}。'+('本局结束。' if ended else '已到试玩时限。')
  finally:
   if not page.is_closed():game.apply(page,held,idle)

