"""Bounded, local read-only background work. Never enters the desktop action dispatcher."""
from collections import Counter, deque
from dataclasses import dataclass,field
from pathlib import Path
from types import SimpleNamespace
import os,re,stat,threading,time,unicodedata
import desktop as d
import flows

_NAME=r'[\u4e00-\u9fffA-Za-z0-9_-]{1,16}'
_FORBID=re.compile(r'密码|密钥|验证码|口令|身份证|银行卡|账号|帐号|助记词|私钥|家庭住址|手机号|个人隐私|聊天记录|password|passcode|private[\s_-]*key|secret|access[\s_-]*token|api[\s_-]*key|credential|authorization|bearer\s+|(?:token|cookie)\s*[:=]|sk-[A-Za-z0-9_-]{16,}|@|(?<!\d)\d{11,}(?!\d)',re.I)
_DSH=re.compile(r'^(?:交给|请|让|调用|用)?\s*DSH(?:\s*只读)?[\s，,:：]*(.+)$',re.I|re.S)
_BAD=('help','','')
def request(s):
    """Parse without contacting the desktop, DSH, or the filesystem."""
    t=re.sub(r'^(?:请你|请|帮我|麻烦你|麻烦|给我)+','',s.strip()).rstrip('。！! ')
    if '后台任务' not in t:return None
    flat=re.sub(r'\s+','',t)
    if flat in ('后台任务','后台任务列表','列出后台任务','查询后台任务','看看后台任务','查看后台任务','查看后台任务列表','查看所有后台任务','后台任务状态','显示后台任务','后台任务进度','后台任务有哪些'):
        return 'list','',''
    if re.fullmatch(r'(取消|停止|结束)(全部|所有)(的)?后台任务|(取消|停止|结束)后台任务(全部|所有)',flat):
        return 'all','',''
    if re.fullmatch(r'(清除|清理|清空)(已完成|已结束)(的)?后台任务(?:记录)?',flat):
        return 'clear','',''
    m=re.fullmatch(r'(查看|看看|查询|读取|显示|取消|停止|结束)后台任务('+_NAME+r')',flat)
    if m:
        name=m[2]
        op='cancel' if m[1] in ('取消','停止','结束') else 'view'
        if op=='view':name=re.sub('(?:的结果|的进度|的状态)$','',name)
        return op,name,''
    t=re.sub('^(?:开始|创建|添加|启动|新建|安排|执行|提交)(?:一个)?(?=后台任务)','',t)
    if not t.startswith('后台任务'):return None
    if len(t)>1600 or t.endswith(('？','?')):return _BAD
    # A separator outranks a verb embedded in a task name such as 摘录统计.
    m=re.fullmatch(r'后台任务\s*('+_NAME+r')[，,：:、\s]+(.+)',t,re.S)
    verb=r'(?:统计|分析|搜索|查找|交给|用DSH|调用DSH|让DSH|计算|查看)'
    if not m or re.search(r'(?:交给|用|调用|让)DSH$',m[1],re.I) or not re.match(verb+'|DSH',m[2],re.I):
        alt=re.fullmatch(r'后台任务\s*('+_NAME+r'?)(?='+verb+r')(.+)',t,re.S|re.I)
        if alt:m=alt
    return ('start',m[1],m[2].strip()) if m else _BAD

def _file_name(name):
    name=name.strip()
    if not name.lower().endswith('.txt'):name+='.txt'
    if (not re.fullmatch(r'[\w-][\w ().-]{0,95}\.txt',name,re.I) or '..' in name
            or Path(name).is_reserved() or _FORBID.search(name)):
        raise d.Halt('仅支持摘录文件夹中的普通 TXT 文件名，不含路径')
    return name

def _plan(text):
    if not text or len(text)>1500 or _FORBID.search(text):
        raise d.Halt('请用简短的非敏感任务说明')
    if re.fullmatch('(?:统计|查看|分析)(?:一下)?(?:我的)?摘录(?:文件夹|目录|数量|文件数|文件夹(?:里|中)?(?:的)?(?:文件|文本|摘录)?(?:数量|数目|总数))?',text):
        return 'count',''
    m=re.fullmatch(r'(?:搜索|查找)(?:一下)?摘录(?:文件夹)?(?:中的|中|里的|里)?[\s，,：:]*[「“]?([^「」“”\n]{1,60})[”」]?',text)
    if m:
        key=m[1].strip()
        if not key or re.search(r'[\\/:*?<>|]',key):raise d.Halt('请指定普通搜索词')
        return 'search',key
    m=re.fullmatch(r'(?:分析|统计|计算)(?:一下)?摘录(?:文本|文件)?[\s：:,，]*(.+?)(?:(?:的)?词频)?',text)
    if m:return 'terms',_file_name(m[1])
    m=_DSH.fullmatch(text)
    if m:
        arg=m[1].strip(' ，,:：\t\n')
        if not arg or re.search(r'密码|验证|转账|付款|登录|上传|下载|发消息|执行命令|运行脚本|删除文件|修改文件|写入文件|控制桌面|鼠标|关闭窗口|(?:^|\s)[A-Za-z]:[\\/]|\\\\|(?:^|[/\\])\.\.[/\\]',arg):
            raise d.Halt('后台 DSH 仅接受非敏感只读分析')
        return 'dsh',arg
    raise d.Halt('后台支持统计摘录文件夹、分析摘录 文件名.txt、搜索摘录 关键词、交给 DSH 只读分析')

