"""Per-stage observations. Only semantic summaries transfer to new boards."""
import math
from collections import Counter
import numpy as np
from tankdesk import DELTA
def tile(p):
 return int(p[0]//48),int(p[1]//48)
def sector(p):
 return '上中下'[min(2,int(p[1]//208))]+'左中右'[min(2,int(p[0]//208))]
class Board:
 def __init__(self,level):
  self.level=level;self.cells={};self.misses=Counter();self.danger=Counter()
  self.visits=Counter();self.last=None;self.base=None;self.next_scan=0;self.changes=0
  self.trail=[];self.bans={}
 def update(self,im,t,p):
  if p and tile(p)!=self.last:
   self.last=tile(p);self.visits[self.last]+=1;self.trail=(self.trail+[self.last])[-8:]
  if t<self.next_scan:return
  self.next_scan=t+.095
  a=np.asarray(im,dtype=np.int16)[2::4,2::4]
  r,g,b=a.transpose(2,0,1)
  masks=[(r>126)&(r<197)&(g>46)&(g<112)&(b<72)&(r-g>48),
         (r>130)&(r<220)&(abs(r-g)<6)&(abs(g-b)<6),
         (r>225)&(g>125)&(g<215)&(b<60)]
  seen={}
  for tag,mask,cut in zip(('砖','钢','星'),masks,(14,19,9)):
   for y,x in zip(*np.nonzero(mask.reshape(13,6,13,6).sum((1,3))>=cut)):
    cell=int(x),int(y)
    if tag=='星':
     if y<10:continue
     if self.base and cell!=self.base:continue
     self.base=cell
    seen[cell]=tag
  for cell in list(self.cells):
   if cell not in seen:
    self.misses[cell]+=1
    if self.misses[cell]>=2:
     del self.cells[cell];self.changes+=1
  for cell,value in seen.items():
   self.cells[cell]=value;self.misses[cell]=0
 def at(self,p):
  if min(p)<0 or max(p)>=624:return '界'
  return self.cells.get(tile(p))
 def line(self,p,key,length,body=False):
  x,y=p;dx,dy=DELTA[key]
  for t in range(20 if body else 23,int(length)+1,8):
   for w in ((-14,14) if body else (0,)):
    a=self.at((x+dx*t+dy*w,y+dy*t+dx*w))
    if a:return a,t
  return None,length
 def context(self,p,t):
  return {'已访格数':len(self.visits),'近期格':self.trail[-4:],'风险区域':self.danger.most_common(3),
   '短程障碍':{k:self.line(p,k,78,True) for k in DELTA},'卡住':[k for (c,k),v in self.bans.items() if c==tile(p) and t<v]}


class Evidence:
 def __init__(self):
  self.events=[];self.recent=[];self.anchor=None;self.stalls=0
 def observe(self,t,board,pos,foes,shots,action,mode):
  if not pos:self.anchor=None;return
  from tankvision import clearance
  near=min((math.dist(p,pos) for p in foes),default=999)
  closing=min((d for p,v in shots.items() for eta,d in [clearance(p,v,pos)] if 0<eta<.22),default=999)
  blocked=False
  if not self.anchor or self.anchor[0]!=action or math.dist(self.anchor[1],pos)>10 or action=='停':
   self.anchor=action,pos,t
  elif t-self.anchor[2]>.15:
   board.bans[(tile(pos),action)]=t+.8;blocked=True
   self.stalls+=1;self.anchor=None
  self.recent=[r for r in self.recent if t-r[0]<.4]+[(t,pos,near,closing,blocked,mode)]
 def lost(self,t,board,delta,ended):
  rows=[r for r in self.recent if t-r[0]<.35]
  labels=[]
  if delta:
   if any(r[3]<23 for r in rows):labels.append('来弹交汇')
   if any(r[2]<50 for r in rows):labels.append('近敌')
   if any(r[4] for r in rows):labels.append('受阻')
   if not rows:labels.append('失锁')
  elif ended:labels.append('有余命结束')
  if not labels:labels=['未明']
  point=rows[-1][1] if rows else None
  if point and delta:board.danger[sector(point)]+=1
  self.events.append(dict(level=board.level,zone=sector(point) if point else '未知',
    flags=labels,loss=delta,mode=rows[-1][-1] if rows else '无'))
  self.recent.clear();self.anchor=None

