"""Short-time spectral reference for optional on-device voice filtering."""
import numpy as np
def features(samples):
    a=np.asarray(samples,float)
    if a.ndim!=1 or len(a)<6000 or not np.isfinite(a).all():return
    frames=np.lib.stride_tricks.sliding_window_view(a,480)[::160][:700]
    power=np.abs(np.fft.rfft(frames*np.hanning(480),512))**2
    cuts=np.round(700*(np.exp(np.linspace(np.log(1+100/700),np.log(1+7600/700),33))-1)/31.25).astype(int)
    mel=np.stack([power[:,x:y].mean(axis=1) for x,y in zip(cuts,cuts[1:])],axis=1)
    energy=mel.sum(axis=1)
    mel=mel[energy>np.max(energy)*.04]
    if len(mel)<14:return
    # Limit the contribution of quiet bands to avoid matching the noise floor.
    v=np.log(mel+mel.mean(axis=1,keepdims=True)*.025+1e-12)
    v-=v.mean(axis=1,keepdims=True)
    return v/(1e-9+np.linalg.norm(v,axis=1,keepdims=True))
def code(samples):
    x=features(samples)
    if x is None:return
    centers=x[np.linspace(0,len(x)-1,24).astype(int)].copy()
    for _ in range(5):
        ids=np.argmax(x@centers.T,axis=1)
        for k in np.unique(ids):
            v=x[ids==k].mean(axis=0)
            centers[k]=v/(1e-9+np.linalg.norm(v))
    return centers.round(5).tolist()
def score(x,refs):
    sim=np.max(x@np.concatenate(refs).T,axis=1)
    return float(np.mean(sim))

