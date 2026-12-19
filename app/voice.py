from pathlib import Path
import sys,os,queue,threading as th,time
from collections import deque
from dohmoo_config import MINI
sys.path.insert(0,str(MINI/'deps'))
import numpy as np
import sounddevice as sd
import sherpa_onnx as so
import duplex31
folder=MINI/'sherpa-onnx-paraformer-zh-small-2024-03-09'
def devices():
    return [(i,d['name']) for i,d in enumerate(sd.query_devices()) if d['max_input_channels']>0 and d['hostapi']==0]
def preferred():
    return ''  # use the system default until a user selects a microphone
def input_id(name):
    if not name:return int(sd.default.device[0])
    return next((i for i,n in devices() if name==n),-1)
class Recognizer:
    def __init__(self):
        self.model=so.OfflineRecognizer.from_paraformer(paraformer=str(folder/'model.int8.onnx'),tokens=str(folder/'tokens.txt'),num_threads=4)
        cfg=so.VadModelConfig()
        cfg.silero_vad.model=str(MINI/'silero_vad.onnx')
        cfg.silero_vad.threshold=.43
        cfg.silero_vad.min_speech_duration=.090
        cfg.silero_vad.min_silence_duration=.48
        cfg.silero_vad.max_speech_duration=18
        self.vad=so.VoiceActivityDetector(cfg,buffer_size_in_seconds=35)
        # A second, earlier endpoint is advisory. Only a short, complete,
        # reversible command can bypass the normal sentence endpoint.
        cfg.silero_vad.min_silence_duration=.29
        self.early=so.VoiceActivityDetector(cfg,buffer_size_in_seconds=35)
        self.quick=True;self.candidate=True;self.nickname=duplex31.identity.DEFAULT
        self.follow=0;self.active=False;self.pre=deque(maxlen=12);self.parts=[]
    def reset(self):
        self.follow=0;self.active=False;self.vad.reset();self.early.reset();self.candidate=True;self.pre.clear();self.parts=[];self.last_voice=[]
    def recognize(self,a):
        v=np.nan_to_num(np.asarray(a,dtype=np.float32))
        peak=np.max(np.abs(v))
        if peak<.001:return ''
        s=self.model.create_stream()
        s.accept_waveform(16000,v*(.85/peak))
        self.model.decode_stream(s)
        return s.result.text.strip()
    def feed(self,block,notify,preview=False):
        if self.follow and not self.active:self.follow-=1
        self.vad.accept_waveform(block)
        on=self.vad.is_speech_detected()
        if on and not self.active:
            self.parts=list(self.pre);self.last_voice=[]
            notify('speech',None)
        self.pre.append(block)
        if preview and not on and self.active:self.last_voice=self.parts
        if preview:
            if on:
                self.parts.append(block)
                if 0<len(self.parts)<=340 and (len(self.parts)==14 or len(self.parts)%20==0):
                    part=self.recognize(np.concatenate(self.parts))
                    if part:notify('partial',part)
            else:self.parts=[]
        self.active=on
        if self.quick and self.candidate and self.vad.empty():
            self.early.accept_waveform(block)
            if not self.early.empty():
                audio=self.early.front.samples
                self.early.pop();self.candidate=False
                if on and 1500<len(audio)<48000:
                    text=self.recognize(audio)
                    if self.follow and preview and 10<len(self.parts)<110:
                        # The VAD can trim the first consonant of a second,
                        # closely spaced utterance. Two longer windows must
                        # agree before recovering a harmless label overlay.
                        if len(text)==4 and text.endswith('编号') and text!='显示编号' and not getattr(self,'focus_name',''):
                            extended=np.concatenate(self.parts)
                            if self.recognize(extended)==self.recognize(extended[:-2048])=='显示编号':
                                text='显示编号';audio=extended
                    if duplex31.quick(text,self.nickname,getattr(self,'focus_name','')):
                        pad=list(self.pre)[-5:]
                        self.reset();self.follow=20
                        for sample in pad:
                            self.vad.accept_waveform(sample)
                            self.early.accept_waveform(sample)
                            self.pre.append(sample)
                        self._deliver(audio,text,notify,preview)
                        return
        while not self.vad.empty():
            audio=self.vad.front.samples
            self.vad.pop()
            self.early.reset();self.candidate=True;self.follow=0
            self._deliver(audio,None,notify,preview)
    def _deliver(self,audio,text,notify,preview):
        if preview:notify('decoding',None)
        if text is None:
            text=self.recognize(audio)
            if preview and text.startswith(('成','看','查','改城','部队改')) and 3<=len(text)<=16:
                buf=getattr(self,'last_voice',[])
                if 12<len(buf)<135:
                    longer=np.concatenate(buf)
                    import retarget
                    text=retarget.relisten(text,lambda pad:self.recognize(np.pad(longer,(pad,1600))))
        self.last_voice=[]
        if preview and getattr(self,'gate',None) and not self.gate(audio,text,notify):return
        if getattr(self,'focus_name',''):
            import nearfield
            text=nearfield.focus(audio,text,self.focus_name,self.recognize,getattr(self,'check_focus',None))
        notify('heard',text)
