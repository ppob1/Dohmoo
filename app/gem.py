"""Play only through rendered controls in a dedicated, persistent browser profile."""
import os,sys,re,time,json
from pathlib import Path
from playwright.sync_api import sync_playwright
import flows,desktop as d
from dohmoo_config import get
URL=get('gem_url')
def open_shop(pw,quiet=False):
    if not URL.startswith('https://'):raise d.Halt('请在 local.json 设置宝石工坊 gem_url')
    c=pw.chromium.launch_persistent_context(str(d.ROOT/'GemProfile'),executable_path=str(flows.BROWSER),headless=quiet,viewport={'width':1130,'height':780},locale='zh-CN',accept_downloads=False,args=['--window-position=12,30','--window-size=1170,890','--disable-background-networking','--disable-sync','--mute-audio'])
    p=c.pages[0] if c.pages else c.new_page()
    p.set_default_timeout(2600)
    p.goto(URL,wait_until='domcontentloaded',timeout=41000)
    p.get_by_role('button').first.wait_for(timeout=25000)
    p.wait_for_timeout(650)
    return c,p
def view(p):
    if p.url!=URL:raise d.Halt('已离开宝石工坊')
    return p.evaluate("""()=>{let items=[];for(let el of document.querySelectorAll('button,[role=button],canvas,input[type=range]')){
    let b=el.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2;
    if(b.width<1||b.height<1||el.disabled||!el.contains(document.elementFromPoint(x,y)))continue;
    items.push([el.getAttribute('aria-label')||el.innerText.trim()||el.tagName,Math.round(x),Math.round(y),Math.round(b.width),Math.round(b.height)])}
    return [document.body.innerText,items]}""")
def click(p,btn):
    if btn not in view(p)[1]:raise d.Halt('游戏按钮变化')
    p.mouse.click(btn[1],btn[2],delay=42)
    p.wait_for_timeout(360)


HELP='宝石小镇 · 内置技能（琢光镇）\n说“帮我玩宝石小镇一单”自动经营，“打开宝石小镇”手动玩，“宝石小镇进度”查询剩余单数，“继续经营宝石小镇”恢复。默认自动做三单，只在独立游戏存档内操作。'
def request(text):
    t=re.sub(r'[。！ ，,：:、]','',text)
    t=re.sub('^(?:麻烦你|请你|请|帮我|你帮我|给我|替我|先|现在|开始)+','',t)
    t=re.sub('(?:吧|一下吧|谢谢|好吗)$','',t)
    t=re.sub(r'(?:宝石小镇|宝石小缜|宝石工坊|琢光镇|宝石物语)(?:这个游戏|的游戏|游戏)?','宝石小镇',t)
    if re.fullmatch('(?:一直|持续|后台|连续)(?:自动)?(?:帮我)?(?:玩|经营)宝石小镇|(?:让)?宝石小镇(?:一直|持续|后台|连续)(?:自动)?经营',t):return 'forever',0
    if t in ('停止宝石小镇','暂停宝石小镇','停止经营宝石小镇','停止后台经营','别玩宝石小镇了'):return 'stop',0
    if t in ('观看宝石小镇','看宝石小镇','看你玩宝石小镇','让我看看宝石小镇','显示宝石小镇','显示宝石小镇窗口','看看宝石小镇','让我看你玩宝石小镇','让我看着你玩宝石小镇'):return 'watch',0
    if t in ('宝石小镇经验','查看宝石小镇经验','宝石小镇学到了什么','宝石小镇学会了什么'):return 'lessons',0
    if t in ('宝石小镇状态','查看宝石小镇状态','后台经营状态'):return 'status',0
    if t in ('宝石小镇','查看我的技能宝石小镇','查看技能宝石小镇','介绍宝石小镇技能','宝石小镇技能','宝石小镇怎么玩','你会玩宝石小镇吗'):return 'help',0
    if t in ('宝石小镇进度','查看宝石小镇进度','查询宝石小镇进度'):return 'progress',0
    if re.fullmatch('(?:打开|启动|进入)(?:一下)?宝石小镇',t):return 'manual',0
    if re.fullmatch('继续(?:自动)?(?:经营|玩)?宝石小镇',t):return 'resume',0
    verb=r'(?:自动经营|经营|玩|自动玩|玩一下|玩一玩|玩下|执行技能|使用我的技能|调用技能|用技能|运行技能|执行个人技能|使用技能|代玩|挂机|打理)'
    m=re.fullmatch(r'(?:'+verb+r'(?:一下)?宝石小镇(?:技能)?(?:并?自动经营|并?经营|加工|做|接|完成|赚金币)?|打开宝石小镇(?:然后|并)?自动经营|宝石小镇自动经营)([一二两三四五六七八九十\d]{1,2})?单?',t)
    if not m:return
    from actions import number
    count=number(m[1]) if m[1] else 3
    if not 1<=count<=10:raise d.Halt('每轮支持 1 至 10 单')
    return 'auto',count
