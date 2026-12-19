"""Bounded desktop commands. Untrusted visual output may select a preview, never arbitrary keystrokes."""
import re,time,os,threading as th,unicodedata
import gesture,decide,browserwindow
import desktop as d,brain,flows,research,apps,talk,deskplan,speed,taskbook
from desktop import Halt,Cancelled
STOP=re.compile(r'^(?:请|马上|立即|赶紧)?(?:停|停下|停止|暂停|打住|停一停|停一下|别动|取消|算了|不要了|别点了|停手|停下来|等等|等一下|stop)(?:操作|执行|任务|控制|一下|吧|了)?$',re.I)
RISK=re.compile(r'删除|覆盖|移除|清空|重置|注销|卸载|付款|支付|购买|转账|结算|下单|提交|发送|分享|发布|发出|上传|公开|同意|允许|确认|确定|授权|登录|安装|运行|执行|下载|保存|关闭|退出|放弃|清除|格式化|邀请|接受|应用|继续|下一步|delete|remove|reset|confirm|allow|send|submit|buy|purchase|pay|install|run|publish|close|save|\bok\b|exit|share|agree|accept|continue|sign.in|upload|discard|clear',re.I)
APPS={'记事本':'notepad.exe','计算器':'calc.exe','画图':os.path.join(os.environ['LOCALAPPDATA'],'Microsoft','WindowsApps','mspaint.exe'),'资源管理器':'explorer.exe','文件管理器':'explorer.exe','下载目录':str(d.Path.home()/'Downloads'),'下载文件夹':str(d.Path.home()/'Downloads'),'设置':'ms-settings:','系统设置':'ms-settings:'}
KEYS={'复制':(17,67),'全选':(17,65),'撤销':(17,90),'粘贴':(17,86),'保存':(17,83),'查找':(17,70),'回车':(13,),'回车键':(13,),'按回车':(13,),'按下回车':(13,),'下一项':(9,),'下一页':(34,),'上一页':(33,),'刷新':(116,),'后退':(18,37),'前进':(18,39),'放大':(17,187),'缩小':(17,189),'新建标签页':(17,84),'切换标签页':(17,9),'地址栏':(17,76),'转到地址栏':(17,76),'滚到顶部':(17,36),'滚到底部':(17,35),'返回顶部':(17,36)}
def norm(s):
    return re.sub(r'[\s,，。!！?？、：:”“「」‘’\'"·&…]','',unicodedata.normalize('NFKC',s)).lower()
def stop_phrase(s):return bool(STOP.fullmatch(norm(s)))
def number(s):
    if s.isdigit():return int(s)
    chars='零一二三四五六七八九'
    if '十' in s:
        a,b=s.split('十',1)
        return (number(a) if a else 1)*10+(number(b) if b else 0)
    return int(''.join(str(chars.index(x)) for x in s.replace('两','二').replace('〇','零')))
def number_cmd(s):
    m=re.fullmatch(r'(?:单击|点击|点一下|点|选择|电机|惦记|点击编号|按下|编号|点开|点选)?(?:第|编号)?([〇零一二两三四五六七八九十\d]{1,4})(?:号|个|项|号按钮|个按钮)?',s)
    return number(m[1]) if m else None
def split(s):
    if re.match('^(?:请输入|输入|键入|打字|写入)',s):return [s]
    s=re.sub(r'((?:打开|启动)记事本)[，, ]*(?=输入|写入|键入)',r'\1然后',s)
    return [v.strip(' ，,。') for v in re.split(r'[；;]|[，, ]*(?:然后再?|接着|再帮我|之后再|最后|再(?=打开|切换到|显示|点击|输入)|[，,](?=打开|切换到|显示|点击|输入))',s) if v.strip(' ，,。')]
