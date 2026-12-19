"""16 kHz mono streaming noise estimation. One half window of delay."""
import numpy as np
class Reduce:
    def __init__(self):
        self.delay=np.zeros(256);self.prev=np.zeros(256)
        self.win=np.sqrt(np.hanning(513)[:-1])
        self.tail=np.zeros(256)
        self.floor=None;self.gain=np.ones(257)
        self.frames=0;self.history=[];self.active=False
        hz=np.arange(257)*31.25
        self.eq=1/np.sqrt(1+(95/np.maximum(hz,1))**6)
    def __call__(self,block,speech=False):
        if not speech:
            self.history.append(float(np.mean(block**2)));self.history=self.history[-42:]
            if len(self.history)>=12:self.active=sorted(self.history)[len(self.history)//5]>.0015**2
        if not self.active:return block
        result=[]
        for x in np.split(block,2):
            frame=np.r_[self.prev,x];self.prev=x.copy()
            spec=np.fft.rfft(frame*self.win)
            power=np.abs(spec)**2+1e-12
            if self.floor is None:self.floor=np.minimum(power,.0008)
            rate=np.where(power<self.floor,.095,.014 if not speech else .0004)
            if self.frames<18 and not speech:rate=.15
            if self.frames==16:
                noise=self.floor[4:205]
                self.broad=bool(np.median(noise)>.33*np.mean(noise))
            self.frames+=1
            self.floor+=rate*(power-self.floor)
            ratio=power/(self.floor+1e-10)
            g=np.clip(1-2.05/np.maximum(ratio,.01),.13,1.)
            g=np.where(self.floor<.000025,1.,g)
            self.gain+=np.where(g>self.gain,.83,.51)*(g-self.gain)
            chunk=np.fft.irfft(spec*self.eq*self.gain)*self.win
            result.append(chunk[:256]+self.tail);self.tail=chunk[256:]
        self.delay,out=result[1],np.concatenate((self.delay,result[0]))
        return block if getattr(self,'broad',False) else out.astype('float32')

