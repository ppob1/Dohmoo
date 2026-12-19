"""Stage-specific evidence and frozen learning trials for the local tank game."""
import time,json,uuid,statistics
from collections import Counter,defaultdict
import tankplay,studylog as log,studymethod as sm,desktop as d,brain,talk
def summary(rows):
 by=defaultdict(list)
 for r in rows:
  for s in r['stages']:
   flags=Counter(f for a in r['events'] if a['level']==s['level'] for f in a['flags'])
   by[str(s['level'])].append((s,r['clears']>=s['level'],flags))
 result={}
 for level,values in by.items():
  passed=[x for x in values if x[1]]
  flags=sum((x[2] for x in values),Counter())
  def typical(part):
   if not part:return {}
   return {'常用模式':sum((Counter(x[0]['modes']) for x in part),Counter()).most_common(2),
    '探索格中位数':int(statistics.median(x[0]['visited'] for x in part))}
  result[level]={'局数':len(values),'过关':len(passed),'损命线索':flags.most_common(3),
    '过关时':typical(passed),'未过时':typical([x for x in values if not x[1]])}
 result['*']={'未见过此关，其他关线索':sum((x[2] for a in by.values() for x in a),Counter()).most_common(2)}
 return result
def current(db):
 return next((s for s in reversed(db['skills']) if s['kind']=='tank' and s['model']==brain.ID and s['state']=='active' and sm.safe(s['text'])),None)
def guard(e,j):
 j.check(False)
 if j.voice_hold or not log.enabled(e,j) or log.load(e)['paused']:raise d.Halt('训练已暂停，未完成的考试不计成绩。')
def collect(e,j,row):
 guard(e,j)
 sample=dict(id=uuid.uuid4().hex[:12],at=int(time.time()),kind='tank',using=row.get('using'),metrics=row)
 def save(db):db['samples'].append(sample)
 if not log.commit(e,j,save):raise d.Halt('学习库未保存新样本。')
def session(e,j,skill,seconds=45,record=None,visible=False,goal=tankplay.GOAL,extend=False):
 guard(e,j)
 j.requires_memory128=True
 text=skill['text'] if skill else ''
 if text and (not sm.safe(text) or skill['model']!=brain.ID):raise d.Halt('方法不匹配。')
 tankplay.run(e,j,goal,seconds,visible,text,(skill or {}).get('lessons'),record,extend)
 guard(e,j)
 score,level,lives,remaining,_=j.game_stats
 return dict(extended=extend,used=bool(skill),using=skill['id'] if skill else None,score=score,level=level,lives=lives,remaining=remaining,**j.metrics)

def propose(e,j,db):
 guard(e,j)
 past=[x for x in db['samples'] if x['kind']=='tank' and x['metrics'].get('stages')][-20:]
 if not past:return
 draft=db.get('tank_draft')
 if draft and draft['source']==[x['id'] for x in past] and draft['model']==brain.ID and sm.safe(draft['text']) and not any(s['id']==draft['id'] for s in db['skills']):
  return draft
 lessons=summary([x['metrics'] for x in past])
 recent=[{k:r['metrics'].get(k) for k in ('score','level','blocked','stale','ended','dodged')} for r in past[-6:]]
 prior=[s for s in db['skills'] if s['kind']=='tank']
 prompt=('你是坦克大战的战术教练。总结绿色坦克的实战证据，目标是连续过关。按视野、威胁和卡住条件提出可验证的新决策。'
 '少数样本不能证明稳定性或具体死因。请对未过关的情况提出一个能依当前画面推翻的假设。可选模式为攻、守、避、直。不要写固定路线、动作序列、坐标或工具指令。统计相关性不能视作因果。新关需重新观察。'
 '仅返回JSON对象，method为60至110字的中文战术和失效条件。使用中文逗号和句号。'
 +json.dumps({'分关统计':lessons,'近期实战':recent,'避免重复这些方案':[s['text'] for s in prior[-2:]]},ensure_ascii=False))
 for i in range(2):
  guard(e,j)
  raw=brain.ask(talk.ChatHandle(j),lambda *a:None,prompt,None,240)
  try:text=sm.parse(raw).get('method')
  except ValueError:text=''
  if sm.novel('tank',text,prior):
   return dict(id=uuid.uuid4().hex[:10],kind='tank',model=brain.ID,state='candidate',source=[r['id'] for r in past],
     lessons=lessons,text=text,driver=128,created=int(time.time()),uses=0,failures=0)
  prompt+='请改换具体观察角度，避免和历史建议相同。'


