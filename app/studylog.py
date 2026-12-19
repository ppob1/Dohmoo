"""Per-user, local, encrypted training records. Store only allow-listed derived events."""
import time,threading,re,uuid,json,math
from pathlib import Path
import desktop as d,taskhistory
LOCK=threading.RLock()
NAMES={'tank':'坦克','stock':'备料','bench':'性能','panels':'建模','work':'通用表格'}
def path(e):return e.book.path.with_name('academy-109.bin')
def default():return {'schema':1,'samples':[],'skills':[],'exams':[],'paused':False}
def load(e):
 with LOCK:
  p=path(e)
  if not p.exists():return default()
  if p.stat().st_size>8_000_000:raise d.Halt('学习库过大，已保留原文件。')
  rows=taskhistory.read_blob(p)
  if len(rows)!=1 or not isinstance(rows[0],dict) or rows[0].get('schema')!=1:raise d.Halt('学习库版本不匹配，原记录已保留。')
  return rows[0]
def enabled(e,j):
 return getattr(j,'remember',False) and getattr(e.ui,'remember',True) and not getattr(j,'exam',False)
def commit(e,j,fn,admin=False):
 with LOCK:
  j.check(False)
  if not enabled(e,j) or j.voice_hold:return False
  db=load(e)
  if db['paused'] and not admin:return False
  if fn(db) is False:return False
  db['samples']=db['samples'][-480:];db['exams']=db['exams'][-120:]
  keep=[s for s in db['skills'] if s['state'] in ('active','trial','candidate')]
  old=[s for s in db['skills'] if s['state'] not in ('active','trial','candidate')]
  db['skills']=old[-36:]+keep
  if len(taskhistory.packed(db))>5_500_000:raise d.Halt('学习记录超出上限，本次未保存。')
  j.check(False)
  if not enabled(e,j) or j.voice_hold:return False
  taskhistory.write_blob(path(e),[db]);return True
def clear(e):
 with LOCK:path(e).unlink(missing_ok=True)
def domain(goal):
 if re.search('缺料|备料|库存|缺口|补货|还需采购',goal):return 'stock'
 if re.search('截断|预热|耗时|推理档位|吞吐|延迟',goal):return 'bench'
 return 'work'
def summarize(j,kind,ok):
 result={'delivered':bool(ok)}
 if kind=='tank':
  hud=getattr(j,'game_stats',None)
  if hud and len(hud)==5:
   result.update(score=hud[0],level=hud[1],lives=hud[2],remaining=hud[3])
  m=getattr(j,'metrics',{})
  if m.get('engine')==128 and hud:
   import copy
   result.update(copy.deepcopy({k:m[k] for k in ('engine','steps','elapsed','frames','hits','applied','stale','fps','p95','lag_ms','blocked','corrected','dodged','ended','stages','events','clears','won') if k in m}))
   return result
  moves=getattr(j,'game_history',[])
  result.update(steps=len(moves),elapsed=getattr(j,'metrics',{}).get('elapsed',0),stale=getattr(j,'metrics',{}).get('stale',0))
  steps=[]
  for r in moves[-40:]:
   a=r['choice'];v=r.get('result',{})
   steps.append([a[0] if a[0] in ('上','下','左','右','停') else '?',bool(a[1]),a[2],v.get('分差'),v.get('生命差'),v.get('位移'),v.get('反馈') if v.get('反馈') in ('已观察','失锁','移动受阻') else None])
  result['moves']=steps
  if getattr(j,'metrics',{}).get('engine')==118:
   result['adjustments']=[[v if v in ('上','下','左','右') else None for v in (r.get('校准'),r.get('避弹'))] for r in moves[-40:]]
  m=getattr(j,'metrics',{})
  for key in ('engine','ended','dodged','permits','corrected','aim_frames','blocked','lag_ms','frames','hits'):
   if type(m.get(key)) in (int,bool):result[key]=m[key]
 elif kind=='panels':
  attempts=[]
  for r in getattr(j,'trace',[]):
   fb=str(r.get('反馈',''))
   attempts.append([k for k in ['尺寸','净空不足','外形与要求不符','穿插','悬空','低于地面','圆角','重复方案','模型决定交付'] if k in fb])
  result['checks']=attempts
 else:
  action=[]
  for r in getattr(j,'work_trace',[])[-24:]:
   tool=r.get('tool',{});op=tool.get('op')
   if op not in ('read','query','inspect','excel','report','finish','stop'):op='other'
   features=[k for k in ('group by','left join','join','coalesce','median','sum','case','count','round','order by','having','where','distinct','nullif') if k in str(tool.get('sql','')).lower()]
   failures=[] if r['ok'] else [k for k in ('常量','保留','缺失','比较','格式','数字','syntax','ambiguous','no such','预览','未读取') if k in str(r['result'])]
   action.append([op,bool(r['ok']),features,failures])
  result['operations']=action
  result['readback']=bool(ok and any(r[0]=='excel' and r[1] for r in action))
 return result
def record(e,j,kind,ok):
 if kind not in NAMES or not enabled(e,j):return
 row=dict(id=uuid.uuid4().hex[:12],at=int(time.time()),kind=kind,using=getattr(j,'used_method',None),metrics=summarize(j,kind,ok))
 def append(db):db['samples'].append(row)
 if commit(e,j,append):j.study_id=row['id'];return row

