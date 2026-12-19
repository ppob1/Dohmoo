import sys
from dohmoo_config import path as config_path
"""Persistent local model only. Every waveform is synthesized on demand."""
import subprocess,threading,json,struct,os,atexit
from pathlib import Path
class Local:
    def __init__(self):
        self.proc=None;self.ready=False;self.lock=threading.RLock();self.dead=False
        atexit.register(self.close)
    def close(self):
        self.dead=True
        p=self.proc;self.proc=None;self.ready=False
        if p:
            try:
                if p.poll() is None:p.kill()
                p.wait(timeout=1)
            except OSError:pass
    def load(self):
        with self.lock:
            if self.dead:raise InterruptedError
            if self.ready and self.proc and self.proc.poll() is None:return
            self.ready=False
            p=subprocess.Popen([str(config_path('tts_python',sys.executable)),'-I','-X','utf8',str(Path(__file__).with_name('speech_worker.py'))],creationflags=subprocess.CREATE_NO_WINDOW,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            self.proc=p
            if self.dead:p.kill();raise InterruptedError
            timer=threading.Timer(40,p.kill);timer.daemon=True;timer.start()
            try:
                if p.stdout.read(4)!=b'RDY1':raise RuntimeError('本机中文音色初始化失败')
                self.ready=True
            finally:timer.cancel()
    def pcm(self,name,text,speed):
        import numpy as np
        with self.lock:
            self.load()
            p=self.proc;timer=threading.Timer(20,p.kill);timer.daemon=True;timer.start()
            try:
                p.stdin.write(json.dumps([name,text,speed]).encode()+b'\n');p.stdin.flush()
                n=struct.unpack('<I',p.stdout.read(4))[0]
                if not 0<n<=16*1024*1024:raise ValueError('没有可读的中文内容')
                data=p.stdout.read(n)
                if len(data)!=n:raise IOError
                return np.frombuffer(data,dtype='<f4')
            finally:timer.cancel()
