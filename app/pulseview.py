"""RAM-only focused observation. No input actions. The model picks its own region."""
import time,json,re
from PIL import Image,ImageChops
import visualqueue,brain,watchview,desktop as d
def choose(j,status,im,goal,moving=False):
 prompt='用户要连续跟踪「'+goal+'」。找出对应的固定数值栏。返回最小矩形，包含标签及数字，避开相邻栏。只返回归一化到0至1000的JSON数组[x1,y1,x2,y2]。找不到返回[]。'
 if moving:prompt='定位画面中的「'+goal+'」。只框物体本身，不包含旁边的物体。返回归一化到0至1000的JSON数组[x1,y1,x2,y2]。找不到返回[]。'
 raw=brain.ask(j,status,prompt,brain.scaled(im),96)
 try:
  coords=json.loads(raw.strip().removeprefix(chr(96)*3+'json').strip(chr(96)).strip())
  if isinstance(coords,list) and len(coords)==1:coords=coords[0]
  if isinstance(coords,dict):coords=coords.get('bbox_2d') or coords.get('bbox') or coords.get('box') or [coords[k] for k in ['x1','y1','x2','y2']]
  if not isinstance(coords,list):return
  a,b,c,d=coords
 except (KeyError,ValueError,TypeError):return
 if not all(type(x) is int for x in (a,b,c,d)) or not (0<=a<c<=1000 and 0<=b<d<=1000 and (c-a)*(d-b)<=160000):return
 w,h=im.size
 x,y=(a+c)*w/2000,(b+d)*h/2000
 dx=max(10 if moving else 40,(c-a)*w/2000+6);dy=max(10 if moving else 20,(d-b)*h/2000+4)
 return max(0,int(x-dx)),max(0,int(y-dy)),min(w,int(x+dx)),min(h,int(y+dy))
class Pulse:
 def __init__(self,box,size):
  self.box=box;self.size=size;self.last=self.candidate=None
 def different(self,a,b):
  if a is None:return True
  diff=ImageChops.difference(a,b).convert('L')
  return sum(diff.histogram()[40:])>=max(5,diff.width*diff.height//1400)
 def sample(self,im):
  if im.size!=self.size:raise ValueError('geometry changed')
  tile=im.crop(self.box).convert('RGB')
  if not self.different(self.last,tile):self.candidate=None;return
  if self.last is not None and self.different(self.candidate,tile):
   self.candidate=tile;return
  self.last=tile;self.candidate=None
  return tile
def read(j,status,tile,goal):
 w,h=tile.size
 scale=max(1,min(2,192/w,96/h))
 im=tile.resize((int(w*scale),int(h*scale)),Image.Resampling.LANCZOS)
 return brain.ask(j,status,'这是一个数值区域，读出「'+goal+'」的当前值，只输出数字。若看不清或目标不符，返回?。',im,12,on_delta=lambda _:None)

def request(s):
 return re.fullmatch(r'(?:请|帮我)?(?:持续读数|监测数值|盯住数字|跟踪数值|盯住数值|持续观察数值|盯住(?=得分|生命|分数|敌人|进度))[，, ：:]*([^。！？]{1,48})[。！？ ]*',s)
def run(e,j,focus,seconds=20):
 from concurrent.futures import ThreadPoolExecutor
 from scenememo import key
 j.chat=True;j.strict_visual=True;j.visual_agent=True
 status=lambda a,b:e.ui.status(j,a,b)
 im,rect=watchview.frame(e,j);context=key(j)
 def capture():
  img,r=watchview.frame(e,j)
  if key(j)!=context or r!=rect or im.size!=img.size:raise d.Halt('窗口已变，放弃旧区域。')
  return img
 names=list(dict.fromkeys(x.strip() for x in re.split('[、，,和及与]',focus) if x.strip()))
 if not 1<=len(names)<=3:raise d.Halt('一次可看一到三个数值。')
 areas={}
 for name in names:
  box=choose(j,status,im,name)
  if not box:
   box=choose(j,status,capture(),name+'（只看界面文字标签和对应的当前值）')
  if not box:raise d.Halt('未定位到「'+name+'」的固定数值栏，请指定屏幕上的名称。')
  for prev in areas.values():
   a,b,c,g=prev.box;x,y,r,h=box
   overlap=max(0,min(c,r)-max(a,x))*max(0,min(g,h)-max(b,y))
   if overlap>.65*min((c-a)*(g-b),(r-x)*(h-y)):raise d.Halt('两个数值的位置重叠，请用更明确的标签。')
  areas[name]=Pulse(box,im.size)
 until=time.monotonic()+seconds
 values={k:[] for k in names};pending={};future=None
 j.visual_stats={'frames':0,'reads':0,'stale':0}
 with ThreadPoolExecutor(max_workers=1) as pool:
  while time.monotonic()<until:
   j.await_voice()
   img=capture();j.visual_stats['frames']+=1
   for k,area in areas.items():
    tile=area.sample(img)
    if tile is not None:pending[k]=tile
   if future and future.done():
    ans=(future.result() or '').strip();future=None
    area=areas[active]
    if area.different(source,img.crop(area.box)) or not re.fullmatch(r'\d{1,15}',ans):
     j.visual_stats['stale']+=1
    elif not values[active] or values[active][-1]!=ans:
     values[active].append(ans)
     status('正在读数 · F8 停止','  '.join(k+' '+v[-1] for k,v in values.items() if v))
   if not future and pending:
    active=next(iter(pending));source=pending.pop(active)
    if not areas[active].different(source,img.crop(areas[active].box)):
     j.visual_stats['reads']+=1
     future=pool.submit(visualqueue.attempt,read,j,1.5,lambda *a:None,source,active)
   j.wait(.042)
 capture()
 if not any(values.values()):raise d.Halt('没有可核对的数值。')
 return '。'.join(k+('曾观察到 '+' → '.join(v[-8:]) if v else '没有稳定读数') for k,v in values.items())

