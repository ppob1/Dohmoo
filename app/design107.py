"""Bounded open-design agent. Model selects rectangular solids and revises them from actual renders."""
import time,json,re,uuid,subprocess as sp,math
from pathlib import Path
from PIL import Image
import clearance
import desktop as d,brain,talk,blenddesk,outcomes
def request(s):
 return re.fullmatch(r'(?:请|帮我)?(?:自主建模|自由建模|自主设计模型|自主(?:用)?\s*Blender(?:建模|设计)?)[，,：: ]*(.{3,440})',s,re.I)
def validate(parts):
 if not isinstance(parts,list) or not 1<=len(parts)<=22:raise ValueError('parts 需要1到22项')
 names={'Overview'}
 for row in parts:
  if not isinstance(row,list) or len(row)!=9:raise ValueError('每个长方体必须含9个字段')
  name,*nums,col=row
  if not isinstance(name,str) or not re.fullmatch(r'[\w-]{1,18}',name) or name in names:raise ValueError('对象需要不同的短名称')
  names.add(name)
  if not all(type(x) in (int,float) and math.isfinite(x) and abs(x)<=4000 for x in nums):raise ValueError('尺寸与坐标须为有限数字，绝对值不超过4000')
  if min(nums[:3])<1 or not 0<=nums[-1]<=min(nums[:3])*.4:raise ValueError(name+'的尺寸或圆角不合理')
  if not isinstance(col,str) or not re.fullmatch('#?[a-fA-F0-9]{6}',col):raise ValueError('颜色格式需要六位十六进制')
  row[-1]=col.lstrip('#')
 return parts
def audit(parts):
 bounds={p[0]:[(c-w/2,c+w/2) for c,w in zip(p[4:7],p[1:4])] for p in parts}
 outer=[(min(v[i][0] for v in bounds.values()),max(v[i][1] for v in bounds.values())) for i in range(3)]
 errors=[];ground=set();touch=[]
 for n,b in bounds.items():
  if abs(b[2][0])<.02:ground.add(n)
  elif b[2][0]<0:errors.append(n+'低于地面')
  for key,other in bounds.items():
   if n<=key:continue
   span=[min(a[1],c[1])-max(a[0],c[0]) for a,c in zip(b,other)]
   if min(span)>.02:errors.append(n+'和'+key+'穿插，三个轴重叠毫米'+str(span))
   elif min(span)>=-.02 and sorted(span)[1]>.02:touch.append({n,key})
 for _ in bounds:
  for pair in touch:
   if pair&ground:ground.update(pair)
 if len(ground)<len(bounds):errors.append('悬空或未接触落地部件 '+','.join(sorted(set(bounds)-ground)))
 return {'外形毫米':[round(b-a,3) for a,b in outer],'包围盒':bounds,'问题':errors}
def write(p,obj):
 p.write_text(json.dumps(obj,ensure_ascii=False,indent=1),encoding='utf8')
def pause(j):
 end=time.monotonic()+12
 while j.voice_hold:
  if time.monotonic()>end:raise d.Halt('等待插话超时。')
  j.wait(.04,False)
 j.check(False)
def render(j,folder,parts):
 folder.mkdir(exist_ok=False);write(folder/'scene.json',parts)
 with (folder/'worker.log').open('wb') as f:
  proc=sp.Popen([str(blenddesk.BLENDER),'-b','--factory-startup','--disable-autoexec','--python-exit-code','1','-P',str(d.ROOT/'panelworker.py'),'--',str(folder)],stdout=f,stderr=sp.STDOUT,cwd=blenddesk.BLENDER.parent,creationflags=sp.CREATE_NO_WINDOW)
  until=time.monotonic()+100
  try:
   while proc.poll() is None:
    if time.monotonic()>until:raise d.Halt('Blender 构建超时。')
    j.wait(.08,False)
  finally:
   if proc.poll() is None:proc.kill();proc.wait()
 if proc.returncode or not (folder/'audit.json').exists():raise d.Halt('Blender 构建或回读失败。日志在 '+str(folder))
 return Image.open(folder/'preview.png').convert('RGB')
