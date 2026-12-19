"""Estimate multiple delayed components of our own playback, block by block."""
import numpy as np,time
def reference(x,y,owner):
    # Estimate a room response over multiple blocks. Freeze during double talk.
    from collections import deque
    buf=getattr(owner,'mic_blocks',None)
    if buf is None:buf=owner.mic_blocks=deque(maxlen=10)
    buf.append(x.copy())
    owner.phase=(getattr(owner,'phase',0)+1)%5
    n=len(x)
    if len(buf)>=5 and owner.phase==0:
        data=np.concatenate(buf)
        m=len(data)
        v=y[max(0,len(y)-n-m-12000):len(y)-n]
        energy=float(data@data)
        if len(v)>m and energy>.004:
            length=1<<(len(v)+m-1).bit_length()
            spec=np.fft.rfft(v,length)
            norm=np.cumsum(np.r_[0.,v*v],dtype=np.float64)
            power=np.maximum(norm[m:]-norm[:-m],1e-8)
            diff=data.copy();lags=[];cols=[]
            for k in range(5):
                corr=np.fft.irfft(spec*np.fft.rfft(diff[::-1],length),length)[m-1:len(v)]
                at=int(np.argmax(np.abs(corr)))
                lag=len(v)-m-at
                if lag in lags or abs(corr[at])<.12*np.sqrt(energy*power[at]) or power[at]<.003*energy:break
                lags.append(lag);cols.append(v[at:at+m])
                A=np.stack(cols,axis=1)
                gain=np.linalg.lstsq(A,data,rcond=.01)[0]
                diff=data-A@gain
                ratio=float(diff@diff)/energy
                if ratio<.0005:break
            if len(lags)>=2 and ratio<.33 and max(abs(gain))<3:
                prior=getattr(owner,'room',None)
                if not prior or ratio<=prior[0]*1.45 or time.monotonic()-prior[1]>1.8:
                    owner.room=(ratio,time.monotonic(),list(zip(lags,gain)))
    path=getattr(owner,'room',None)
    if not path or time.monotonic()-path[1]>3.:return
    predicted=np.zeros_like(x)
    for lag,gain in path[2]:
        at=len(y)-2*n-lag
        if at<0:return
        predicted+=gain*y[at:at+n]
    pp=float(predicted@predicted)
    if pp<1e-6:predicted.fill(0)
    if float(predicted@x)<.32*pp and pp>.2*float(x@x):
        # A common device clock shift moves every reflection together. Do not
        # relearn gain from the near speaker. Require a strong independent fit.
        radius=64
        lane=np.zeros(n+2*radius,dtype=x.dtype)
        for lag,gain in path[2]:
            at=len(y)-2*n-lag-radius
            if at<0 or at+len(lane)>len(y):return
            lane+=gain*y[at:at+len(lane)]
        dots=np.correlate(lane,x,'valid')
        powers=np.cumsum(np.r_[0.,lane*lane],dtype=np.float64)
        savings=2*dots-(powers[n:]-powers[:-n])
        best=int(np.argmax(savings))
        if savings[best]<.88*float(x@x):return
        predicted=lane[best:best+n]
        owner.room=(path[0],time.monotonic(),[(lag+radius-best,gain) for lag,gain in path[2]])
    out=x-predicted
    # Estimate the residual noise floor only on the quietest frames. A short
    # release protects soft consonants following a stronger syllable.
    rms=float(np.sqrt(out@out/n))
    floor=getattr(owner,'noise_samples',None)
    if floor is None:floor=owner.noise_samples=deque(maxlen=96)
    floor.append(rms)
    if len(floor)>=5:
        low=sorted(floor)[len(floor)//5]
        # Stable stationary playback residual: preserve quieter word onsets.
        stable=len(floor)>24 and sorted(floor)[len(floor)//2]<1.18*low
        gate=min(.032,max(.0015,low*(1.8 if stable else 2.85)))
        if len(floor)>=20:
            levels=sorted(floor)
            # Sustained mixed voices during playback: suppress low energy chatter
            # before VAD. No change to speaker or wake-word checks.
            if levels[len(levels)//2]>max(.006,1.16*levels[len(levels)//10]) and levels[3*len(levels)//4]>low*1.5:
                gate=max(gate,min(.046,low*4.65))
        if rms>=gate:owner.remain=3
        elif getattr(owner,'remain',0)>0:owner.remain-=1
        else:out=np.zeros_like(x)
    return out

def clean(x,blocks,owner):
    n=len(x);xx=float(x@x)
    if not blocks or xx<1e-8:return x
    y=np.pad(np.concatenate(blocks),(n,n))
    residual=reference(x,y,owner)
    if residual is not None:return residual
    energy=np.concatenate(([0.],np.cumsum(y*y,dtype=np.float64)))
    power=np.maximum(energy[n:]-energy[:-n],1e-7)
    last=getattr(owner,'direct',None)
    if last and time.monotonic()-last[1]<.78:
        expected,ts,lag=last
        # After a clean direct match, keep the same acoustic path during double talk.
        probe=len(y)-2*n-lag
        lo=max(0,probe-520);hi=min(len(y)-n,probe+520)
        if hi>=lo:
            corr=np.correlate(y[lo:hi+n],x,mode='valid')
            reduction=2*expected*corr-expected**2*power[lo:hi+1]
            at=lo+int(np.argmax(reduction))
            if reduction[at-lo]>.999*xx:owner.direct=(expected,time.monotonic(),len(y)-2*n-at)
            if reduction[at-lo]>.035*xx:return x-y[at:at+n]*expected
            return x
    diff=x.copy();dominance=0;taps=[];alternate=None
    # Reuse a coherent multi-path estimate during overlapping speech.
    learned=getattr(owner,'path_taps',None)
    if learned:
        predicted=np.zeros_like(x)
        for lag,gain in learned:
            pos=len(y)-n*2-lag
            if 0<=pos<=len(y)-n:predicted+=gain*y[pos:pos+n]
        pp=float(predicted@predicted)
        if pp>1e-8 and float(x@predicted)>.67*pp and pp<.85*xx:
            alternate=x-predicted
    for k in range(4):
        left=float(diff@diff)
        if left<xx*.001:break
        corr=np.correlate(y,diff,mode='valid')
        score=np.abs(corr)/np.sqrt(power*left)
        at=int(np.argmax(score));match=score[at]
        if match<(.40 if not k else .31) or power[at]<.003*xx:break
        if not k:
            dominance=match
            if match<.40:return x
        gain=float(np.clip(corr[at]/power[at],-5,5))
        taps.append((len(y)-2*n-at,gain))
        diff-=y[at:at+n]*gain
        if k==0 and match>.99995 and xx>.0002:
            owner.direct=(gain,time.monotonic(),len(y)-2*n-at)
    residual=float(diff@diff)/xx
    if residual>.38 and alternate is not None and float(alternate@alternate)<left:return alternate
    if residual<.026 and xx>.001 and len(taps)>=3:owner.path_taps=taps
    if residual>.38:return x
    if residual<.095:diff*=.012
    elif dominance>.73 and residual<.23:diff*=.07
    elif dominance>.65 and residual<.33:diff*=.32
    return diff

