"""Passive samples. Read only the local Basalt timing lines and native Windows counters."""
import ctypes as C,math,re,time,threading
from pathlib import Path
from dohmoo_config import LOG
PAIR=re.compile(rb'\bdone\s+pp=[^\n]*?\s([\d.]+)t/s\s+tg=\d+\s+([\d.]+)t/s')
def parse(buf):
    found=PAIR.findall(buf)
    if not found:return
    try:pp,tps=map(float,found[-1])
    except ValueError:return
    return tps,pp
def cpu_times():
    a,b,c=(C.c_uint64() for _ in range(3))
    if not C.windll.kernel32.GetSystemTimes(C.byref(a),C.byref(b),C.byref(c)):return None
    return a.value,b.value+c.value
class GPU:
    def __init__(self):
        self.lib=C.CDLL('nvml.dll',winmode=0x800)
        self.h=C.c_void_p()
        if self.lib.nvmlInit_v2():raise OSError
        if self.lib.nvmlDeviceGetHandleByIndex_v2(0,C.byref(self.h)):
            self.close();raise OSError
    def sample(self):
        pair=(C.c_uint*2)()
        if not self.lib.nvmlDeviceGetUtilizationRates(self.h,C.byref(pair)):return pair[0]
    def close(self):self.lib.nvmlShutdown()
class Monitor:
    def __init__(self):
        self.stop=threading.Event();self.values=(None,None,None,None,0)
        self.thread=threading.Thread(target=self.loop,daemon=True,name='Basalt stats')
        self.thread.start()
    def loop(self):
        try:gpu=GPU()
        except (OSError,AttributeError):gpu=None
        prev=cpu_times();last=None;stamp=0;tps=pp=None
        try:
            while not self.stop.is_set():
                cur=cpu_times();cpu=util=None
                if prev and cur and cur[1]>prev[1]:
                    cpu=max(0,min(100,round(100-100*(cur[0]-prev[0])/(cur[1]-prev[1]))))
                prev=cur
                if gpu:util=gpu.sample()
                try:
                    st=LOG.stat();tag=st.st_mtime_ns,st.st_size
                    if tag!=last:
                        with LOG.open('rb') as f:
                            start=max(0,st.st_size-(16384 if last else 262144))
                            if last and last[1]<st.st_size:start=max(start,last[1]-512)
                            f.seek(start);block=f.read(262144)
                            matches=list(PAIR.finditer(block))
                            fresh=not last or last[1]>=st.st_size or (matches and start+matches[-1].end()>last[1])
                            pair=parse(block) if fresh else None
                        if pair:
                            tps,pp=pair;stamp=st.st_mtime
                        last=tag
                except OSError:pass
                self.values=tps,pp,cpu,util,stamp
                self.stop.wait(.65)
        finally:
            if gpu:gpu.close()
    def line(self):
        t,p,c,g,s=self.values
        prefix='上次 ' if s and time.time()-s>30 else ''
        def fmt(n,d=0,unit=''):
            return f'{n:.{d}f}'+unit if n is not None and math.isfinite(n) else '—'
        return f'{prefix}TPS {fmt(t,1)}   Prefill {fmt(p)}   CPU {fmt(c,0,"%")}   GPU {fmt(g,0,"%")}'
    def tooltip(self):
        t,p,c,g,s=self.values
        age='等待模型请求' if not s else '最近一次完成于 '+time.strftime('%H:%M:%S',time.localtime(s))
        return '本机 Basalt 服务 · '+age+'\nTPS 为生成速度，Prefill 为提示词处理速度，单位均为 token/s。保留最近一次结果，超过 30 秒标记上次。\nCPU 为整机占用，GPU 为显卡整体计算利用率，包含其他程序。'
    def close(self):self.stop.set()