class Journal:
    """Single writer under Engine.lock. Write pending *before* submitting a job."""
    def __init__(self,engine,j):
        from taskbook import Book
        self.e=engine; self.j=j
        self.store=Book(engine.book.path.parent)
        self.store.path=self.store.path.with_name('gem-orders.bin')
    def read(self):
        if not getattr(self.e,'gem_disk',True):
            return self.e.book.active_order
        if not getattr(self.j,'remember',False):return None
        entries=self.store.read()
        if not entries:return None
        r=entries[0]
        if not (isinstance(r,dict) and r.get('site')==URL and type(r.get('left')) is int and 1<=r['left']<=10 and type(r.get('balance')) is int and r['balance']>=0 and type(r.get('pending')) is bool):
            raise d.Halt('无法核对旧订单，请手动核实进度再指定新单数')
        return r
    def save(self,balance,pending=False):
        left=self.j.quota-self.j.earned
        row=dict(site=URL,left=left,balance=balance,pending=pending) if left else None
        disk=getattr(self.j,'remember',False)
        if disk and row:self.store.write([row])
        elif self.store.path.exists():self.store.path.unlink()
        self.e.gem_disk=disk
        self.e.book.active_order=row
        self.e.gem_left=left;self.e.gem_uncertain=pending
    def progress(self):
        row=self.read()
        if not row:return '没有待续的宝石工坊订单。'
        if row['pending']:return '上次在结算时中断，请先手动核对金币，再指定新的单数。'
        return f"还有 {row['left']} 单待完成，上次金币 {row['balance']:,}。说“继续经营宝石工坊”恢复。"
    def resume(self):
        row=self.read()
        if not row:raise d.Halt('没有待续的订单。请说经营宝石工坊加单数')
        if row['pending']:raise d.Halt('上次在结算时中断，请先手动核对金币，再指定新的单数')
        return row['left'],row['balance']

def run(engine,j,req):
    if req[0]=='help':return HELP+' 也可说“一直玩宝石小镇”“观看宝石小镇”“宝石小镇经验”“宝石小镇状态”“停止宝石小镇”。'
    import townservice
    if req[0]=='lessons':
        import towncoach
        return towncoach.summary()
    if req[0]=='watch' or (req[0]=='manual' and townservice.running()):
        import townview
        j.check(False)
        return townview.watch(j)
    if req[0]=='stop':return townservice.stop()
    if req[0]=='status' or (req[0]=='progress' and townservice.running()):return townservice.status()
    if req[0]=='forever':
        if j.safe:j.confirm('允许持续自动经营，使用游戏金币并交付委托？')
        j.check(False)
        return townservice.start()
    if req[0]=='progress':return Journal(engine,j).progress()
    with townservice.profile_lock():
        return _play(engine,j,req)
def _play(engine,j,req):
    import merchant
    j.mode,j.quota=req;j.earned=0;j.gaming=True;j.settling=None
    log=Journal(engine,j);expected=None
    if j.mode=='progress':return log.progress()
    if j.mode=='resume':
        j.quota,expected=log.resume()
        j.mode='auto'
    j.before_collect=lambda:log.save(j.balance,True)
    status=lambda a,b:engine.ui.status(j,a,b)
    status('琢光镇 · 独立存档','正在打开游戏 · F8 可停止')
    if j.safe and j.mode=='auto':j.confirm('经营宝石工坊，将使用游戏金币进货并提交游戏委托。')
    j.check(False)
    with sync_playwright() as pw:
        ctx,p=open_shop(pw)
        try:
            if j.mode=='manual':
                status('自由游戏','退出游戏窗口或按 F8 结束')
                while not p.is_closed():
                    j.check(False);p.wait_for_timeout(130)
                return '游戏已关闭'
            last='';repeats=0;start=None;end=None
            for i in range(120+j.quota*55):
                j.check(False)
                if time.monotonic()-j.t0>720:raise d.Halt('本轮已运行 12 分钟，暂停经营')
                txt,buttons=view(p)
                s=' '.join(txt.split())
                money=re.search(r'([\d,]+) Lv\.',s)
                if money:
                    end=int(money[1].replace(',',''))
                    if start is None:
                        if expected is not None and end!=expected:
                            raise d.Halt('上次记录的金币与当前余额不同，未继续。请核实后指定新的单数')
                        start=end
                        log.save(end)
                    elif j.settling is None and end!=engine.book.active_order['balance']:
                        log.save(end)
                elif start is None:
                    if i>=8:raise d.Halt('无法读到存档金币，未执行自动经营')
                    p.wait_for_timeout(300);continue
                progress=re.search(r'(定形|抛光)\s*\d+%',s)
                step=progress[0] if progress else next((w for w in ['来料加工完成','交付委托','客人的宝石','预计符合委托','我的材料','选型','原石铺'] if w in s),'观察中')
                repeats=repeats+1 if s==last else 0;last=s
                if repeats>6:raise d.Halt('游戏画面没有进展，已暂停。可说“打开宝石工坊”接手')
                if j.settling is not None and not ('来料加工完成' in txt and '到账' in txt):
                    # A slow or lost receipt must never trigger a second collection.
                    p.wait_for_timeout(350);continue
                if '来料加工完成' in txt and '到账' in txt:
                    # Only credit new receipts, once, and require the visible balance to agree.
                    before=getattr(j,'settling',None)
                    if before is not None:
                        fee=re.search(r'工费\s*([\d,]+)',s)
                        if money is None or not fee or end-before!=int(fee[1].replace(',','')) or end<=before:
                            p.wait_for_timeout(240);continue
                        j.earned+=1;log.save(end)
                        j.settling=None
                j.balance=end if money else None
                status('琢光镇 · '+step,f'金币 {end or "…"}   ·   来料加工 {j.earned}/{j.quota}   ·   F8 停止')
                if os.getenv('LP_TEST'):print(i,step,end,j.earned,flush=True)
                if j.earned>=j.quota:break
                if not merchant.turn(p,j,txt,buttons):
                    if j.earned>=j.quota:break
                    p.wait_for_timeout(700)
                    if view(p)[0]==txt:
                        raise d.Halt('未找到可靠的下一步，已暂停。可以说“打开宝石工坊”接手')
            if j.earned<j.quota or start is None or end is None:raise d.Halt('没有核实完整结算，已暂停')
            return f'完成 {j.earned} 单来料加工，金币 {start:,} → {end:,}（{end-start:+,}）'
        finally:
            if getattr(j,'settling',None) is not None:engine.gem_uncertain=True
            ctx.close()


