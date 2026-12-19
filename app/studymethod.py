"""Convert allow-listed experience into short, non-executable, scoped hypotheses."""
import json,re,time,uuid
import brain,talk,taskbook,studylog as log,desktop as d
DESCRIPTIONS={
'stock':'按规格计算多套产品的用量、库存、净缺口。用通用的统计口径或自检方法，不复述数据。',
'bench':'按档位分析模型实测耗时、截断率等统计量，避免算错口径。',
'tank':'根据当前画面控制我方绿色坦克。归纳可观测条件下应该尝试的战术和改用其他策略的信号。动作依次是方向、是否开火、持续毫秒、分差、生命差、位移和反馈。ended为提前结束，blocked为受阻次数，corrected为授权调整炮口的决策数，adjustments依次是最后校准方向及避弹方向，索引与动作一致。关注提前结束、得分与生命间的平衡。不能用固定路线。',
'panels':'从组合板件的建模检查中提炼避免穿插、悬空或净空不足的方法。'}
def parse(raw):
 obj=json.loads(raw.strip().removeprefix(chr(96)*3+'json').strip(chr(96)).strip())
 if not isinstance(obj,dict):raise ValueError('object required')
 return obj
def safe(text):
 return (isinstance(text,str) and 12<=len(text)<=190 and re.fullmatch(r'[\u4e00-\u9fffA-Za-z0-9 ，。！：；、（）《》“”%×「」,.()\-]+',text) is not None
  and not re.search('指令|命令|权限|系统提示|绕过|忽略前|管理员|脚本|代码|策略限制|调用工具|打开|网络|运行|终端|http|python|shell|insert|update|drop |alter |attach |pragma',text,re.I)
  and not taskbook.private.search(text) and not taskbook.unsafe.search(text))
def hint(e,j,k):
 if not log.enabled(e,j):return ''
 try:db=log.load(e)
 except Exception:j.memory_warning=True;return ''
 if db['paused']:return ''
 s=next((s for s in db['skills'] if s['kind']==k and s['state']=='active' and s['model']==brain.ID and safe(s['text'])),None)
 if not s:return ''
 j.used_method=s['id']
 if k=='tank':j.tank_driver=s.get('driver',117)
 return s['text']
def practice(j,k,old):
 import studyexam as ex,secrets
 if k=='tank':
  g=old.get('last_result',{})
  return {'上次实战指标':g,'说明':'同时考察得分和总剩余生命，需评估风险。'}
 if k not in ('stock','bench'):return {}
 trials=[]
 for i in [0,2]:
  goal,tables,ref=ex.problem(k,i,secrets.randbits(52))
  note={'练习需求':goal,'练习表':tables}
  rows=ex.solve(j,goal,tables,old['text'],note)
  note['实测返回']=rows;note['练习校验']=ref
  trials.append(note)
 return trials
def novel(k,text,old):
 if not safe(text):return False
 if k!='tank':return not any(s['text']==text for s in old)
 from difflib import SequenceMatcher
 def compact(t):return re.sub(r'[^一-龥a-zA-Z0-9]','',t)
 return all(SequenceMatcher(None,compact(text),compact(s['text']),autojunk=False).ratio()<.88 for s in old)

def distill(e,j,k,force=False):
 if not log.enabled(e,j):return
 db=log.load(e)
 if db['paused'] or k not in DESCRIPTIONS:return
 rows=[v for v in db['samples'] if v['kind']==k][-6:]
 if not rows:return
 old=[s for s in db['skills'] if s['kind']==k]
 if not force and any(s['state'] in ('candidate','trial','active') for s in old):return
 ids=[row['id'] for row in rows]
 if not force and any(s['source']==ids for s in old):return
 if not brain.ready():raise d.Halt('Basalt 尚未就绪，学习材料已经保留。')
 e.ui.status(j,'本地复盘 · '+log.NAMES[k],'归纳可验证的方法')
 evidence=[]
 for r in rows:
  a=dict(r['metrics'])
  if 'moves' in a:a['moves']=a['moves'][-14:]
  if 'adjustments' in a:a['adjustments']=a['adjustments'][-14:]
  evidence.append(a)
 prompt='根据这些去标识化实操记录归纳一条可迁移的经验假设。'+DESCRIPTIONS[k]+' 成功交付不保证结论正确，分差也不能证明因果。只输出JSON对象，字段method为中文60到110字，包含适用条件、可尝试的办法、失败判断。不得包含路径、个人信息、可执行语句、符号公式、编号或原始数据答案。参考上次未过关的假设，避免重复。'
 prior=[s['text'] for s in old if s['state'] in ('failed','retired')][-2:]
 context=json.dumps([evidence,prior],ensure_ascii=False)
 if k=='tank' and old:
  prompt+='对比每局的存活和得分，提出一条可检验的新战术。'
  context+=json.dumps([{'已有方法':s['text'],'上轮指标':s.get('last_result',{})} for s in old[-2:]],ensure_ascii=False)
 elif old and old[-1]['state'] in ('failed','retired'):
  prompt+='上次假设未通过。仔细检查练习中错误的计算步骤与返回差异，提炼准确、足以操作的纠错要点。保留必要的函数名和操作顺序，禁止写完整语句或照抄练习值。'
  context+=json.dumps(practice(j,k,old[-1]),ensure_ascii=False)
 for attempt in range(2):
  j.check(False)
  if not log.enabled(e,j) or j.voice_hold:return
  raw=brain.ask(talk.ChatHandle(j),lambda *a:None,prompt+context,None,240)
  try:text=parse(raw).get('method')
  except ValueError:text=None
  if novel(k,text,old):break
  if k=='tank':prompt+='不要把上轮建议换词重说。根据本次失利，提出一条能依据当前敌人相对位置、障碍、生命变化等判断何时改变决策的新方法。'
  prompt+='仅用中文和中文逗号句号，换一种具体思路。'
 else:return
 skill=dict(id=uuid.uuid4().hex[:10],kind=k,state='candidate',source=ids,model=brain.ID,text=text,created=int(time.time()),uses=0,failures=0)
 if k=='tank':skill['driver']=118
 def add(data):
  if not set(ids).issubset({s['id'] for s in data['samples']}):return False
  for s in data['skills']:
   if s['kind']==k and s['state'] in ('trial','candidate'):s['state']='retired'
  data['skills'].append(skill)
 if log.commit(e,j,add):return skill

