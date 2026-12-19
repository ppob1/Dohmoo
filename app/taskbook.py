"""Local, user-scoped DPAPI store. Never store audio, UI dumps or screenshots."""
from pathlib import Path
import re,time,threading
from taskhistory import History,read_blob,write_blob
import desktop as d
from desktop import Halt
private=re.compile(r'密码|口令|验证码|token|secret|key[=:]|账号|住址|身份证|银行卡|手机号码|发消息|微信聊天|@|\d{8}|输入(?!框)|写入|粘贴|打字|键入|复制|私信|聊天记录',re.I)
unsafe=re.compile(r'删除|支付|下单|转账|发送|发布|卸载|登录|授权|清除|购买|上传|分享|覆盖|关闭|同意|确认|安装|提交|运行|付款|退出|下载|格式化')
blocked=re.compile(r'清空|注销|重置|结算|允许|移除|邀请|执行|发出|接受|发帖|退订|账户|密钥|签署|充值|订阅|帐号|邮箱|保存更改|关机|重启|拒绝|私钥|助记词|交易|开通|签约|扣款|远程桌面|powershell|cmd\.exe|https?://\S*[?&]|(?:\d{1,3}\.){3}\d{1,3}|(?:delete|remove|reset|submit|send|publish|pay|checkout|buy|purchase|upload|install|approve|grant|allow|sign\s?in|login|password|token|api[_-]?key|secret|passcode|format|shutdown|overwrite|discard|unsubscribe|subscribe|reboot|transfer|confirm|authorize|uninstall)',re.I)
def eligible(goal):
    return bool(1<len(goal)<=230 and not private.search(goal) and not unsafe.search(goal) and not blocked.search(goal))
def clean(s):
    return re.sub(r'[，。,!\s！?？]','',s).lower()
