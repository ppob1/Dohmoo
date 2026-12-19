"""Local skill lifecycle and paired evaluation. Only qualifying methods enter active context."""
import re,time,uuid
import studyexam as exam,studymethod as sm,studylog as log,desktop as d
def run_exam(e,j,k):
 state=log.load(e)
 if state['paused']:raise d.Halt('学习已暂停。')
 options=[m for m in state['skills'] if m['kind']==k and m['state'] in ('candidate','trial','active')]
 if not options:return log.NAMES[k]+'没有待测方法'
 skill=next((s for s in reversed(options) if s['state']!='active'),options[-1])
 report=exam.sitting(e,j,skill)
 def register(db):
  current=next((s for s in db['skills'] if s['id']==skill['id']),None)
  if not current or current!=skill:return False
  g=report['grade']
  passed=g['passed']
  if not passed:
   current['state']='failed'
  elif current['state']=='candidate' and k!='tank':current['state']='trial'
  else:
   for prev in db['skills']:
    if prev['kind']==k and prev['state']=='active':prev['state']='retired'
   current['state']='active';current['failures']=0
  report['after']=current['state'];current['last_result']=g;current['last_exam']=report['id']
  db['exams'].append(report)
 if not log.commit(e,j,register):raise d.Halt('学习状态变化，未采纳本轮结果。')
 j.last_exam=report
 g=report['grade']
 return log.NAMES[k]+('中位分' if k=='tank' else f"共{g['count']}题，正确数")+f" {g['base']} → {g['guided']}，"+labels[report['after']]
labels={'candidate':'候选','trial':'待复试','failed':'未通过','active':'已启用','retired':'已停用'}
def current(db,k):
 return next((v for v in reversed(db['skills']) if v['kind']==k and v['state'] in ('active','trial','candidate')),None)
def cycle(e,j,k):
 # At most one new hypothesis per invocation. Never hunt for a passing seed.
 db=log.load(e);s=current(db,k)
 if s and s['state']=='active':return log.NAMES[k]+'已有生效方法'
 if not s:s=sm.distill(e,j,k,force=True)
 if not s:return log.NAMES[k]+'暂无可用候选'
 result=run_exam(e,j,k)
 if j.last_exam['after']=='trial':
  exam.guard(e,j);result+='。复试'+run_exam(e,j,k)
 return result
def overview(e):
 db=log.load(e)
 summary='已暂停' if db['paused'] else '已开启'
 enabled=[log.NAMES[s['kind']] for s in db['skills'] if s['state']=='active']
 return f"学习{summary}，{len(db['samples'])}条样本，{len(db['exams'])}次考试。启用方法 "+('、'.join(enabled) or '暂无')
def train_tank(e,j,continuous=False):
 import tankstudy
 j.study_kind=None
 try:return tankstudy.train(e,j,continuous)
 finally:j.study_kind=None

def handle(e,j,s):
 cmd=s.replace(' ','').rstrip('。！')
 m=re.fullmatch(r'(?:请|帮我)?(持续训练|连续训练|专项训练|自主训练|训练)坦克(?:大战)?',cmd)
 if m:return train_tank(e,j,m[1] in ('持续训练','连续训练'))
 if re.fullmatch(r'(?:请|帮我)?(?:停止|暂停)(?:训练坦克(?:大战)?|坦克(?:大战)?训练)',cmd):
  return '持续训练已停止。'
 s=s.replace('坦克大战','坦克') if re.search('学习|考试|停用技能',s) else s
 m=re.fullmatch(r'(?:请|帮我)?(能力考试|复盘学习|自主学习|学习状态|查看学习记录|暂停学习|恢复学习|停用技能)(?:[ ，,：:]*(备料|性能|坦克|建模))?[。！ ]*',s)
 if not m:return
 op,name=m.groups()
 if not log.enabled(e,j):raise d.Halt('请先在设置中开启本机记忆。')
 if op in ('学习状态','查看学习记录'):return overview(e)
 if op in ('暂停学习','恢复学习','停用技能'):
  if op=='停用技能' and not name:raise d.Halt('请指定要停用的类别。')
  def update(db):
   if op!='停用技能':db['paused']=op=='暂停学习'
   else:
    if name=='坦克':db.pop('tank_draft',None)
    for v in db['skills']:
     if log.NAMES[v['kind']]==name and v['state'] in ('active','trial','candidate'):
      v['state']='retired';v['reason']='手动停用'
  if not log.commit(e,j,update,admin=True):raise d.Halt('未更新学习状态。')
  return overview(e)
 db=log.load(e)
 if db['paused']:raise d.Halt('学习已暂停。如需继续，请说恢复学习。')
 if name=='坦克':
  import tankstudy as ts
  if op=='能力考试':return ts.describe(ts.validate(e,j)['rows'])
  if op=='自主学习':return train_tank(e,j)
  if op=='复盘学习':
   idea=ts.propose(e,j,db)
   if not idea:return '没有可提炼的新方法。'
   report=ts.examine(e,j,idea,ts.current(db))
   return '坦克分关对照完成，'+labels[report['after']]
 keys=[k for k in sm.DESCRIPTIONS if name==log.NAMES[k]] if name else [k for k in sm.DESCRIPTIONS if k!='tank' or op=='复盘学习']
 results=[]
 for k in keys:
  if k=='tank':continue
  if op=='能力考试':results.append(run_exam(e,j,k))
  elif op=='自主学习':results.append(cycle(e,j,k))
  else:
   idea=sm.distill(e,j,k,force=not current(db,k)) if not current(db,k) else None
   if idea:results.append(log.NAMES[k]+'已提炼新候选')
 return '。'.join(results) or '没有可提炼的新记录。'

def after(e,j,k,ok,schedule=True):
 sample=log.record(e,j,k,ok)
 if not sample:return
 used=sample['using']
 if used and schedule:
  def score(db):
   for s in db['skills']:
    if s['id']!=used or s['state']!='active':continue
    s['uses']+=1
    # Delivery failure is a conservative review trigger, not evidence of causation.
    failure=not ok or (k=='tank' and sample['metrics'].get('score',0)==0)
    s['failures']=s['failures']+1 if failure else 0
    if s['failures']>=2:s['state']='retired';s['reason']='连续两次未交付或零分'
  log.commit(e,j,score)
 if schedule and k in sm.DESCRIPTIONS and log.enabled(e,j) and not j.voice_hold:
  import schoolidle
  schoolidle.schedule(e,j,k)
 return sample