def grade(pairs):
 def quality(row):
  return int(row.get('won',False)),row['clears'],int(not row['ended']),row['lives'],row['score']
 a,b=[[pair[s] for pair in pairs] for s in ('plain','guided')]
 wins=sum(quality(x)<quality(y) for x,y in zip(a,b))
 g=dict(base=statistics.median(x['score'] for x in a),guided=statistics.median(x['score'] for x in b),wins=wins,count=len(a))
 for k in ('clears','level','ended','lives'):
  g[k]=[sum(int(x[k]) for x in arm) for arm in (a,b)]
 g['first']=[sum(x['clears']>0 for x in arm) for arm in (a,b)]
 g['passed']=bool(sum(bool(x.get('won')) for x in b)>=sum(bool(x.get('won')) for x in a) and len(a)>=3 and wins>len(a)/2 and g['clears'][1]>g['clears'][0] and g['first'][1]>=g['first'][0] and g['ended'][1]<=g['ended'][0])
 return g

def examine(e,j,candidate,rival,observe=None,extend=False):
 pairs=[]
 for i in range(3):
  pair={'index':i}
  for side in (('plain','guided') if i%2==0 else ('guided','plain')):
   guard(e,j)
   j.phase128=f'考试 {i+1}/3 · '+('候选' if side=='guided' else '对照')
   e.ui.status(j,'分关考试',f'第 {i+1}/3 组 · F8 停止')
   row=session(e,j,candidate if side=='guided' else rival,35,extend=extend)
   pair[side]=row
   if observe:observe(i,side,row)
  pairs.append(pair)
 guard(e,j)
 g=grade(pairs)
 report=dict(id=uuid.uuid4().hex[:12],at=int(time.time()),kind='tank',engine=128,model=brain.ID,
  baseline=(rival or {}).get('id'),skill=candidate['id'],pairs=pairs,grade=g,after='active' if g['passed'] else 'failed')
 def save(db):
  if (current(db) or {}).get('id')!=report['baseline']:return False
  if not set(candidate['source']).issubset({x['id'] for x in db['samples']}):return False
  if g['passed']:
   for s in db['skills']:
    if s['kind']=='tank' and s['state'] in ('candidate','active','trial'):s['state']='retired'
  db.pop('tank_draft',None)
  db['skills'].append(dict(candidate,state=report['after'],last_exam=report['id'],last_result=g))
  db['exams'].append(report)
 if not log.commit(e,j,save):raise d.Halt('学习状态变化，未提交本轮。')
 j.last_exam=report
 return report

def validate(e,j,observe=None,n=5):
 guard(e,j)
 skill=current(log.load(e))
 results=[]
 for i in range(n):
  guard(e,j)
  j.phase128=f'独立测试 {i+1}/{n}'
  def witness(page,level):
   if observe:observe(i,page,level)
  results.append(session(e,j,skill,45,witness))
  if observe:observe(i,None,results[-1])
 guard(e,j)
 test=dict(at=int(time.time()),skill=(skill or {}).get('id'),limit=45,rows=results)
 def save(db):
  if (current(db) or {}).get('id')!=test['skill']:return False
  db['validations']=(db.get('validations',[])+[test])[-10:]
 if not log.commit(e,j,save):raise d.Halt('独立测试未完整保存。')
 return test

def describe(rows):
 if not rows:return '暂无已完成的对局'
 return f"{len(rows)} 局，进入第二关 {sum(r['clears']>=1 for r in rows)} 局，进入第三关 {sum(r['clears']>=2 for r in rows)} 局，最高第 {max(r['level'] for r in rows)} 关。"

def train(e,j,continuous=False,observe=None):
 # Only a transient missing model response may be retried. Never retry a user cancellation.
 for retry in range(3):
  try:return _train(e,j,continuous,observe)
  except tankplay.NoAction:
   if retry>=2 or not continuous:raise
   guard(e,j)
   e.ui.status(j,'当前局指令无效','跳过该局，稍后重试 · F8 停止')
   j.wait(10,False)
def _train(e,j,continuous,observe):
 j.gaming=True
 cycle=0
 while True:
  guard(e,j);cycle+=1
  skill=current(log.load(e))
  rows=[]
  for i in range(3):
   j.phase128=f'训练 {cycle} · 练习 {i+1}/3'
   row=session(e,j,skill,extend=continuous)
   collect(e,j,row);rows.append(row)
   if observe:observe(i,'practice',row)
  j.phase128=f'训练 {cycle} · 复盘'
  e.ui.status(j,j.phase128,'按关卡分析失败线索')
  candidate=propose(e,j,log.load(e))
  note='没有新的有效方法。'
  if candidate:
   report=examine(e,j,candidate,skill,observe,extend=continuous)
   g=report['grade']
   note=f"过关总数 {g['clears'][0]} → {g['clears'][1]}，"+('已启用。' if g['passed'] else '保留原方案。')
  if not continuous:return describe(rows)+note
  e.ui.status(j,'已完成第 '+str(cycle)+' 轮',note+' F8 停止')
  j.wait(8,False)
