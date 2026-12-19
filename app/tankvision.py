"""Rendered pixels and visible text only. Board coordinates are canvas pixels."""
import io,base64,time,re
import numpy as np
from PIL import Image
import tankdesk as game
from desktop import Halt

# Detached canvas downsamples the visible surface. No game variables or events.
FRAME="""() => new Promise(resolve=>requestAnimationFrame(stamp=>{
 const src=document.querySelector('canvas'),hud=document.querySelector('#hud');
 if(!src || !hud || !hud.offsetWidth || !src.offsetWidth || src.width!==624 || src.height!==624){resolve(null);return}
 const dst=document.createElement('canvas'); dst.width=dst.height=312;
 const g=dst.getContext('2d');g.imageSmoothingEnabled=false;g.drawImage(src,0,0,312,312);
 const end=document.querySelector('#btnGo');
 resolve([stamp,hud.innerText,end && end.offsetWidth?document.body.innerText.slice(-200):'',dst.toDataURL().split(',')[1]]);
}))"""
class Camera:
 def __init__(self,page):
  self.page=page
  self.page.set_default_timeout(1300)
  self.watch=self.page.locator('body')
 def get(self):
  if self.page.is_closed() or self.page.url!=game.URL:raise Halt('游戏窗口已改变。')
  data=self.watch.evaluate('(body)=>Promise.race([('+FRAME+')(),new Promise(r=>setTimeout(()=>r(null),650))])')
  if not data:raise Halt('游戏画面暂停或不可见。')
  stamp,text,end,encoded=data
  hud=list(map(int,re.findall(r'\d+',text)))
  if len(hud)!=5 or hud[1]<1:raise Halt('关卡计分栏不可用。')
  image=Image.open(io.BytesIO(base64.b64decode(encoded))).convert('RGB')
  return stamp/1000,hud,end,image

def centers(mask,n,r,threshold):
 ys,xs=np.nonzero(mask)
 found=[]
 while len(xs)>=threshold and len(found)<n:
  b=r if r>4 else 4
  cols=(312+b-1)//b
  bins=np.bincount((ys//b)*cols+xs//b)
  cell=bins.argmax()
  if bins[cell]<max(1,threshold//6):break
  x=(cell%cols+.5)*b;y=(cell//cols+.5)*b
  group=(abs(xs-x)<=r)&(abs(ys-y)<=r)
  if group.sum()>=threshold:
   u,v=int(np.median(xs[group])),int(np.median(ys[group]))
   group=(abs(xs-u)<=r)&(abs(ys-v)<=r)
   found.append((u*2+1,v*2+1))
  xs,ys=xs[~group],ys[~group]
 return found

def detect(image):
 a=np.asarray(image,dtype=np.int16)
 r,g,b=a.transpose(2,0,1)
 me=centers((g>100)&(g-r>55)&(g-b>48),1,13,60)
 foes=centers((r>173)&(r-g>79)&(abs(g-b)<19),12,13,55)
 shots=centers((r>247)&(abs(g-187)<7)&(abs(b-187)<7),20,5,6)
 return me[0] if me else None,foes,shots


import math
class Tracker:
 """One-to-one association with age, motion and axis gates, in canvas px/sec."""
 def __init__(self):
  self.prev=None
 def step(self,t,points,fast=True):
  old=self.prev;self.prev=t,list(points)
  if not old or not 0<t-old[0]<.115:return {}
  dt=t-old[0];edges=[]
  for a in old[1]:
   for b in points:
    dx=b[0]-a[0];dy=b[1]-a[1];d=math.hypot(dx,dy)
    if fast and (d<3 or min(abs(dx),abs(dy))>2 or not 170<d/dt<1250):continue
    if not fast and d>350*dt+6:continue
    cost=abs(d-520*dt) if fast else d
    edges.append((cost,a,b,dx,dy))
  used=set();out={}
  for _,a,b,dx,dy in sorted(edges):
   if a in used or b in out:continue
   used.add(a)
   if fast:
    if abs(dx)>abs(dy):dy=0
    else:dx=0
   out[b]=(round(dx/dt),round(dy/dt))
  return out

def clearance(p,velocity,q):
 """Closest approach to q over the next quarter second."""
 x,y=p;u,v=velocity
 t=max(0,min(.25,((q[0]-x)*u+(q[1]-y)*v)/max(1,u*u+v*v)))
 return t,math.hypot(q[0]-x-t*u,q[1]-y-t*v)