SPEC="""你独立负责 Blender 设计，用轴对齐的长方体组合实物。如何造型由你自主决定。只输出一个 JSON 对象。
可选工具 build 提出完整方案或替换上次方案，格式 {"op":"build","why":"设计理由","parts":[["唯一名称",宽X,深Y,高Z,中心X,中心Y,中心Z,倒角半径,"六位色码"]]}。每项是一个实体，尺寸为毫米，X向右，Y向后，平放在Z=0之上。所有实体彼此相接或落地，不能穿插。最多22件，尺寸1到4000，圆角小于最薄边40%。负Y为正面。
有实际预览图时对照需求逐项复核，尤其内部空间、接触、净空、视觉比例；错误时自行修改并重新build。满足时可选 {"op":"finish","why":"结合可见图和计算说明验收依据和局限"}。没有通过预检时没有渲染图，自行调整所有不符合的尺寸。若有板件穿插，检查出错板件的每个坐标边界。不要把恰好相等的理论净空宣称为实际装配余量。不具备条件用 {"op":"stop","why":"原因"}。不要输出代码或额外说明。"""
def run(e,j,goal):
 if not blenddesk.BLENDER.is_file() or not brain.ready():raise d.Halt('需要启动本机 Basalt 和已有 Blender。')
 j.visual_agent=True;j.study_kind='panels'
 root=blenddesk.DEST/('自主-'+uuid.uuid4().hex[:10]);root.mkdir(parents=True)
 j.project_dir=root;j.trace=[];image=None;current=None;folder=None;feedback=None
 requirements=clearance.constraints(goal);prior=outcomes.read(e,j,"panels")
 import studymethod
 tested=studymethod.hint(e,j,'panels')
 if tested:prior=prior+[tested]
 issue_types=set()
 status=lambda a,b:e.ui.status(j,a,b)
 for turn in range(8):
  pause(j)
  context={'任务':goal,'核验条件':requirements,'之前项目出现过的问题':prior,'当前方案':current,'最新检查':feedback,'过去尝试':[row['反馈'] for row in j.trace[-3:]]}
  status('自主建模',f'第 {turn+1} 轮 · F8 停止')
  raw=brain.ask(talk.ChatHandle(j),lambda *a:None,SPEC+'\n'+json.dumps(context,ensure_ascii=False),image,1350)
  pause(j)
  row={'轮次':turn+1};j.trace.append(row);done=False;stop=False
  try:
   cmd=json.loads(raw.strip().removeprefix(chr(96)*3+'json').strip(chr(96)))
   if not isinstance(cmd,dict):raise ValueError('需要 JSON 对象')
   row['决定']=cmd;op=cmd.get('op')
   if op=='build':
    parts=validate(cmd.get('parts'))
    if current==parts:raise ValueError('重复方案，未改变任何尺寸或构造')
    current=parts;feedback=audit(current)
    folder=root/f'round-{turn+1}'
    clearance.verify(feedback,requirements)
    image=None
    if feedback['问题']:
     for issue in feedback['问题']:
      for label in ['净空不足','穿插','悬空','低于地面','外形与要求不符']:
       if label in issue:issue_types.add(label)
     status('提交前发现尺寸问题','反馈给 Basalt 修改')
    else:
     status('Blender 正在构建','回读文件并渲染核对图')
     pause(j);image=render(j,folder,parts)
    row['反馈']=feedback
   elif op=='finish':
    if image is None or feedback['问题']:raise ValueError('请先通过几何检查并观察预览')
    done=True;row['反馈']='模型决定交付'
   elif op=='stop':row['反馈']='模型认为无法完成';stop=True
   else:raise ValueError('工具不存在')
  except (ValueError,OverflowError) as ex:row['反馈']=str(ex)[:240]
  write(root/'决策.json',j.trace)
  pause(j)
  if done:
   if issue_types:outcomes.save(e,j,"panels",sorted(issue_types))
   j.delivered=folder
   write(root/'交付.json',{'folder':folder.name,'说明':str(cmd.get('why',''))[:400]})
   return '模型已生成并回读检查。文件在 '+str(folder)
  if stop:break
 raise d.Halt('模型未完成验收，草稿保留在 '+str(root))

