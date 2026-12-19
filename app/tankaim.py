"""Visible-pixel fire control. No movement plan, navigation or knowledge of the game engine."""
import math
from tankdesk import DELTA

def line(im,p,direction,length):
    # Classify a short line of pixels along the current bore.
    x,y=p
    dx,dy=DELTA[direction]
    for t in range(24,int(length),5):
        u,v=x+dx*t,y+dy*t
        if not (2<u<621 and 53<v<676):return '边界'
        r,g,b=im.getpixel((u,v))
        if 127<r<193 and 47<g<110 and 23<b<73 and r-g>50:return '砖墙'
        if r>130 and abs(g-r)<6 and abs(b-g)<6:return '钢墙'
        if r>230 and 128<g<212 and b<51 and v>628:return '基地'
    return '可见'

def sights(im,p,targets):
    x,y=p
    options=[]
    for u,v in targets:
        dx,dy=u-x,v-y
        if abs(dx)>abs(dy):side,dist,d=abs(dy),abs(dx),'右' if dx>0 else '左'
        else:side,dist,d=abs(dx),abs(dy),'下' if dy>0 else '上'
        if side>19 or dist<24:continue
        wall=line(im,p,d,dist-20)
        if wall=='可见':options.append((dist+side*2,d))
    return min(options)[1] if options else None

def steer(im,pos,targets,choice):
    key,fire=choice[:2]
    if fire and len(choice)>4 and choice[4] is True and pos:
        direct=sights(im,pos,targets)
        if direct and direct!=key:return [direct,True],True
    return [key,fire],False

def feedback(row,state,pos):
    delta=round(math.dist(pos,row['xy'])) if pos else None
    row['result']={'分差':state[0]-row['hud'][0],'生命差':state[2]-row['hud'][2],'位移':delta,
       '反馈':'失锁' if not pos else '移动受阻' if row['choice'][0]!='停' and delta<9 else '已观察'}

 
class Incoming:
    """Match visible pink projectiles between frames. Only sidestep on a closing trajectory."""
    def __init__(self):
        self.last=[];self.reset()
    def reset(self):
        self.last=[];self.until=0;self.key=None
    def step(self,im,pos,now,permit):
        import numpy as np
        a=np.asarray(im)[52:676:3,::3]
        ys,xs=np.where((a[:,:,0]==255)&(a[:,:,1]==187)&(a[:,:,2]==187))
        dots=[]
        while len(xs)>=4 and len(dots)<12:
            group=(abs(xs-xs[0])<4)&(abs(ys-ys[0])<4)
            if group.sum()>=4:dots.append((int(xs[group].mean()*3),52+int(ys[group].mean()*3)))
            xs,ys=xs[~group],ys[~group]
        prev,self.last=self.last,dots
        if not permit or not pos:
            self.until=0;return None
        if self.until>now:return self.key
        x,y=pos
        risks=[]
        for u,v in dots:
            near=min(prev,key=lambda a:math.dist(a,(u,v)),default=None)
            if not near:continue
            dx,dy=u-near[0],v-near[1]
            if not 4<math.hypot(dx,dy)<55 or min(abs(dx),abs(dy))>3:continue
            vert=abs(dy)>abs(dx)
            side,front,vel=(x-u,y-v,dy) if vert else (y-v,x-u,dx)
            if 0<front/vel<6 and abs(front)<190 and abs(side)<29:
                risks.append((abs(front),vert,side))
        if not risks:return None
        _,vert,side=min(risks)
        opts=('右','左') if vert else ('下','上')
        for d in (opts if side>=0 else opts[::-1]):
            if line(im,pos,d,49)=='可见':
                self.key=d;self.until=now+.125;return d