def _normal(st):
    return not (getattr(st,'st_file_attributes',0)&(0x400|0x2|0x4)) # reparse, hidden, system
def _root():
    path=Path(flows.NOTES).absolute()
    if not path.is_dir() or not _normal(path.lstat()) or path.resolve(strict=True)!=path:
        raise d.Halt('未找到本机普通摘录文件夹')
    return path
def _regular(path):
    st=path.lstat()
    return _normal(st) and stat.S_ISREG(st.st_mode) and st.st_nlink==1
def _read(root,path):
    if path.parent!=root or not _regular(path) or path.resolve(strict=True)!=path:
        raise d.Halt('仅支持本机普通摘录 TXT 文件')
    with path.open('rb') as f:
        st=os.fstat(f.fileno())
        if not _normal(st) or not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or path.resolve(strict=True)!=path or not os.path.samestat(st,path.stat()):
            raise d.Halt('摘录文件发生变化')
        buf=f.read(131073)
    if len(buf)>131072 or b'\0' in buf:raise d.Halt('仅分析 128 KB 以内的 UTF-8 纯文本摘录')
    text=buf.decode('utf-8-sig')
    if _FORBID.search(text):raise d.Halt('摘录可能含敏感信息，已跳过')
    return text
def _statistics(text):
    clean=re.sub(r'(?:https?://|www\.)\S+',' ',text.casefold())
    words=Counter()
    for token in re.findall(r'[a-z][a-z-]{1,30}|[\u4e00-\u9fff]+',clean):
        if token.isascii():words[token]+=1
        else:words.update(token[k:k+2] for k in range(len(token)-1))
    top='、'.join(f'{w} {n} 次' for w,n in words.most_common(8) if n>=2)
    return f'{len(text.splitlines())} 行，{len(text)} 字符。高频中文双字和英文单词：'+(top or '没有重复项')
def _notes(j,kind,arg):
    root=_root()
    if kind=='terms':return _statistics(_read(root,root/arg))
    count=size=hits=total=skips=0
    with os.scandir(root) as files:
        for index,entry in enumerate(files):
            j.check(False)
            if index>=2000:raise d.Halt('摘录目录超过 2000 项，请指定单个文件')
            if not entry.name.lower().endswith('.txt'):continue
            try:
                path=root/_file_name(entry.name)
                if not _regular(path):skips+=1;continue
                count+=1;size+=path.stat().st_size
                if kind=='search':
                    if count>300:raise d.Halt('摘录超过 300 份，请指定单个文件')
                    n=_read(root,path).casefold().count(arg.casefold())
                    total+=n;hits+=int(n>0)
            except (OSError,UnicodeError,d.Halt):
                if kind=='search' and count>300:raise
                skips+=1
    if kind=='count':return f'摘录文件夹共 {count} 个普通 TXT 文件，合计 {size:,} 字节，跳过 {skips} 项'
    return f'搜索摘录完成，{hits} 份摘录命中，共 {total} 次，跳过 {skips} 项'

@dataclass
class _Task:
    name:str
    kind:str
    arg:str
    job:d.Run=field(default_factory=lambda:d.Run(0))
    state:str='排队中'
    result:str=''
    progress:str=''
    deadline:float=0.
    finished:float=0.