class Mic:
    def __init__(self,callback):
        import myvoice
        self.profile=myvoice.Profile();self.enrolling=False;self.nickname=''
        self.callback=callback;self.duplex=None
        self.rec=None;self.epoch=0;self.lock=th.Lock()
        self.enabled=False
    def gate(self,a,t,notify):
        import myvoice
        from actions import stop_phrase
        if self.enrolling:
            notify('sample',(myvoice.enrollment(a),t));return False
        import identity,accent
        command=identity.addressed(t,self.nickname)[1] if self.nickname else t
        if self.profile.enabled and not stop_phrase(accent.repair(command)) and command not in ('关闭语音','关闭麦克风','结束聆听','停止聆听'):
            if not self.profile.accept(a):
                notify('unrecognized',None);return False
        return True
    def check_focus(self,segment):
        # A mixed utterance may contain a louder command by a second speaker.
        # Recheck the actual foreground command, without replacing the full gate.
        if not self.profile.enabled:return True
        import myvoice
        return self.profile.accept(segment)
    def warm(self):
        with self.lock:
            if self.rec is None:
                try:self.rec=Recognizer()
                except Exception:pass
    def start(self,device=None):
        self.epoch+=1
        self.enabled=True
        th.Thread(target=self._worker,args=(self.epoch,device),daemon=True).start()
    def stop(self):
        self.enabled=False;self.epoch+=1
    def _worker(self,token,device):
        def valid():return self.enabled and token==self.epoch
        def emit(k,val):
            if valid():self.callback(k,val,token)
        with self.lock:
            if not valid():return
            try:
                if self.rec is None:self.rec=Recognizer()
                if not valid():return
                self.rec.reset();self.rec.gate=self.gate;self.rec.check_focus=self.check_focus
                import ambient
                reduce=ambient.Reduce()
                q=queue.Queue(maxsize=48);gap=duplex31.Gap();seq=0
                def receive(data,frames,t,status):
                    nonlocal seq
                    seq+=1
                    if not valid():return
                    if q.full():
                        try:q.get_nowait()
                        except queue.Empty:pass
                    try:q.put_nowait((seq,bool(getattr(status,'input_overflow',False)),data[:,0].copy()))
                    except queue.Full:pass
                with sd.InputStream(samplerate=16000,channels=1,dtype='float32',blocksize=512,device=device,callback=receive,latency='low') as stream:
                    emit('listening',None)
                    n=0
                    while valid():
                        try:serial,overflow,part=q.get(timeout=.1)
                        except queue.Empty:
                            n+=1
                            if not stream.active or n>15:raise RuntimeError('麦克风无数据，请切换设备')
                            continue
                        n=0
                        if gap.broken(serial,overflow):
                            self.rec.reset();reduce=ambient.Reduce()
                            emit('gap',None)
                        if self.duplex:part=duplex31.playback(part,self.duplex)
                        if getattr(self,'denoise',True):part=reduce(part,self.rec.active or bool(self.duplex and time.monotonic()-self.duplex.last<.85))
                        level=float(np.sqrt(np.mean(part**2)))
                        emit('volume',float(min(1,level*22)))
                        if gap.discard(self.rec.vad,part):continue
                        self.rec.quick=not self.enrolling
                        self.rec.nickname=self.nickname
                        self.rec.focus_name=self.nickname if getattr(self,'requireName',False) and not self.enrolling else ''
                        self.rec.feed(part,emit,preview=True)
                        # Refresh ducking only while VAD still observes live speech.
                        if serial%9==0 and self.rec.active and self.duplex and self.duplex.playing:
                            emit('sustain',None)
            except Exception as e:emit('mic_error',str(e)[:100])
