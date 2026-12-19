"""Per-day ledger and explicit income/commission policies for the visible shop."""
import re,json,time,os
import desktop as d,gem,merchant
from townservice import _write,_read
def value(t):
    return int(t.replace(',',''))
class Manager:
    def __init__(self,j,p):
        self.j=j;self.p=p
        j.mode='auto';j.quota=10**8;j.earned=0;j.before_collect=self.precollect;j.settling=None
        self.data=_read('townstate.json')
        self.current=self.data.get('day',0)
        j.balance=self.data.get('coins',0)
        self.newday(self.current)
        if self.data.get('accepted'):
            self.followed=True;self.offer=self.data['accepted'];self.post=True
        self.seen='';self.stale=0;self.last_written=None
    def newday(self,day):
        self.current=day
        self.recoveries=set()
        self.visits={};self.cutting=False;self.facet=False;self.design='椭圆';self.finished_visit=False;self.checked_post=False;self.receipt=False
        self.post=False;self.offer='';self.source_checked=False;self.bought=False
        self.made=False;self.followed=False;self.selected=False
        self.in_work=False;self.finished=False;self.j.shaped=False;self.j.cut=0
        self.j.shape='椭圆';self.j.earned=0
    def update(self,phase,**kv):
        self.data.update(day=self.current,phase=phase,coins=self.j.balance,**kv)
        if self.data!=self.last_written:
            _write('townstate.json',**self.data)
            self.last_written=dict(self.data)
    def precollect(self):self.update('核对工费',pending=self.j.balance)
    def record(self,day,coins,orders,paid):
        path=d.ROOT/'town-days.jsonl'
        row=dict(day=day,coins=coins,orders=orders,deliveries=paid)
        with path.open('a',encoding='utf8') as f:f.write(json.dumps(row)+'\n')
    def pick(self,pattern):
        b=self.find(pattern)
        if not b:return False
        self.j.check(False);gem.click(self.p,b)
        if getattr(self.j,'trace_actions',False):
            path=d.ROOT/'town-actions.jsonl'
            if path.exists() and path.stat().st_size>524288:os.replace(path,path.with_suffix('.previous.jsonl'))
            with path.open('a',encoding='utf8') as f:
                f.write(json.dumps(dict(day=self.current,time=int(time.time()),pid=os.getpid(),action=' '.join(b[0].split())[:45],coins=self.j.balance),ensure_ascii=False)+'\n')
        return True
    def find(self,pattern):
        return next((b for b in self.items if re.search(pattern,b[0])),None)

    def tick(self):
        from townlogic import turn
        j=self.j;p=self.p
        txt,self.items=gem.view(p);s=' '.join(txt.split())
        find=self.find;pick=self.pick
        money=re.search(r'([\d,]+) Lv\.',s)
        if not self.items or not money:
            return False
        j.balance=value(money[1])
        home=re.match(r'琢光镇 第 (\d+) 天',s)
        if home and int(home[1])!=self.current:
            if getattr(self,'expected_balance',None)!=None:
                if j.balance!=self.expected_balance:return False
                self.expected_balance=None
            self.newday(int(home[1]))
        step=next((k for k in ['营业结算','来料加工完成','交付委托','选宝石','客人的宝石','沿着这颗晶体','拖入切型','我的材料','开店手记'] if k in s),s.split(' ')[1])
        progress=re.search(r'(定形|抛光) (\d+)%',s)
        self.update(progress[0] if progress else step)
        if j.settling:
            if '来料加工完成' in s and '到账' in s:
                fee=re.search(r'工费\s*([\d,]+)',s)
                if fee and j.balance==j.settling+value(fee[1]):
                    j.earned+=1;j.settling=None
                    self.update('已核对工费',orders=self.data.get('orders',0)+1,pending=0)
                    return pick('^关闭$')
            return False
        if getattr(j,'delivery_before',None):
            if j.balance>j.delivery_before and ('已寄出' in s or '到账' in s):
                j.delivery_before=None;self.finished=True;self.followed=False
                self.update('委托到账',accepted='',deliveries=self.data.get('deliveries',0)+1,pending=0)
                return pick('^关闭$') or pick('^小镇$')
            return False
        import townstory
        story=townstory.step(self,s,home)
        if story is not None:return story
        if find('^交付委托') and self.followed:
            self.update('等待委托回款',pending=j.balance)
            return turn(p,j)
        if find('^收进图纸册|^收下图纸|^回小镇 ›'):return pick('^收进图纸册|^收下图纸|^回小镇 ›')
        if '营业结算' in s and find('^进入第'):
            if self.followed:return False
            count=re.search(r'交委托 (\d+) 单',s)
            final=re.search(r'手头金币 [\d,]+ → ([\d,]+)',s)
            if not count or not final:return False
            if value(final[1])!=j.balance:
                tickets=re.search(r'门票 ([\d,]+) (?:其他|支出)',s)
                if not tickets or value(final[1])!=j.balance+value(tickets[1]):return False
                j.balance=value(final[1])
                self.expected_balance=j.balance
            if self.data.get('closed')!=self.current:
                self.record(self.current,j.balance,j.earned,int(count[1]))
                self.update('已结算',closed=self.current)
                if self.current<=8:p.screenshot(path=str(d.ROOT/'tests'/('day%d.png'%self.current)))
            pick('^进入第');p.wait_for_timeout(1900)
            if self.current>=8:j.wait(3,False)
            return True
        if find('^打烊，查看结算'):
            if self.followed or '逾期' in s or '未交付' in s:return False
            return pick('^打烊，查看结算')
        if home and find('^委托邮局$'):
            if not self.post:return pick('^委托邮局$')
            if self.followed:return pick('^首饰工坊$') if self.offer!='裸石' else pick('^委托邮局$')
            if self.in_work:return pick('^委托邮局$')
            if self.finished or j.earned>=self.target():return pick('^结束今天$')
            return pick('^加工坊$')
        if '待接委托' in s and '已接' in s:
            self.post=True
            if not re.search(r'已接 0\b',s):
                if not self.followed:raise d.Halt('有尚未核对的委托，不跳过营业日')
                if find('^交付订单$'):
                    self.update('等待委托回款',pending=j.balance)
                    j.delivery_before=j.balance;return pick('^交付订单$')
                return pick('^跟做这单$')
            kind=next((k for k in ('星芒胸针','单石戒指','单石吊坠','复古吊坠','裸石','吊坠 · 复古','戒指 · 简约') if k in s),'')
            self.offer=kind
            j.shape='圆形' if '胸针' in kind else '水滴' if '吊坠' in kind else '椭圆'
            if self.in_work:
                self.in_work=False
                if self.qualified and kind and ('材料已齐' in s or '还缺' not in s) and find('^交 (?:200|400) 接单$'):
                    self.followed=True;self.update('接单',accepted=kind);return pick('^交 (?:200|400) 接单$')
            # Prefer disclosed stones. Never accept an order on an unrevealed rough.
            if not self.source_checked and kind and '裸石' not in kind and '待接委托 1 ' in s and j.balance>25000:
                self.source_checked=True
                return pick('^原石铺$')
            return pick('^加工坊$')
        if '明日换货' in s and '剩' in s:
            if find('^去开石'):return pick('^去开石')
            buy=find('^买下原石')
            if buy:
                price=re.search(r'买下原石\s*([\d,]+)',buy[0])
                if self.bought or not price or '未露色' in s or value(price[1])>min(7500,j.balance//12):
                    self.bought=True;return pick('^关闭$')
                self.bought=True;self.in_work=True;self.qualified=False
                return pick('^买下原石')
            if self.bought or '已满' in s:return pick('^加工坊$')
            if find('^露') and '已售出' not in s:return pick('^露')
            return pick('^加工坊$')
        if '估价明细' in s and self.in_work and find('^关闭$'):
            return pick('^关闭$')
        if self.in_work and '我的材料' in s and find('^帮客人加工宝石$'):
            return pick('^委托邮局$')
        if '我的材料' in s and find('^帮客人加工宝石$'):
            return pick('^结束今天$') if j.earned>=self.target() or self.finished else pick('^帮客人加工宝石$')
        if '客人的宝石' in s and find('^接单打磨'):return pick('^接单打磨 · 蓝宝石') or pick('^接单打磨')
        if '拖入切型' in s and self.in_work:
            if not j.shaped and find('^'+j.shape+'，'):
                j.shaped=True;return pick('^'+j.shape+'，')
            cut=re.search(r'预计 ([0-9.]+) ct',s)
            self.qualified=bool(cut and float(cut[1])>=.3 and '金线内有裂纹' not in s)
        if '看成品' in s and self.followed and '选藤叶纹样' not in s and '偏好精致' not in s and not find('^应用$'):return pick('^看成品')
        if '图纸册' in s and self.followed and '料齐' in s:
            return pick(r'^(精工款|基础款)[\s\S]*料齐')
        if self.followed and '确认制作' in s and '比卖裸石多' not in s:return False
        if home and self.finished and find('^结束今天$'):return pick('^结束今天$')
        if '加工坊 ↑' in s or (self.followed and re.search(r'首饰工坊 (?:\d+级 )?↑',s)):
            return turn(p,j)
        return False
    def target(self):return 1
    def loop(self):
        self.j.check(False)
        if self.data.get('pending'):raise d.Halt('上次在结算时中断，需先核对存档金币')
        self.j.trace_actions=True
        while True:
            self.j.check(False)
            if self.p.is_closed():return
            txt,controls=gem.view(self.p)
            if txt!=self.seen and ('开店手记' in txt or '我的材料' in txt) and '打磨' not in txt:
                fingerprint=(tuple(b[0] for b in controls),self.data.get('coins'),self.data.get('crown'))
                self.visits[fingerprint]=self.visits.get(fingerprint,0)+1
                if self.visits[fingerprint]>8:
                    raise d.Halt('重复进入同一页面，已保留进度 · '+str(self.data.get('chapter','主线'))) 
            self.stale=self.stale+1 if txt==self.seen else 0;self.seen=txt
            if self.stale>=4 and not (self.data.get('pending') or self.j.settling or getattr(self.j,'delivery_before',None)):
                import towncoach
                if towncoach.restore(self.j,self.p,seen=self.recoveries):
                    self.update('已核实并记住返回操作')
                    self.stale=0;continue
            if self.stale>13:
                if gem.URL==self.p.url and (d.ROOT/'tests').is_dir():
                    self.p.screenshot(path=str(d.ROOT/'tests'/'town-held.png'))
                raise d.Halt('游戏画面没有进展，暂停于'+str(self.data.get('phase','游戏内')))
            if self.tick():self.p.wait_for_timeout(130)
            else:self.p.wait_for_timeout(540)