class Pool:
    """Two workers. Only the queue lock is taken by callers, never a model lock."""
    def __init__(self,engine,*,timeout=120,queue_limit=6,queue_timeout=360,retention=900):
        self.engine=engine
        self.timeout=timeout;self.queue_limit=queue_limit
        self.queue_timeout=queue_timeout;self.retention=retention
        self.cv=threading.Condition()
        self.pending=deque();self.records={};self.closed=False;self.threads=[]
    def _launch(self):
        for i,target in enumerate((self._worker,self._worker,self._watch)):
            worker=threading.Thread(target=target,name='Dohmoo-bg-'+str(i),daemon=True)
            self.threads.append(worker);worker.start()
    def _gc(self,purge=False):
        done=sorted(((t.finished,k) for k,t in self.records.items() if t.finished))
        for i,(stamp,key) in enumerate(done):
            if purge or i<len(done)-20 or time.monotonic()-stamp>=self.retention:
                del self.records[key]
    def _finish(self,t,label,result=''):
        t.finished=time.monotonic();t.progress='';t.arg=''
        t.state=label;t.result=result[:720]
        self._gc();self.cv.notify_all()
    def _cancel(self,t,label):
        if t.finished or t.job.cancel.is_set():return False
        t.job.stop()
        if t in self.pending:
            self.pending.remove(t);self._finish(t,label)
        else:t.state=label;t.progress=''
        return True
    def summary(self):
        with self.cv:
            self._gc()
            return [(t.name,t.state) for t in sorted(self.records.values(),key=lambda t:(bool(t.finished),-t.finished))]
    def stop_all(self):
        with self.cv:
            return sum(self._cancel(t,'已取消') for t in list(self.records.values()))
    def close(self):
        with self.cv:
            self.closed=True;self.stop_all();self.cv.notify_all()
        end=time.monotonic()+2.5
        for worker in self.threads:
            if worker is not threading.current_thread():worker.join(max(0,end-time.monotonic()))
        with self.cv:self.records.clear()
    def _watch(self):
        with self.cv:
            while not self.closed:
                now=time.monotonic()
                for t in list(self.records.values()):
                    if not t.finished and now>=t.deadline:self._cancel(t,'已超时')
                self._gc()
                self.cv.wait(.1)
    def handle(self,parsed):
        if not parsed:return '没有识别到后台任务'
        op,name,body=parsed
        key=unicodedata.normalize('NFKC',name).casefold()
        with self.cv:
            if self.closed:return '后台任务已关闭'
            self._gc()
            if op=='list':
                if not self.records:return '当前没有后台任务'
                order=sorted(self.records.values(),key=lambda t:(bool(t.finished),-t.finished))
                return '后台任务 · '+str(len(order))+' 项\n'+'、'.join(t.name+' '+t.state for t in order)
            if op=='all':return f'已取消 {self.stop_all()} 个后台任务'
            if op=='clear':
                n=len(self.records);self._gc(True)
                return f'已清理 {n-len(self.records)} 条结束记录'
            if op in ('view','cancel'):
                t=self.records.get(key)
                if not t:return '没有这个后台任务，请查看后台任务列表'
                if op=='cancel' and self._cancel(t,'已取消'):return '已取消后台任务「'+t.name+'」'
                return f'后台任务「{t.name}」{t.state}'+(' · '+t.progress if t.progress else '')+('\n'+t.result if t.result else '')
            if op!='start' or not re.fullmatch(_NAME,name) or name in ('全部','所有','列表','状态','进度','有哪些') or name.endswith(('的结果','的进度','的状态')) or _FORBID.search(name):
                return '请说“后台任务甲组，统计摘录文件夹”，名称限 1 至 16 字'
            if key in self.records:return '已有同名后台任务，请查看结果或更换名称'
            try:kind,arg=_plan(body)
            except d.Halt as e:return str(e)
            if sum(not r.finished for r in self.records.values())>=2+self.queue_limit:
                return '后台队列已满，请稍后提交'
            t=_Task(name,kind,arg,deadline=time.monotonic()+self.queue_timeout)
            t.job.source='background';t.job.safe=True;t.job.background=True;t.job.confirm=_deny
            self.records[key]=t;self.pending.append(t)
            if not self.threads:self._launch()
            self.cv.notify_all()
            return '已加入后台任务「'+name+'」'+('，DSH 会保留独立会话记录' if kind=='dsh' else '')
    def _worker(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.closed or self.pending)
                if self.closed:return
                t=self.pending.popleft()
                if time.monotonic()>=t.deadline:
                    self._finish(t,'已超时');continue
                t.deadline=time.monotonic()+self.timeout;t.state='运行中'
            try:
                result=self._execute(t)
                state='已完成'
            except d.Cancelled:state,result='已取消',''
            except d.Halt as e:state,result='失败',str(e)
            except (OSError,UnicodeError):state,result='失败','未找到可读取的本机 UTF-8 摘录'
            except Exception:state,result='失败','后台分析未能完成'
            with self.cv:
                if t.job.cancel.is_set():state,result='已取消' if t.state=='运行中' else t.state,''
                elif time.monotonic()>=t.deadline:state,result='已超时',''
                self._finish(t,state,result)
            del t,result
    def _execute(self,t):
        j=t.job;j.check(False)
        if t.kind!='dsh':return _notes(j,t.kind,t.arg)
        import dshrelay
        def status(_j,label,detail):
            with self.cv:
                j.check(False);t.progress=label[:45]
        isolated=SimpleNamespace(ui=SimpleNamespace(status=status))
        forward=getattr(self.engine,'shared_background',None)
        answer=forward(j,t.arg) if forward else None
        j.check(False)
        if answer is None:answer=dshrelay.run(isolated,j,t.arg)
        if not answer or not isinstance(answer,str) or _FORBID.search(answer):raise d.Halt('结果为空或可能含敏感信息')
        return answer

def _deny(*args):
    raise d.Halt('后台任务不切换正在使用的模型，也不申请额外权限')

