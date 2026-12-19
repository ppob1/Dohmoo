"""Checkpoints for repeatable, private project artifact generation only."""
import base64,hashlib,json,tempfile,time,uuid,os
from pathlib import Path
import desktop as d,taskhistory
from desktop import Halt
class Rebuild(Exception):pass
def digest(data):return hashlib.sha256(data).hexdigest()
def identity(src):
    return digest(json.dumps(['project-1',src],ensure_ascii=False,allow_nan=False,separators=(',',':')).encode())
def clear(engine):
    for p in engine.book.path.parent.glob('assembly88-*.bin'):
        if p.stem.startswith('assembly88-') and len(p.stem)==75:p.unlink(missing_ok=True)
class Stages:
    def __init__(self,engine,j,src,output,resume=False):
        self.j=j;self.engine=engine;self.output=Path(output)
        self.key=identity(src);self.path=engine.book.path.with_name('assembly88-'+self.key+'.bin')
        self.enabled=bool(j.remember);self.items={};self.hits=[];self.fixes=[]
        if resume:
            if not self.enabled or not self.path.exists():raise Halt('请选回原表和相同内容，并开启任务记忆。没有可续做的匹配项目。')
            records=taskhistory.read_blob(self.path)
            if len(records)!=1 or records[0].get('digest')!=self.key:raise Halt('未通过原任务检查。')
            self.items=records[0]['items']
    def check(self):
        self.j.check(False)
        if self.j.voice_hold or self.j.remember!=self.enabled:raise Halt('任务已暂停，已核实的内容可在原表续做。')
    def stage(self,label,names,build,verify):
        self.check()
        if label in self.items:
            try:
                old=self.items[label]
                data={n:base64.b64decode(old[n][0],validate=True) for n in names}
                if any(digest(v)!=old[n][1] for n,v in data.items()):raise Rebuild()
                verify(data)
                self.hits.append(label);return data
            except (KeyError,ValueError,TypeError,Rebuild):
                self.fixes.append(label)
        for attempt in range(2):
            self.check()
            try:
                with tempfile.TemporaryDirectory() as td:
                    folder=Path(td)
                    build(folder)
                    self.check()
                    if not all((folder/n).is_file() and not (folder/n).is_symlink() and 0<(folder/n).stat().st_size<=16*1024*1024 for n in names):raise Rebuild('缺少完整文件')
                    data={n:(folder/n).read_bytes() for n in names}
                    verify(data)
                break
            except Rebuild as err:
                if attempt:raise Halt('重建后仍未通过检查，保留已完成的阶段。'+str(err)) from err
                self.fixes.append(label)
                self.engine.ui.status(self.j,'重新生成未通过检查的文件',label)
        self.check()
        self.items[label]={n:[base64.b64encode(v).decode(),digest(v)] for n,v in data.items()}
        if self.enabled:taskhistory.write_blob(self.path,[dict(digest=self.key,items=self.items)])
        return data
    def deliver(self,files):
        self.check()
        self.output.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.output) as td:
            tmp=Path(td)/'checked';tmp.mkdir()
            for name,data in files.items():
                if name!=Path(name).name or not data:raise Halt('交付文件名或内容无效。')
                p=tmp/name;p.write_bytes(data)
                if p.read_bytes()!=data:raise Halt('读回检查失败，未交付。')
            out=self.output/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:7])
            self.check();os.rename(tmp,out)
        if self.enabled:
            try:self.path.unlink(missing_ok=True)
            except OSError:self.j.memory_warning=True
        return out

