"""A damped capillary surface for the glass panel. No desktop pixel reads."""
import math,time
import numpy as np
from PySide6.QtGui import QImage

class Surface:
    def __init__(self,w,h):
        self.size=(w,h)
        self.pitch=1.0 if h<100 else 2.2
        self.n=math.ceil(w/self.pitch);self.m=math.ceil(h/self.pitch)
        self.z=np.zeros((self.m+2,self.n+2),np.float32)
        self.vel=np.zeros_like(self.z)
        self.x=np.arange(self.n,dtype=np.float32)[None,:]+.5
        self.y=np.arange(self.m,dtype=np.float32)[:,None]+.5
        self.point=None;self.last=time.monotonic()-1/60
        self.frame=np.zeros((self.m,self.n,4),np.uint8)
        self.image=QImage(self.frame.data,self.n,self.m,4*self.n,QImage.Format_RGBA8888)
        self.light=(self.x/self.n-.55)*.6 + (self.y/self.m-.5)*.72
    def _deposit(self,u,v,drag):
        # Sweep a soft brush along the pointer segment, preserving curved wakes.
        a,b=self.point or (u,v)
        d=math.hypot(u-a,v-b)
        if self.point is None or d>92:
            a,b=u,v;d=0
        speed=min(1,d/11)
        n=max(1,math.ceil(d/4))
        radius=(10+3*speed)/self.pitch
        power=(.20 if self.point is None else min(.245,.026*d))+.12*drag
        self.point=(u,v)
        if power<.002:return
        for k in range(n):
            t=(k+1)/n
            x=a+(u-a)*t;y=b+(v-b)*t
            subx=slice(max(0,int(x-2.8*radius)),min(self.n,int(x+2.8*radius)+1))
            suby=slice(max(0,int(y-2.8*radius)),min(self.m,int(y+2.8*radius)+1))
            xx=(self.x[:,subx]-x)/radius;yy=(self.y[suby,:]-y)/radius
            q=xx*xx+yy*yy
            # A depression with displaced fluid accumulating along its shoulders.
            self.vel[1:-1,1:-1][suby,subx]-=(power/n)*(1-q*.8)*np.exp(-q*.76)
    def update(self,x,y,drag=0):
        now=time.monotonic()
        dt=min(.038,max(.006,now-self.last));self.last=now
        self._deposit(x/self.pitch,y/self.pitch,drag)
        z=self.z;vel=self.vel
        steps=max(1,round(dt*120))
        for _ in range(steps):
            for f in (z,vel):
                f[:,0]=f[:,1];f[:,-1]=f[:,-2];f[0]=f[1];f[-1]=f[-2]
            h=z[1:-1,1:-1];v=vel[1:-1,1:-1]
            # Surface restoration, capillary propagation and viscosity.
            v*=.937
            v+=.134*(z[2:,1:-1]+z[:-2,1:-1]+z[1:-1,2:]+z[1:-1,:-2]-4*h)
            v+=.099*(vel[2:,1:-1]+vel[:-2,1:-1]+vel[1:-1,2:]+vel[1:-1,:-2]-4*v)
            v-=.009*h
            h+=v
        # Shade a silver-blue reflection field using the displaced normals.
        dx=(z[1:-1,2:]-z[1:-1,:-2])*2.4
        dy=(z[2:,1:-1]-z[:-2,1:-1])*2.4
        slope=dx*.58+dy*.82
        curvature=(dx*dx+dy*dy)
        bent=self.light+1.1*slope+.14*h
        band=np.exp(-((bent-.16)*5.1)**2)-np.exp(-((self.light-.16)*5.1)**2)
        # Opposing broad sky reflection and a thin, curved strip of light.
        spec=np.exp(-((slope+.22*self.light-.25)*5.4)**2)
        ribbon=np.exp(-((bent+.29)*13)**2)
        shine=np.clip(.83*spec+.46*band+.85*ribbon+.56*slope,-1,1)
        strength=np.clip(.42*np.abs(h)+.65*curvature+.86*np.abs(slope),0,1)
        a=np.clip(strength*(.28+.40*np.abs(shine)),0,.79)
        self.frame[:,:,3]=a*255
        self.frame[:,:,0]=np.clip(88+176*shine+dx*23,4,255)
        self.frame[:,:,1]=np.clip(158+128*shine-dx*26,16,255)
        self.frame[:,:,2]=np.clip(215+100*shine,39,255)

