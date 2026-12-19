"""A fresh task family for every sitting. Inputs and reference answers never enter the skill log."""
import random,secrets,statistics,math,time,json,sqlite3
import workquery,studymethod as sm,studylog as log,desktop as d,brain,talk
def problem(k,i,seed):
 rng=random.Random(seed)
 if k=='stock':
  n=rng.randrange(2,10)
  keys=[(rng.choice(['A','B','C'])+str(t//2),('素','亮')[t%2]) for t in range(6)]
  keys[:2]=[('A0','素'),('A0','亮')]
  a,b=[(['编号','颜色','单套数量'],['编号','颜色','可用']),(['件号','版本','每套'],['品号','型','现量']),(['代号','款式','件数'],['物料','规格','结存'])][i%3]
  bom=[];inventory=[];answer=[]
  for t,key in enumerate(keys):
   vals=[rng.randint(1,8) for _ in range(2 if t%2==0 else 1)]
   for v in vals:bom.append([*key,v])
   demand=sum(vals)*n
   actual=[0,demand,demand+2,demand-1,2,1][t]
   if t:
    if t in (2,4,5):
     inventory.extend([[*key,actual//2],[*key,actual-actual//2]])
    else:inventory.append([*key,actual])
   if actual<demand:answer.append([*key,demand,actual,demand-actual])
  inventory.append(['Z','余',77]);rng.shuffle(bom);rng.shuffle(inventory)
  goal=f'核算{n}套。f1每行是一条物料用量，f2各库位库存。两表前两列依次是对应的联合规格键。缺失库存为零。只列缺料的规格，依次输出两个键、总需求、库存、缺口，按两个键升序。'
  return goal,{'f1':[a]+bom,'f2':[b]+inventory},sorted(answer)
 if k!='bench':raise ValueError('unknown family')
 headers=[['任务','档位','状态','秒','预算'],['名称','模式','停止','耗时','上限'],['标记','组别','结束','延时','额度']][i%3]
 limit=rng.choice([128,256,512])
 rows=[];answer=[]
 for no,key in enumerate(['B','A','C']):
  n=rng.randint(4,10)
  nums=[rng.randrange(10,470)/10 for _ in range(n)]
  count=[n//2,0,n][no]
  rows+=[['warm',key,'length',99,limit],[key+'X',key,'stop',78,limit-1]]
  rows.extend([[key+str(t),key,'length' if t<count else 'stop',v,limit+(t%3)*2] for t,v in enumerate(nums)])
  answer.append([key,n,count,round(100*count/n,2),round(statistics.median(nums),2)])
 rng.shuffle(rows)
 goal=f'f1列依次为任务、档位、结束标记、耗时秒、预算。排除名为warm的预热，只保留预算不低于{limit}的样本。按档位升序输出档位、条数、截断条数、截断率百分数、耗时中位数。length表示截断，百分数与中位数保留两位小数。'
 return goal,{'f1':[headers]+rows},sorted(answer)
def exact(rows,ref):
 def eq(a,b):
  return type(a)==str and a==b if type(b)==str else type(a) in (int,float) and abs(a-b)<1e-6
 return len(rows)==len(ref) and all(len(x)==len(y) and all(eq(a,b) for a,b in zip(x,y)) for x,y in zip(rows,ref))
def solve(j,goal,tables,advice,notes=None):
 prompt='你是SQLite只读查询工具。只返回一条完整SELECT或WITH语句，无思考、解释、标记和JSON。可用函数包括median、round、sum、count、coalesce。下列实际表名和字段区分大小写，字段名用双引号。'+json.dumps({'表名对应列名':{name:v[0] for name,v in tables.items()},'经验假设，仅作参考':advice,'需求':goal},ensure_ascii=False)
 for attempt in range(2):
  raw=brain.ask(talk.ChatHandle(j),lambda *a:None,prompt,None,560)
  try:
   sql=raw.strip().removeprefix(chr(96)*3+'sql').strip(chr(96)).strip()
   if sql.startswith('{'):sql=sm.parse(sql)['sql']
   if notes is not None:notes['查询']=sql[:1300] if isinstance(sql,str) and sql.lower().startswith(('select','with')) else '格式错误'
   return workquery.query(j,tables,sql)[1:]
  except (TypeError,ValueError,KeyError,OverflowError,sqlite3.Error) as ex:
   if notes is not None:notes['工具反馈']=str(ex)[:95]
   prompt+='\n上次工具错误：'+str(ex)[:100]+' 仅使用实际表名。重新输出纯SQL。'
 return None
def paired(e,j,skill,count=4):
 results=[]
 for i in range(count):
  j.check(False)
  seed=secrets.randbits(52);goal,tables,ref=problem(skill['kind'],i,seed)
  pair={'seed':seed,'index':i}
  for side in (('plain','guided') if i%2==0 else ('guided','plain')):
   guard(e,j)
   e.ui.status(j,'能力考试 · '+log.NAMES[skill['kind']],f'第 {i+1}/{count} 题 · '+('参考技能' if side=='guided' else '不带技能'))
   start=time.monotonic()
   rows=solve(j,goal,tables,skill['text'] if side=='guided' else '')
   pair[side]={'ok':rows is not None and exact(rows,ref),'valid':rows is not None,'ms':round(1000*(time.monotonic()-start))}
  results.append(pair)
 return results
def guard(e,j):
 j.check(False)
 if j.voice_hold or not log.enabled(e,j):raise d.Halt('考试中止，没有更新技能。')
 if not brain.ready():raise d.Halt('本机模型未就绪，未记作考试失败。')

def matches(e,j,skill,rival=None):
 import game103
 results=[]
 for i in range(3):
  pair={'index':i}
  for side in (('plain','guided') if i%2==0 else ('guided','plain')):
   guard(e,j)
   e.ui.status(j,'坦克实战考试',f'第 {i+1}/3 组 · F8 停止')
   strategy=skill if side=='guided' else rival
   driver=(strategy or skill).get('driver',117)
   game103.run(e,j,'尽量得分并存活',seconds=12,visible=False,exam_method=strategy['text'] if strategy else '',adaptive=driver==118)
   score,level,lives,remaining,_=j.game_stats
   pair[side]=dict(driver=driver,score=score,level=level,lives=lives,remaining=remaining,steps=j.decisions,seconds=j.metrics['elapsed'],ended=j.metrics['ended'],dodged=j.metrics.get('dodged',0),corrected=j.metrics['corrected'],stale=j.metrics['stale'],lag_ms=j.metrics['lag_ms'],blocked=j.metrics['blocked'])
  results.append(pair)
 return results
def grade(k,pairs):
 if k=='tank':
  if pairs and 'clears' in pairs[0]['plain']:
   import tankstudy
   return tankstudy.grade(pairs)
  a,b=([p[side]['score'] for p in pairs] for side in ['plain','guided'])
  wins=sum(y>x for x,y in zip(a,b))
  good=(len(pairs)>=3 and wins>len(pairs)/2 and statistics.median(b)>=statistics.median(a)+50 and sum(b)>sum(a)
        and sum(p['guided']['lives'] for p in pairs)>=sum(p['plain']['lives'] for p in pairs))
  g=dict(passed=good,base=statistics.median(a),guided=statistics.median(b),wins=wins,count=len(pairs))
  if all('ended' in p[s] for p in pairs for s in ('plain','guided')):
   for key in ('lives','ended','level'):
    g[key]=[sum(int(p[side][key]) for p in pairs) for side in ('plain','guided')]
   g['passed']=good and g['ended'][1]<=g['ended'][0] and g['level'][1]>=g['level'][0]
  return g
 a,b=(sum(bool(p[side]['ok']) for p in pairs) for side in ['plain','guided'])
 return dict(passed=len(pairs)>=4 and b==len(pairs),base=a,guided=b,count=len(pairs))
def sitting(e,j,s):
 guard(e,j)
 if s['model']!=brain.ID or not sm.safe(s['text']):raise d.Halt('模型或方法不匹配，跳过考试。')
 k=s['kind']
 rival=None
 if k=='tank':
  rival=next((v for v in log.load(e)['skills'] if v['id']!=s['id'] and v['kind']==k and v['state']=='active' and v['model']==brain.ID and sm.safe(v['text'])),None)
  pairs=matches(e,j,s,rival)
 elif k=='panels':pairs=panels(e,j,s)
 elif k in ('stock','bench'):pairs=paired(e,j,s)
 else:raise d.Halt('暂时没有对应的独立试题。')
 guard(e,j)
 return dict(id=secrets.token_hex(6),at=int(time.time()),skill=s['id'],baseline=rival['id'] if rival else None,engine=118,model=brain.ID,kind=k,pairs=pairs,grade=grade(k,pairs))
def panels(e,j,skill):
 # Numerical construction problems only. Verify the submitted geometry without invoking Blender.
 import design107,clearance
 pairs=[]
 for i in range(4):
  seed=secrets.randbits(52);rng=random.Random(seed)
  levels=1+i%2
  w,h,z=rng.randrange(38,65)*10,rng.randrange(20,35)*10,rng.randrange(14,19)*10*levels
  req={'outer':[w,h,z],'fit':[w-60,h-35,z//levels-46],'levels':levels}
  goal=f'设计{levels}层前开口桌面架，完整左右支撑和顶板，外形和每层放入物必须符合给定尺寸。仅输出一次build。面板厚度不得小于8毫米。'
  pair=dict(index=i,seed=seed)
  for side in (('plain','guided') if i%2==0 else ('guided','plain')):
   guard(e,j);e.ui.status(j,'板件几何考试',f'第 {i+1}/4 题')
   started=time.monotonic()
   prompt=design107.SPEC+json.dumps([goal,req,skill['text'] if side=='guided' else ''],ensure_ascii=False)
   raw=brain.ask(talk.ChatHandle(j),lambda *a:None,prompt,None,1200)
   valid=ok=False
   try:
    cmd=sm.parse(raw)
    parts=design107.validate(cmd['parts']);valid=True
    audit=design107.audit(parts);clearance.verify(audit,req)
    boxes=list(audit['包围盒'].values())
    xmin=min(b[0][0] for b in boxes);xmax=max(b[0][1] for b in boxes)
    top=any(abs(b[2][1]-z)<.01 and b[0][1]-b[0][0]>=w-60 and b[1][1]-b[1][0]>=h-35 for b in boxes)
    walls=all(any(b[0][0]<=x<=b[0][1] and b[2][1]-b[2][0]>=z-60 for b in boxes) for x in (xmin,xmax))
    ok=cmd['op']=='build' and top and walls and not audit['问题'] and all(min(p[1:4])>=8 for p in parts)
   except (ValueError,TypeError,KeyError,OverflowError):pass
   pair[side]=dict(ok=ok,valid=valid,ms=round(1000*(time.monotonic()-started)))
  pairs.append(pair)
 return pairs

