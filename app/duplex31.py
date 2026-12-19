"""Narrow, reversible Chinese actions and renewed loudspeaker-reference matching."""
import time
import numpy as np
import identity,accent

# Exact utterances only. No general text, clicks, confirmations, passwords,
# dictation, parameterized tasks or free-form command prefixes here.
QUICK={'打开记事本','打开微信','打开浏览器','打开计算器','打开资源管理器',
       '显示编号','隐藏编号','暂停','停','停下','停一下','停止','停止操作','关闭语音','关闭麦克风'}
# Only stop phrases can be added without allowing new actions.
QUICK.update({'等一下','停止执行','不要了','停下来','打住','别动','停手','停止控制'})
def quick(text,name,required):
    if '?' in text or '？' in text:return False
    t=text.strip('，。！ ,.!')
    called,cmd=identity.addressed(t,name) if name else (False,t)
    clean=accent.repair(cmd)
    if required and not called:
        from actions import stop_phrase
        if not stop_phrase(clean) and clean not in ('关闭语音','关闭麦克风'):return False
    return clean in QUICK

def playback(x,speaker):
    """Re-check an abruptly changed direct path before a residual can trigger Silero.

    Existing acoustic.clean has a fast path when a direct reflection has been
    learned. During its hold window a gain/delay change can leave a full copy of
    the assistant in the mic signal. Require a near-exact match with its *actual*
    playback PCM before replacing the residual; unrelated speakers pass through.
    """
    base=speaker.echo(x)
    if getattr(speaker,'mic_blocks',None) and not getattr(speaker,'direct',None):
        # Only reject weak steady low-frequency hum or heavily cancelled residuals.
        power=float(base@base)
        if 0<power<len(base)*.014**2:
            spectrum=np.abs(np.fft.rfft(base*np.hanning(len(base))))**2
            if sum(spectrum[1:9])>.53*sum(spectrum) or power<.24*float(x@x):
                return np.zeros_like(base)
    prior=getattr(speaker,'direct',None)
    if not prior or time.monotonic()-prior[1]>=.78 or not getattr(speaker,'ref',None):return base
    energy=float(x@x)
    if energy<.00052 or float(base@base)<.005*energy:return base
    n=len(x)
    samples=np.pad(np.concatenate(speaker.ref.copy()),(n,n))
    acc=np.r_[0.,np.cumsum(samples*samples,dtype=np.float64)]
    powers=np.maximum(acc[n:]-acc[:-n],1e-10)
    dot=np.correlate(samples,x,mode='valid')
    quality=(dot*dot)/(powers*energy)
    at=int(np.argmax(quality))
    if quality[at]<.985 or powers[at]<.01*energy:return base
    gain=float(dot[at]/powers[at])
    if not .008<=abs(gain)<=4:return base
    result=x-gain*samples[at:at+n]
    if float(result@result)>=float(base@base):return base
    if quality[at]>.9999:
        speaker.direct=(gain,time.monotonic(),len(samples)-2*n-at)
    return np.zeros_like(x) if float(result@result)<n*1e-6 else result

class Gap:
    """After a callback overflow, never stitch two unrelated command fragments."""
    def __init__(self):
        self.seq=None;self.waiting=False
    def broken(self,seq,overflow):
        broken=overflow or (self.seq is not None and self.seq+1!=seq)
        self.seq=seq
        if broken:self.waiting=True;self.quiet=0
        return broken
    def discard(self,vad,block):
        if not self.waiting:return False
        # Retain *only* the VAD to identify the end of a damaged utterance.
        vad.accept_waveform(block)
        self.quiet=0 if vad.is_speech_detected() else self.quiet+1
        if not vad.empty() or self.quiet>=16:
            vad.reset();self.waiting=False
        return True



def competing(speaker):
    """High residual activity during multipath playback. A caution flag, not voice ID."""
    levels=getattr(speaker,'noise_samples',None)
    path=getattr(speaker,'room',None)
    if not path or time.monotonic()-path[1]>3 or not levels or len(levels)<24:return False
    values=sorted(levels.copy())
    low=values[len(values)//10]
    middle=values[len(values)//2]
    upper=values[3*len(values)//4]
    return middle>max(.006,1.18*low) and upper>max(.012,1.65*low)

def interrupted_stop(text):
    """In competing speech, tolerate one leading syllable for stops only."""
    s=accent.repair(text).strip('，,。 ！!')
    if s[:1] in ('不','别','没','莫','勿','否','请','难','想','要','未','能','可','还','说','念','读','再','免','应','禁','先','等'):return False
    return len(s)>=3 and s[1:] in ('停一下','停下来','暂停','停止','别动','停止操作')
