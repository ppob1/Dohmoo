"""Optional approximate voice filter. Never use as authentication."""
from pathlib import Path
import numpy as np,os,json,win32crypt,voicepatch
PHRASES=['今天阳光很好，我想出去走一走','请帮我打开微信窗口看看','你好，我想听听你的建议','慢慢来，先看清楚再操作']
def vector(samples):
    audio=np.asarray(samples,dtype=float)
    if len(audio)<6000 or np.max(abs(audio))<.002:return
    f=np.lib.stride_tricks.sliding_window_view(audio,640)[::200]
    level=np.mean(f*f,axis=1)
    f=f[level>np.max(level)*.018][:450]
    if len(f)<17:return
    f=f-f.mean(axis=1,keepdims=True)
    cor=np.fft.irfft(abs(np.fft.rfft(f,1280))**2)
    cor=cor[:,46:235]/(cor[:,0:1]+1e-10)
    ok=cor.max(axis=1)>.35
    if ok.sum()<8:return
    lag=cor[ok].argmax(axis=1)+46
    lf=np.log(16000/lag)
    pitch=np.median(lf)
    power=abs(np.fft.rfft(np.diff(f,axis=1)*np.hanning(639),640))**2
    cuts=np.round(700*(np.exp(np.linspace(np.log(1+100/700),np.log(1+7100/700),25))-1)/25).astype(int)
    bands=np.stack([power[:,x:y].mean(axis=1) for x,y in zip(cuts,cuts[1:])],axis=1)
    cep=np.log(bands+bands.mean(axis=1,keepdims=True)*.00025+1e-14)@np.cos(np.pi/24*(np.arange(24)[:,None]+.5)*np.arange(1,15))/12
    return np.r_[pitch,cep.mean(axis=0),cep.std(axis=0)]
def dist(a,b):
    if a is None or b is None:return 100
    x=np.asarray(a)-np.asarray(b)
    return float(np.sqrt((x[0]*2.6)**2+np.sum(x[1:15]**2)*.48+np.sum(x[15:]**2)*.76))
class Example(list):
    """Enrollment features only. No waveform retained."""
def enrollment(samples):
    a=np.asarray(samples,float)
    if a.ndim!=1 or not np.isfinite(a).all() or np.mean(abs(a)>.997)>.02:return
    clean=vector(a)
    if clean is None:return
    result=Example(clean);result.noise=[]
    for i,level in enumerate((.036,.11,.205)):
        rng=np.random.default_rng(8841+i)
        v=vector(a+level*a.std()*rng.normal(size=len(a)))
        if v is None:return
        result.noise.append(v.tolist())
    result.code=voicepatch.code(a)
    if result.code is None:return
    return result
def unpack(data):
    sets=[data] if isinstance(data,list) else data['sets']
    if len(sets) not in (1,4) or any(np.shape(group)!=(4,29) or not np.isfinite(group).all() for group in sets):raise ValueError()
    return sets
class Profile:
    def __init__(self,folder=None):
        self.file=Path(folder or Path(__file__).parent)/'voiceprint.bin'
        self.vectors=[];self.variants=[];self.codes=[];self.enabled=False;self.error=False
        if self.file.exists():
            try:
                data=json.loads(win32crypt.CryptUnprotectData(self.file.read_bytes(),None,None,None,1)[1])
                self.vectors,*self.variants=unpack(data)
                if isinstance(data,dict) and 'codes' in data:
                    if np.shape(data['codes'])!=(4,24,32) or not np.isfinite(data['codes']).all():raise ValueError()
                    self.codes=data['codes']
            except Exception:self.vectors=[];self.error=True
    def save(self,v):
        if len(v)!=4:raise ValueError()
        values=np.array(v).tolist()
        groups=[values]
        if all(isinstance(x,Example) for x in v):
            groups.extend([[sample.noise[i] for sample in v] for i in range(3)])
        payload=dict(sets=groups)
        if len(groups)>1:payload['codes']=[x.code for x in v]
        unpack(payload)
        data=win32crypt.CryptProtectData(json.dumps(payload).encode(),'Speaker',None,None,None,1)
        t=self.file.with_suffix('.tmp')
        t.write_bytes(data);os.replace(t,self.file);self.vectors=values;self.variants=groups[1:];self.codes=payload.get('codes',[]);self.error=False
    def forget(self):
        self.file.unlink(missing_ok=True);self.vectors=[];self.variants=[];self.codes=[];self.enabled=False;self.error=False
    def accept(self,a):
        x=vector(a)
        if not self.codes:return self.matches(x)
        if x is None or not self.vectors:return False
        center=np.median(self.vectors,axis=0)
        if abs(x[0]-center[0])>.28:return False
        y=voicepatch.features(a)
        if y is None:return False
        score=voicepatch.score(y,self.codes)
        # A uniform enrollment can resemble other speakers with the same timbre.
        # Keep the global filter mandatory unless enrollment varies substantially.
        cohesion=np.median([voicepatch.score(np.asarray(c),[u for k,u in enumerate(self.codes) if k!=n]) for n,c in enumerate(self.codes)])
        floor=max(.915,cohesion-.025)
        spread=np.median([dist(v,center) for v in self.vectors])
        if score<floor:return False
        if self.matches(x):return True
        if spread<.45:return False
        return min(dist(x,np.median(group,axis=0)) for group in [self.vectors]+self.variants)<min(1.45,3.05*spread)
    def matches(self,x):
        if not self.vectors or x is None:return False
        center=np.median(self.vectors,axis=0)
        limit=np.clip(np.median([dist(v,center) for v in self.vectors])*1.85,.57,.95)
        if dist(x,center)<limit and abs(x[0]-center[0])<.30:return True
        if abs(x[0]-center[0])>.18:return False
        for group in self.variants:
            avg=np.median(group,axis=0)
            if dist(x,avg)<min(limit,.81) and sorted(dist(x,v) for v in group)[1]<1.04:return True
        return False