class Book:
    def __init__(self,folder=None):
        self.path=Path(folder or d.ROOT)/'taskbook.sqlite3'
        self.history=History(self.path,clean,eligible)
        self.guard=threading.RLock()
        self.active_order=None
        self._page=0;self._filter=''
    def read(self):
        with self.guard:
            if self.path==self.history.path:return self.history.all()
            return read_blob(self.path)
    def write(self,rows):
        with self.guard:
            if self.path==self.history.path:self.history.replace(rows)
            else:write_blob(self.path,rows)
    def record(self,j,goal,ok):
        if not getattr(j,'remember',False) or not eligible(goal):return
        if not (getattr(j,'planned',False) or getattr(j,'research',False)):return
        cancelled=getattr(j,'cancel',None)
        interrupted=bool(cancelled and cancelled.is_set())
        if interrupted:ok=False
        elif not ok and getattr(j,'cleared',False):return
        entry=dict(goal=goal,when=time.strftime('%Y-%m-%d %H:%M'),state='中断' if interrupted else '完成' if ok else '未完成',kind='桌面' if getattr(j,'planned',False) else '搜索',app=getattr(j,'app',''),done=ok,
            steps=getattr(j,'routine',[]) if ok and len(getattr(j,'routine',[]))==len(getattr(j,'actions',[])) else [],note=getattr(getattr(j,'note',None),'name','') if ok else '')
        if getattr(j,'route_target',None) and getattr(j,'route_scene',None):
            entry.update(target=j.route_target,scene=j.route_scene)
            if getattr(j,'verified_target',None)!=j.route_target:entry['steps']=[]
        with self.guard:
            if self.path==self.history.path:
                self.history.record(entry)
                return
            rows=[v for v in self.read() if (clean(v['goal']),v['kind'],v['app'])!=(clean(goal),entry['kind'],entry['app'])]
            self.write([entry]+rows)
    def command(self,j,s):
        if self.path!=self.history.path:return s,None
        n=clean(s)
        query=re.fullmatch(r'(查找任务|查任务|查看任务记录|继续任务|恢复任务|重复任务)(?:[：:]|关键词)?(.{1,120})',n)
        page=re.fullmatch(r'(?:查看)?(?:最近任务|任务记录|任务记忆|历史任务)第?([一二三四五六七八九十两零〇\d]{1,8})页',n)
        catalog=('任务记忆','查看记忆','查看任务记忆','最近任务','任务记录','历史任务','查看任务记录')
        if not query and not page and n not in catalog+('更多任务','下一页任务','上一页任务','未完成任务','中断任务','查看未完成任务','继续上次任务','继续上次的任务','重复上次任务','再做一次','打开上次笔记','打开上次的笔记','清空任务记忆','清空记忆'):return s,None
        def describe(records):
            return '\n'.join(f"{v['when'][5:]} · {v.get('state','完成' if v['done'] else '未完成')} · {v['kind']} "+v['goal'][:55] for v in records[:6])
        def show(index,filter_text=''):
            if index<1:raise Halt('请从第 1 页开始查看')
            size=6
            if not filter_text:
                total,batch=self.history.page(index,size)
            else:
                matches=[r for r in self.read() if eligible(r['goal'])]
                if filter_text in ('未完成任务','中断任务','查看未完成任务'):
                    matches=[r for r in matches if not r['done'] and (filter_text!='中断任务' or r.get('state')=='中断')]
                else:
                    matches=[r for r in matches if filter_text[1:] in clean(r['goal'])]
                total=len(matches);batch=matches[(index-1)*size:index*size]
            if not total:
                if filter_text.startswith('?'):raise Halt('未找到对应任务，请说“最近任务”')
                return '', '没有符合条件的任务' if filter_text else '还没有可用的任务记录'
            pages=(total+size-1)//size
            if index>pages:return '',f'共 {total} 条，只有 {pages} 页。'
            self._page=index;self._filter=filter_text;j.listed=True
            hint=' · 说“更多任务”翻页' if index<pages else ''
            return '',f'任务记录 · 共 {total} 条 · 第 {index}/{pages} 页{hint}\n'+describe(batch)
        if n in catalog:return show(1)
        if page:
            from actions import number
            try:index=number(page[1])
            except ValueError:raise Halt('请说清楚页码，例如“任务记录第二页”')
            return show(index)
        if n in ('更多任务','下一页任务','上一页任务'):
            return show(self._page+(-1 if n=='上一页任务' else 1),self._filter)
        if n in ('未完成任务','中断任务','查看未完成任务'):return show(1,n)
        if query and query[1].startswith('查'):return show(1,'?'+query[2])
        if n.startswith('清空'):
            j.confirm('清除任务记忆、学习样本、技能考试与已验证方法、长期画面摘要、项目草稿与经验、长任务进度、装配检查点、列定义、本地 DSH 回执和宝石工坊待续单数？笔记、个人技能和游戏存档均保留。')
            with self.guard:
                self.write([])
                self._page=0;self._filter=''
                self.active_order=None
                self.path.with_name('gem-orders.bin').unlink(missing_ok=True)
            return '', '任务记忆已清除'
        if query or n.startswith('打开'):
            rows=[r for r in self.read() if eligible(r['goal'])]
        else:
            _,rows=self.history.page(1,1)
        if not rows:raise Halt('还没有可用的任务记录')
        if query:
            keyword=query[2]
            matches=[r for r in rows if keyword in clean(r['goal'])]
            if not matches:raise Halt('未找到对应任务，请说“最近任务”')
            exact=[r for r in matches if keyword==clean(r['goal'])]
            rows=exact or matches
            if len(rows)!=1:
                j.chat=True
                return '', '命中多个任务，未执行。请用更具体的关键词。\n'+describe(rows)
        if n.startswith('打开'):
            import flows
            for r in rows:
                fname=r.get('note','')
                if re.fullmatch(r'LP-\d{4}-\d{6}-[a-f0-9]{5}\.txt',fname):
                    file=flows.NOTES/fname
                    if file.is_file():
                        flows.bind(j,'记事本',file)
                        return '','已打开上次的笔记'
            raise Halt('上次的笔记文件不存在')
        if n.startswith(('继续','恢复','重复','再做')):
            r=rows[0]
            if not eligible(r['goal']):raise Halt('此任务需要重新说明')
            # Only safe navigation and explicit web research may be re-dispatched.
            import deskplan,research
            if r['kind']=='桌面':
                from actions import RISK
                target=r['goal'].removeprefix('在当前应用')
                if not deskplan.matches(r['goal']) or RISK.search(target) or re.search(r'双击|拖动|拖拽|下拉|切换开关|勾选|回车|更改|修改|启用|禁用|关掉|清理|撤销|打开文件|点击[一二三四五六七八九十0-9]+号',r['goal']):
                    raise Halt('原任务含有不能直接重放的操作，请重新说明')
                import flows
                if not r['app'] or not j.hwnd or flows.exe(j.hwnd)!=r['app']:raise Halt('请先选中相同的应用再继续')
            elif r['kind']!='搜索' or not research.intent(r['goal']):
                raise Halt('此任务需要重新说明')
            j.resumed=True
            return r['goal'],None
        j.listed=True
        return '',describe(rows)
    def match(self,goal,exe):
        if self.path!=self.history.path or not eligible(goal):return []
        return self.history.match(goal,exe)

