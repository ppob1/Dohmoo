"""Track a visually distinctive object without sending every frame to a model."""
import time,re,math
import numpy as np
from PIL import Image
import desktop as d, watchview, pulseview
def request(s):
 return re.fullmatch(r'(?:请|帮我)?(?:跟踪目标|追踪目标|跟踪移动目标|连续跟踪)[，, ：:]*([^。！？]{1,42})[。！？ ]*',s)
class Track:
 def __init__(self,im,box):
  self.size=im.size
  x,y,r,b=box
  self.pos=((r+x)/2,(b+y)/2);self.v=(0,0);self.lost=0;self.relocks=0
  self.scale=max(1,math.ceil(max(self.size)/730))
  self.radius=max(9,min(120,min(r-x,b-y)*.47))
  h,s,v=np.asarray(im.crop(box).convert('HSV')).transpose(2,0,1)
  mask=(s>110)&(v>95)
  ys,xs=np.indices(h.shape)
  weight=np.exp(-((xs/(r-x)-.5)**2+(ys/(b-y)-.5)**2)*14)
  bins=np.bincount(h[mask],weights=weight[mask],minlength=256)
  if bins.sum()<9:raise ValueError('no distinct color')
  self.hue=int(sum(np.roll(bins,i) for i in range(-5,6)).argmax())
  self.minimum=max(6,min(80,int(mask.sum()*.09/self.scale**2)))
 def step(self,im):
  if im.size!=self.size:raise ValueError('resized')
  x,y=self.pos;vx,vy=self.v;w,h=self.size
  reach=int(max(78,3*self.radius)*(1+self.lost))
  if self.lost<3:box=max(0,int(x)-reach),max(0,int(y)-reach),min(w,int(x)+reach),min(h,int(y)+reach)
  else:box=(0,0,w,h)
  f=im.crop(box)
  z=self.scale
  if z>1:f=f.resize((max(1,f.width//z),max(1,f.height//z)),Image.Resampling.NEAREST)
  hue,s,v=np.asarray(f.convert('HSV')).transpose(2,0,1)
  dy,dx=np.nonzero((np.abs((hue.astype('int16')-self.hue+128)%256-128)<13)&(s>102)&(v>85))
  xx=dx*z+box[0];yy=dy*z+box[1]
  if len(xx)>=self.minimum:
   binw=max(6,int(self.radius*.65));cols=w//binw+1
   keys=yy//binw*cols+xx//binw
   count=np.bincount(keys);ids=np.flatnonzero(count>=max(3,count.max()*.18))
   if len(ids):
    cx=(ids%cols+.5)*binw;cy=(ids//cols+.5)*binw
    ranks=count[ids]/(1+((cx-x-vx)**2+(cy-y-vy)**2)/max(40,2*self.radius)**2) if self.lost<3 else count[ids]
    a=int(ranks.argmax());mask=(abs(xx-cx[a])<=self.radius)&(abs(yy-cy[a])<=self.radius)
    if mask.sum()>=self.minimum:
     p,q=int(np.median(xx[mask])),int(np.median(yy[mask]))
     self.v=(0,0) if self.lost else (.35*vx+.65*(p-x),.35*vy+.65*(q-y))
     self.relocks+=int(self.lost>0);self.lost=0;self.pos=(p,q)
     return self.pos
  self.lost+=1;self.v=(0,0)
def acquire(j,status,im,goal):
 box=pulseview.choose(j,status,im,goal,moving=True)
 if not box:
  larger=im.resize((int(im.width*1.4),int(im.height*1.4)),Image.Resampling.BICUBIC)
  b=pulseview.choose(j,status,larger,goal+'（仔细看小图标）',moving=True)
  if b:box=tuple(int(x/1.4) for x in b)
 if box:
  try:return Track(im,box)
  except ValueError:pass
def run(e,j,goal):
 from scenememo import key
 j.chat=True;j.strict_visual=True;j.visual_agent=True
 status=lambda a,b:e.ui.status(j,a,b)
 anchor=key(j);track=None;deadline=time.monotonic()+20;last=0;attempt=0;n=hits=0;pos=None
 while time.monotonic()<deadline:
  j.await_voice();im,rect=watchview.frame(e,j)
  if key(j)!=anchor:raise d.Halt('窗口变化，已停止跟踪。')
  if not track or track.lost>6:
   attempt+=1
   if attempt>4:break
   track=acquire(j,status,im,goal);pos=None
   if not track:raise d.Halt('没有锁定颜色明显的目标。')
   continue
  pos=track.step(im);n+=1;hits+=int(pos is not None)
  if time.monotonic()-last>.28:
   last=time.monotonic()
   status('跟踪中 · F8 停止',f'窗口像素 {pos}' if pos else '正在重新定位')
  j.wait(.035)
 j.tracking=(hits,n,attempt)
 if not hits:raise d.Halt('未能持续定位。')
 return f'跟踪 {n} 帧，定位到 {hits} 帧。'+(f'最后的窗口内位置 {pos}。' if pos else '最后已失去目标。')

