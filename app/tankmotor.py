"""Short horizon action selection under a time-limited Basalt instruction.
No stored routes. No actuation without a valid current intent.
"""
import math
from tankmap import tile,sector
from tankdesk import DELTA
from tankvision import clearance
DIR={**DELTA,'停':(0,0)}
def along(p,k,t):
 dx,dy=DIR[k]
 return p[0]+dx*t,p[1]+dy*t
def ray(p,q):
 x,y=p;u,v=q
 if abs(u-x)>abs(v-y):return ('右' if u>x else '左'),abs(u-x),abs(v-y)
 return ('下' if v>y else '上'),abs(v-y),abs(u-x)
def potential(board,p,foes,ev,focus):
 best=0;direct=None
 for q in foes:
  key,r,s=ray(p,q)
  if r<20:continue
  vx,vy=ev.get(q,(0,0))
  lead=min(.2,r/920)
  pred=(q[0]+lead*vx,q[1]+lead*vy)
  error=min(s+7,ray(p,pred)[2])
  weight=1.25 if q==focus else 1
  barrier=board.line(p,key,r-23)[0] if s<48 else None
  if barrier in ('钢','星','界'):continue
  score=weight*(2.8 if error<=18 else 1.35*math.exp(-error/50))/(1+r/410)
  if barrier:score*=.38
  if score>best:
   best=score;direct=key if error<20 and s<40 else None
 return best,direct

class Motor:
 def __init__(self):
  self.key='停';self.facing=None;self.switch=0;self.corrections=0;self.dodges=0
  self.was_risk=False;self.next_plan=0;self.guide=None
 def choose(self,t,board,p,foes,ev,shots,intent):
  wish,fire,mode,focus=intent
  if mode=='直':return [wish,fire]
  if focus and foes:focus=min(foes,key=lambda f:math.dist(f,focus))
  danger=any(0<dt<.245 and sep<29 for a,v in shots.items() for dt,sep in [clearance(a,v,p)])
  here,bore=potential(board,p,foes,ev,focus)
  stalled=getattr(board,'stalled',0)>1.1 and mode in ('攻','守') and not bore
  if stalled and t>=self.next_plan:
   self.guide=explore(board,p,foes,fire,t);self.next_plan=t+.12
  options=[]
  for k,(dx,dy) in DIR.items():
   # Simulate the same short time interval for all legal inputs, including braking.
   obstacle,dist=board.line(p,k,60,True) if k!='停' else (None,0)
   travel=min(42,max(0,dist-19)) if k!='停' else 0
   q=along(p,k,travel)
   value=0
   if k==wish:value+=.9
   if stalled and k==self.guide:value+=2.65
   if k==self.key and t-self.switch<.09:value+=.46
   if k!='停' and travel<9:value-=1.35
   if board.bans.get((tile(p),k),0)>t:value-=1.75
   if tile(q)!=tile(p):value-=.07*min(6,board.visits[tile(q)])
   if sector(q)!=sector(p):value-=.12*board.danger[sector(q)]
   aim,_=potential(board,q,foes,ev,focus)
   if fire:
    value+=aim*(1.55 if mode=='攻' else 1.05)
    if bore and (k==bore or (k=='停' and self.facing==bore)):
     value+=1.9+here
     if self.facing==bore and k=='停':value+=1.3
    if obstacle=='砖' and k==wish:value+=1.55
   if mode=='守' and board.base:
    a,b=board.base;star=(a*48+24,b*48+24)
    value+=(math.dist(p,star)-math.dist(q,star))*.018
   for f in foes:
    r=math.dist(q,f)
    if r<82:value-=(82-r)*(.075 if mode=='攻' else .11)
    if r<220:
     _,ahead,side=ray(q,f)
     if side<21 and ahead>35 and not (fire and bore):value-=.75
   risk=0
   for a,v in shots.items():
    # Closest approach during the maneuver and after stopping.
    dt,sep=clearance(a,(v[0]-dx*travel/.12,v[1]-dy*travel/.12),p)
    if dt>.12:sep=math.dist(q,(a[0]+.12*v[0],a[1]+.12*v[1]))
    far=clearance((a[0]+.12*v[0],a[1]+.12*v[1]),v,q)[1]
    risk+=max(0,31-sep)*.78+max(0,26-far)*.28
   options.append((value-risk,k))
  key=max(options)[1]
  if key!=self.key:self.key=key;self.switch=t
  if danger and key!=wish and not self.was_risk:self.dodges+=1
  self.was_risk=danger
  if key!='停':
   if key==bore and self.facing!=key and key!=wish:self.corrections+=1
   self.facing=key
  return [key,fire]


def explore(board,p,foes,fire,t):
 """Find an adjacent step toward an observed firing lane by weighted search over visible cells."""
 import heapq
 source=tile(p);todo=[(0,source,'')];seen=set()
 pick=(1e9,None)
 while todo:
  cost,cell,first=heapq.heappop(todo)
  if cell in seen or cost>min(8,pick[0]):continue
  seen.add(cell)
  x,y=cell
  if first:
   mid=x*48+24,y*48+24
   for f in foes:
    k,r,side=ray(mid,f)
    if side>27 or r<75:continue
    wall=board.line(mid,k,r-22)[0]
    if wall in ('界','星','钢'):continue
    val=cost+.003*r+side*.024+int(bool(wall))
    if val<pick[0]:pick=val,first
  for k,(dx,dy) in DELTA.items():
   nextcell=x+dx,y+dy
   if nextcell in seen or not (0<=x+dx<13 and 0<=y+dy<13):continue
   obstacle=board.cells.get(nextcell)
   if obstacle and (obstacle!='砖' or not fire):continue
   price=1+1.25*int(bool(obstacle))+.22*min(5,board.visits[nextcell])
   if board.bans.get((cell,k),0)>t:price+=3
   heapq.heappush(todo,(cost+price,nextcell,first or k))
 return pick[1]