class Engine:
    def __init__(self,ui):
        self.ui=ui;self.job=None;self.saved=None
        import learn
        self.lessons=learn.Lessons()
        self.lock=th.Lock();self.agent=None;self.book=taskbook.Book()
        self._pool=None
    @property
    def pool(self):
        if self._pool is None:
            import background
            self._pool=background.Pool(self)
        return self._pool
    def background_command(self,req):
        try:
            msg=self.pool.handle(req)
            ok=(req[0]!='start' or msg.startswith('已加入后台任务')) and req[0]!='help' and not msg.startswith('没有这个后台任务')
            return ok,msg
        except Halt as ex:return False,str(ex)
        except Exception as ex:
            self.ui.error('background '+type(ex).__name__)
            return False,'后台任务未提交，请检查任务名和内容'
    def shared_background(self,j,text):
        # The pool strips "交给 DSH" before forwarding. Ordinary DSH work
        # returns None so the isolated background handler remains in charge.
        import taskshare
        req=taskshare.request('交给DSH，'+text)
        if req is None:return None
        if req[0]!='share':raise Halt('后台共享只支持具名长任务的进度摘要和下一步建议')
        j.background=True
        j.remember=getattr(j,'remember',getattr(self.ui,'remember',False))
        return taskshare.run(self,j,req)
    def emergency(self):
        self.stop()
        import scenememo
        scenememo.clear(self)
        if self._pool:self._pool.stop_all()
    def close(self):
        self.stop()
        import scenememo
        scenememo.clear(self)
        if self._pool:self._pool.close()
    def stop(self):
        if getattr(self,'_review_job',None):
            import schoolidle
            schoolidle.cancel(self)
        job=self.job
        if job:job.stop()
        return job
    def start(self,s,h,source='text'):
        import background
        request=background.request(s)
        if request:
            j=d.Run(0);j.source=source;j.background=True
            ok,result=self.background_command(request)
            self.ui.done(j,result,ok)
            return j
        old=self.stop()
        job=d.Run(h)
        import longrun,taskshare
        import retarget
        job.source=source
        updated=retarget.change(old,job,s)
        if updated:s=updated
        revision=None if updated or taskshare.request(s) or browserwindow.request(s) or longrun.intent(s) or getattr(old,'long',False) else research.revise(old,s,h)
        if revision:
            s,job.reuse=revision
            if job.reuse:job.prior_pages=list(getattr(old,'pages',[]))
            job.amended=True
        self.job=job
        job.original=s
        job.source=source;job.safe=self.ui.safe;job.remember=getattr(self.ui,'remember',False);job.quick=not job.safe
        job.confirm=lambda message:self.ui.confirm(job,message,True) if getattr(job,'browser_question',False) and job.source=='voice' else self.ui.confirm(job,message)
        th.Thread(target=self.work,args=(job,s),daemon=True).start()
        return job
    def work(self,j,s):
        with self.lock:
            result='';ok=False
            try:
                j.check(False)
                s=flows.correct(s)
                import frontdesk
                if not self.lessons.demo:
                    import academy
                    progress=academy.handle(self,j,s)
                    if progress:result=progress;ok=True;return
                    import design107
                    design=design107.request(s)
                    if design:result=design107.run(self,j,design[1]);ok=True;return
                    import motionview
                    target=motionview.request(s)
                    if target:result=motionview.run(self,j,target[1]);ok=True;return
                    import pulseview
                    watch=pulseview.request(s)
                    if watch:result=pulseview.run(self,j,watch[1]);ok=True;return
                    import freework
                    req=freework.parse(s)
                    if req:result=freework.run(self,j,req);ok=True;return
                    if re.fullmatch(r'(?:请|帮我|请帮我)?(?:(?:按|根据)当前(?:零件表|选区|表格)[，, ]*(?:完成|生成|制作)|继续(?:完成)?)装配项目[。！ ]*',s):
                        import assemblyflow
                        result=assemblyflow.run(self,j,s);ok=True;return
                    if re.search('blender|建模|三维模型|装配模型|装配体',s,re.I):
                        import blenddesk
                        if blenddesk.request(s):result=blenddesk.run(self,j,s);ok=True;return
                    if '坦克大战' in s:
                        import game103
                        attempt=game103.request(s)
                        if attempt:result=game103.run(self,j,attempt[1]);ok=True;return
                        import tankdesk
                        if tankdesk.request(s):
                            result=game103.run(self,j);ok=True;return
                        if s.startswith('辅助') and tankdesk.request(s[2:]):
                            result=tankdesk.run(self,j);ok=True;return
                    import sightlog
                    result=sightlog.run(self,j,s)
                    if result is not None:ok=True;return
                    result=''
                    import watchview,scenememo
                    memo=scenememo.handle(self,j,s)
                    if memo is not None:result=memo;ok=True;return
                    watch=watchview.request(s)
                    if watch:
                        result=watchview.run(self,j,watch[1]);ok=True;return
                    managed=frontdesk.controls(self,j,s)
                    if managed is not None:result=managed;ok=True;return
                if not self.lessons.demo and norm(s) in ('开始网页游戏训练','网页游戏训练','查看游戏探索','游戏学习记录','查看游戏经验'):
                    import gamehub
                    j.gaming=True
                    if '训练' in norm(s):result=gamehub.train(self,j)
                    elif norm(s)=='查看游戏探索':result=gamehub.recent()
                    else:result=gamehub.methods()
                    ok=True;return
                if not self.lessons.demo and re.match(r'^(?:复核当前画面|看屏复核|核对当前窗口)',s):
                    import workreview
                    j.chat=True
                    question=re.sub(r'^(?:复核当前画面|看屏复核|核对当前窗口)[，,：: ]*','',s)
                    result=workreview.review(self,j,question);ok=True;return
                if not self.lessons.demo and any(w in s for w in ('宝石','琢光镇')) and not s.startswith(('记住','开始示范','取消','不要','别')):
                    import gem
                    req=gem.request(s)
                    if req:
                        result=gem.run(self,j,req);ok=True;return
                taught=self.lessons.handle(self,j,s)
                if taught is not None:
                    j.chat=True;result=taught;ok=True;return
                import longrun,taskshare
                req=taskshare.request(s)
                if req:
                    result=taskshare.run(self,j,req);ok=True;return
                if longrun.intent(s):
                    result=longrun.run(self,j,s);ok=True;return
                s,info=self.book.command(j,s)
                if info=='任务记忆已清除':
                    import fieldmemory
                    import projectstate
                    import sightlog
                    import workskill,workresume
                    workresume.clear(self)
                    import outcomes,studylog
                    studylog.clear(self)
                    outcomes.clear(self);longrun.clear(self);fieldmemory.clear(self);projectstate.clear(self);sightlog.clear(self);workskill.clear(self)
                if info:
                    result=info;ok=True;return
                if getattr(j,'resumed',False):self.ui.status(j,'继续上次任务',s[:62])
                if re.match(r'^(?:不对|别|不要|算了|暂停|不用|停一下|停止|取消)',s):raise Halt('原操作已停止，请说“改成”加新指令')
                if browserwindow.quoted(s) and not re.match('^(?:请|帮我)?(?:输入|写入|键入|打字|复制|搜索)',s):
                    raise Halt('没有关闭窗口。需要操作时请直接说“关闭浏览器”')
                close=browserwindow.request(s)
                if close:
                    result=browserwindow.run(j,close);ok=True;return
                import shellroute,overview
                for system in (shellroute,overview):
                    request=system.request(s)
                    if request:
                        result=system.run(self,j,request);ok=True;return
                import dshskills
                req=dshskills.request(s)
                answer=frontdesk.route(self,j,s,req)
                if answer is not None:result=answer;ok=True;return
                if req:
                    result=dshskills.consult(self,j,req);ok=True;return
                if apps.mic_question(norm(s)):
                    ok=True
                    result='听到了，你的语音已经识别成功。可以继续说“打开我的微信窗口”。' if j.source=='voice' else '文字指令已收到。点「试音」可以检查麦克风。'
                    return
                if talk.conversational(s) and not research.intent(s) and not apps.app_request(norm(s)) and not re.search('打开|启动|点击|切换|输入|读屏|桌面操作',s):
                    import dshroute
                    if getattr(self.ui,'chatDSH',False) is True and not dshroute._PRIVATE.search(frontdesk.normalized(s)) and norm(s) not in ('清空对话','清除对话','忘掉对话'):
                        result=frontdesk.delegate(self,j,s,'explicit')
                    else:result=talk.chat(self,j,s)
                    ok=True
                    return
                if s.startswith(('规划下一步','下一步怎么做','看屏规划')):
                    img,_=self.screen(j)
                    result=brain.ask(j,lambda a,b:self.ui.status(j,'Basalt 正在观察',b),
                        '根据屏幕上实际可见的信息，先简单说明现状，再提出一个具体可行的下一步。当前是只读预览，不要声称已执行。限90字。任务：'+s,brain.scaled(img),175)
                    ok=True
                    return
                drag=gesture.parse(s)
                if drag:
                    result=gesture.run(self,j,s,drag);ok=True;return
                if deskplan.matches(s) and not re.search('上网搜索|联网搜索|网页搜索',s):
                    result=deskplan.run(self,j,s)
                    ok=True
                    return
                if getattr(j,'amended',False) or research.intent(s):
                    if not self.agent:self.agent=research.Agent(self.ui)
                    result=self.agent.run(j,s)
                    ok=True
                    return
                plan=flows.plan(s)
                explicit=flows.dictation(s)
                if explicit:
                    result=flows.note(j,*explicit,self.ui)
                    ok=True
                    return
                if plan:
                    result=flows.execute(self,j,plan)
                    ok=True
                    return
                cmds=split(s)
                if len(cmds)>6:
                    result=longrun.run(self,j,'开始长任务，'+'；'.join(cmds));ok=True;return
                if not cmds:raise Halt('请说具体步骤')
                for i,c in enumerate(cmds):
                    j.check(False)
                    if i:
                        j.wait(.10 if not j.safe else .19,False)
                        if d.gui.GetForegroundWindow()!=j.hwnd:raise Halt('前台窗口已改变，余下步骤已停止')
                    self.ui.status(j,('步骤 %d/%d  ·  '%(i+1,len(cmds)) if len(cmds)>1 else '')+('正在输入' if re.match('^(请|帮我)?(输入|键入|打字|写入)',c) else c[:45]),'正在执行')
                    result=self.step(j,c)
                    if i+1<len(cmds) and result.startswith('已启动'):raise Halt('窗口启动后请再发下一条指令，以免选错目标')
                ok=True
            except Cancelled:return
            except Halt as e:result=str(e)
            except Exception as e:
                result='无法完成这一步，请重新选中目标窗口'
                self.ui.error(type(e).__name__)
                if os.environ.get('LP_TEST'):
                    import traceback;traceback.print_exc()
            finally:
                try:
                    if not getattr(j,'long',False):self.book.record(j,s,ok)
                except Exception as e:self.ui.error('memory '+type(e).__name__)
                if getattr(j,'study_kind',None) and not j.cancel.is_set():
                    try:
                        import academy
                        academy.after(self,j,j.study_kind,ok)
                    except Cancelled:pass
                    except Exception as ex:
                        j.memory_warning=True;self.ui.error('academy '+type(ex).__name__)
                j.original=''
                if not j.cancel.is_set():
                    if not getattr(j,'shared_turn',False) and not getattr(j,'dsh_session_id',None):self.dsh_turn=0
                    self.ui.done(j,result,ok)
    def marklist(self,j,items):
        if not items:raise Halt('没有发现可编号控件，可以说“指出”加目标名称')
        self.saved=(j.hwnd,d.rect(j.hwnd),items,time.monotonic())
        self.ui.mark(j,items,14)
        return '已标记 %d 个控件，可以说“点击三号”'%len(items)
    def grid(self,j,region=None):
        l,t,r,b=region or d.rect(j.hwnd)
        if min(r-l,b-t)<36:raise Halt('格子已经很小，请直接点击编号')
        cells=[]
        cols,rows=(6,4) if r-l>=b-t else (4,6)
        for i in range(rows):
            for k in range(cols):
                x=l+(r-l)*k//cols;y=t+(b-t)*i//rows
                w=l+(r-l)*(k+1)//cols-x;h=t+(b-t)*(i+1)//rows-y
                n=len(cells)+1
                cells.append(dict(name='网格 '+str(n),id=n,x=x,y=y,cx=x+w//2,cy=y+h//2,role='Grid',w=w,h=h))
        self.marklist(j,cells)
        return '说“细分八号”继续定位，或“点击八号”点中心'
    def screen(self,j):
        f=d.bridge.read('focus',j,.55)
        if getattr(j,'strict_visual',False) and (not f or f.get('secret') is not False):
            raise Halt('无法核实焦点是否安全，未截图或共享。')
        if f and f['secret']:raise Halt('密码输入区域不进行截图或操作')
        return d.screenshot(j)
    def step(self,j,raw,plan_goal=None,fresh=None):
        s=re.sub(r'^(?:请你|请|麻烦你|帮我|给我|你帮我|先帮我|先|请帮我)+','',raw.strip())
        n=norm(s)
        corrected=j.source=='voice' and n.startswith(('电机','点机','惦记','电击','点积'))
        if corrected:n='点击'+n[2:]
        if stop_phrase(s):raise Halt('已停止')
        if n in ('关闭网格','隐藏网格','关闭编号','隐藏编号','取消标注','隐藏标注'):
            self.saved=None;self.ui.mark(j,[],0);return '已隐藏标注'
        if browserwindow.quoted(s) and not re.match('^(输入|写入|键入|打字|复制|搜索)',s):raise Halt('没有关闭窗口，请直接说操作指令')
        close=browserwindow.request(s)
        if close and not plan_goal and not getattr(j,'long',False):return browserwindow.run(j,close)
        name=apps.app_request(n)
        if apps.appintent.reserved(name):
            if plan_goal or getattr(j,'long',False) or apps.appintent.request(raw)!='dsh':
                raise Halt('请单独说“打开 DeepSeek Harness”或“打开 DSH”，未操作当前页面')
            import dshopen
            return dshopen.run(j)
        if name=='微信':return apps.wechat(j)
        if name and (name in flows.LAUNCH or name in flows.ALIASES or name in APPS):n='打开'+name
        m=re.fullmatch(r'(?:打开|启动|运行)(.+)',n)
        if m:
            response=flows.launch(j,m[1])
            if response:return response
        if m and m[1] in APPS:
            app=m[1]
            j.check(False)
            exe=APPS[app]
            if exe.endswith('.exe') and not os.path.isabs(exe):exe=os.path.join(os.environ.get('SystemRoot',r'C:\Windows'),'System32',exe)
            os.startfile(exe)
            return '已启动 '+app
        m=re.fullmatch(r'(?:切换到|切到|转到窗口|切换窗口到)(.+)',n)
        if m:
            hits=[(h,t) for h,t in d.windows() if m[1] in norm(t)]
            if len(hits)!=1:raise Halt('没有唯一匹配的窗口，请说更完整的窗口名')
            h,title=hits[0];j.check(False)
            if d.gui.IsIconic(h):d.gui.ShowWindow(h,9)
            flows.activate(j,h,d.gui.GetForegroundWindow());j.hwnd=h;j.wait(.12)
            return '已切换到 '+title[:32]
        if not d.usable(j.hwnd):raise Halt('先选中要操作的应用，再按 Ctrl + Alt + J')
        j.check()
        if n in ('显示编号','标记','标号','打开编号','显示标号','标记按钮','标记控件','显示按钮','编号','标记屏幕','显示标记'):
            return self.marklist(j,d.bridge.controls(j))
        if n in ('显示网格','网格','打开网格','鼠标网格','显示格子','网格模式'):return self.grid(j)
        if n.startswith(('细分','放大网格','放大第','细化')):
            q=number_cmd(re.sub(r'^(?:细分|放大网格|放大|细化)','',n))
            if not self.saved:raise Halt('请先说“显示网格”')
            h,prev,old,stamp=self.saved
            if h!=j.hwnd or prev!=d.rect(h) or time.monotonic()-stamp>16 or not q or q>len(old) or old[q-1]['role']!='Grid':raise Halt('请重新显示网格')
            a=old[q-1];return self.grid(j,(a['x'],a['y'],a['x']+a['w'],a['y']+a['h']))
        if n in ('最大化','最大化窗口','窗口最大化','最小化','最小化窗口','窗口最小化','还原窗口','恢复窗口'):
            j.emit(d.gui.ShowWindow,j.hwnd,3 if '最大' in n else 6 if '最小' in n else 9)
            return '已'+n
        m=re.fullmatch('(大幅|稍微|慢慢|快速)?(?:往|向)?(上|下)(?:滑动|滚动|滚|滑|翻|拉)(?:一下|一点|一页|两页)?',n)
        if m:
            steps=14 if m[1] in ('大幅','慢慢') or n.endswith('两页') else 2 if '一点' in n or m[1]=='稍微' else 5
            d.scroll(j,1 if m[2]=='上' else -1,steps);return '已向'+m[2]+'滚动'
        if n in KEYS:
            if n in ('粘贴','保存','撤销','回车','回车键','按回车','按下回车','刷新') or j.safe:
                self.ui.confirm(j,'确认执行「'+n+'」？')
            d.key(j,*KEYS[n]);return '已发送快捷键 · '+n
        m=re.match(r'^(?:输入文字|输入|键入|打字|写入)[：:，, ]*(.*)$',s)
        if m:
            txt=m[1]
            if not txt or len(txt)>500 or any(ord(c)<32 for c in txt):raise Halt('请指定 1 至 500 个单行字符')
            f=d.bridge.read('focus',j)
            if not f or f['secret'] or f['role'] not in ('Edit','Document','ComboBox','Spinner'):
                raise Halt('请先点入可编辑的非密码文本框')
            if not speed.auto_text(j,f,txt) and (j.safe or j.source=='voice' or f['role']=='Document' or 'terminal' in d.gui.GetClassName(j.hwnd).lower()):
                self.ui.confirm(j,'确认输入「'+txt[:52]+('…' if len(txt)>52 else '')+'」？',j.source=='voice' and not j.safe and f['role']=='Edit' and len(txt)<=52 and not RISK.search(txt))
            again=d.bridge.read('focus',j)
            if not again or again['secret'] or any(f[k]!=again[k] for k in ('role','x','y','w','h')):raise Halt('文本框发生变化，已取消')
            if flows.exe(j.hwnd)=='notepad.exe':flows.insert(j,txt)
            else:d.type_chars(j,txt)
            return '已输入 %d 个字符'%len(txt)
        if n.startswith(('屏幕问答','看看','看一下','读屏','这是什么','解释','总结','描述','当前窗口','告诉我','帮我看看','分析','翻译','这个','现在','为什么','识别')) or n.endswith(('吗','呢','什么','怎么做','怎么办')):
            img,_=self.screen(j)
            return brain.describe(j,lambda a,b:self.ui.status(j,a,b),s,img)
        hover=n.startswith(('鼠标移到','移动到','移到','悬停在','悬停'))
        double=n.startswith('双击')
        n=re.sub(r'^(?:鼠标移到|移动到|移到|悬停在|悬停|双击)','',n)
        idx=number_cmd(n)
        highlight=n.startswith(('指出','指给我','圈出','找到','标出','在哪','哪里','显示位置')) or n.endswith(('在哪','在哪里','在哪儿'))
        requested=n=='就点这个' or highlight or hover or double or n.startswith(('点击','单击','点开','点一下','点选','选择','点','打开','按下','切换','去','关闭','导出','查看','进入'))
        if idx is None and not requested:
            if n.startswith(('删除','支付','付款','发消息','卸载','发送','购买','转账','格式化')):raise Halt('请手动完成此类操作')
            if j.source=='voice':
                if not plan_goal and getattr(self.ui,'chatDSH',False) is True and not getattr(j,'long',False):
                    import dshroute,frontdesk
                    if not (dshroute._PRIVATE.search(n) or dshroute._LOCAL.search(n) or dshroute._SCREEN.search(n) or dshroute._ENGLISH_COMMAND.search(s.casefold())):
                        return frontdesk.delegate(self,j,s,'explicit')
                return talk.chat(self,j,s)
            img,_=self.screen(j)
            return brain.describe(j,lambda a,b:self.ui.status(j,a,b),s,img)
        goal=re.sub(r'^(?:点击|单击|点开|点一下|点选|选择|点|打开|按下|指出|指给我|圈出|找到|标出|显示位置)','',n)
        goal=re.sub(r'(?:的)?(?:按钮|选项|在哪里|在哪儿|在哪)$','',goal)
        if not goal and idx is None:raise Halt('请告诉我要找哪个按钮')
        box=d.rect(j.hwnd);chosen=None;visual=False;guess=False
        reference=getattr(self,'pointed',None);self.pointed=None
        if n in ('点它','点击它','点这个','点击这个','就点这个','点刚才那个','点击刚才那个'):
            if not reference:raise Halt('先说“指出”加按钮名，再说“点它”')
            h,oldbox,a,stamp=reference
            if h!=j.hwnd or oldbox!=box or time.monotonic()-stamp>12:raise Halt('上次标记失效，请重新指出')
            self.saved=(h,oldbox,[a],stamp);idx=1
        byid=idx is not None
        if byid:
            if not self.saved:raise Halt('先说“显示编号”，再指定要点击的编号')
            h,prev,old,stamp=self.saved
            if h!=j.hwnd or prev!=box or time.monotonic()-stamp>16 or not 0<idx<=len(old):raise Halt('编号已失效，请重新显示编号')
            a=old[idx-1]
            if fresh is a and getattr(j,'long',False) and time.monotonic()-stamp<.12 and a['role'] not in ('Visual','Grid'):
                chosen=a
            elif a['role']=='Grid':
                chosen=a;visual=True
            else:
                chosen=next((v for v in d.bridge.controls(j) if all(v[k]==a[k] for k in ('cx','cy','role','name'))),None)
            if not chosen:raise Halt('画面已变化，请重新显示编号')
        else:
            items=d.bridge.controls(j)
            hits=[v for v in items if norm(v['name'])==goal] or decide.pick(items,goal)
            if len(hits)>1:return self.marklist(j,items)
            if hits:chosen=hits[0]
            else:
                guess=True
                status=lambda a,b:self.ui.status(j,a,b)
                import screenocr
                if screenocr.allowed(goal):
                    deskplan.guard(j)
                    img,box=self.screen(j)
                    chosen=screenocr.locate(j,img,box,goal)
                    if chosen:status('已核实画面文字',goal)
                if not chosen:chosen=brain.choose(j,status,goal,items)
                if not chosen:
                    img,box=self.screen(j);visual=True
                    chosen=brain.locate(j,status,goal,img,box,items)
        if not chosen:raise Halt('无法确定位置，请换个描述或显示编号')
        if visual and chosen.get('role') not in ('Grid','Visual'):visual=False
        if guess and chosen['name'] and sum(v['name']==chosen['name'] for v in items)>1:
            import layoutmap
            chosen=layoutmap.spatial(items,goal,chosen) or chosen
        x,y=chosen['cx'],chosen['cy'];label=chosen['name'] or '编号 '+str(chosen['id'])
        if box!=d.rect(j.hwnd) or not d.owns(j.hwnd,x,y):raise Halt('目标移动或被遮挡，请移开遮挡窗口')
        if highlight:
            if not visual and chosen['role']!='OCR':self.pointed=(j.hwnd,box,chosen,time.monotonic())
            self.ui.mark(j,[chosen],5);return '已指出 · '+label
        if hover:
            d.glide(j,x,y);return '鼠标已移到 · '+label
        self.saved=None
        before=d.sample(x,y)
        dangerous=decide.risky(chosen['name'],chosen['role'])
        why=decide.reason(j,chosen,plan_goal or goal,(guess or corrected or plan_goal is not None) and chosen['role']!='OCR',double,visual)
        if why:
            self.ui.mark(j,[chosen],20)
            self.ui.confirm(j,why+' · 核对标记后确认'+('双击' if double else '点击')+'「'+label[:26]+'」？',j.source=='voice' and not (dangerous or j.safe or double or guess or visual))
            self.ui.mark(j,[],0);j.wait(.11)
            if d.changed(before,x,y):raise Halt('目标区域已变化，取消点击')
        if box!=d.rect(j.hwnd):raise Halt('窗口位置已变，取消点击')
        def verify():
            if box!=d.rect(j.hwnd):raise Halt('窗口位置已变，取消点击')
            if chosen['role'] in ('Visual','Grid'):return
            check=d.bridge.read(f'point {x} {y}',j,.65)
            if not check or check['secret'] or not check['enabled']:raise Halt('无法再次确认控件，取消点击')
            if chosen['role']=='OCR':
                if d.changed(before,x,y) or (check.get('role') in decide.ROLES and (not check['name'] or decide.risky(check['name'],check['role']))):raise Halt('识别区域已变化，取消点击')
                return
            if check['name']!=chosen['name'] or check['role']!=chosen['role']:
                if RISK.search(check['name']) or not any((v['name'],v['role'],v['cx'],v['cy'])==(chosen['name'],chosen['role'],x,y) for v in d.bridge.controls(j)):raise Halt('控件已变化，取消点击')
        d.click(j,x,y,verify)
        if double:
            j.wait(.04);d.click(j,x,y,verify)
        j.wait(.085,False)
        if d.gui.GetForegroundWindow()!=j.hwnd:return '已点击 · '+label+'，窗口已切换'
        if not visual and speed.navigation(j,chosen):
            focus=d.bridge.read('focus',j,.40)
            if focus and not focus['secret'] and focus['name']==chosen['name'] and focus['role']==chosen['role']:
                return '已聚焦 · '+label
        return '已点击 · '+label+('，区域有变化' if d.changed(before,x,y) else '，未检测到变化')

