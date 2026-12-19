"""Story goals have priority over repeat customer polishing."""
import re,gem
def step(m,s,home):
    if '珠宝展厅 ↑' in s and '预计票房' in s and '营业结算' not in s and '结束第' not in s and '号展柜 选一件' not in s and m.find('^结束今天 · 结算') and not m.followed:
        prices=[(int(k[1]),int(k[2])) for k in re.finditer(r'(20|40|70) 金币 预计 (\d+) 人',s)]
        if prices and '门票 ' in s:
            demand=getattr(m,'visitors_left',0)
            price=max(prices,key=lambda x:(min(x[1],demand),x[1]*x[0]))[0]
            if '门票 '+str(price)+' ' not in s:return m.pick('^'+str(price)+r'\s*金币')
            if getattr(m,'finished_visit',False) and not m.data.get('closed')==m.current:return m.pick('^结束今天 · 结算')
            return m.pick('^小镇$')
    if '营业结算' in s and m.find('^进入第'):return None
    if m.find('^收取门票，查看结算'):
        if m.followed or '逾期' in s or '未交付' in s or not re.search(r'展厅门票 [\d,]+ 人 × \d+ = [\d,]+ 金币',s):return False
        return m.pick('^收取门票，查看结算')
    if '小镇日历 今天' in s and m.find('^关闭$'):return m.pick('^关闭$')
    if m.find('^收进图纸册'):return m.pick('^收进图纸册')
    if '六个展柜都能用了' in s:return m.pick('^主线') or m.pick('^关闭$')
    if '点亮旧灯塔' in s and '主线 ·' in s and m.find('^关闭$'):
        return m.pick('^找[一-龥]{1,6}$') or m.pick('^去听') or m.pick('^关闭$')
    if '五枚勋章集齐了' in s and m.find('^为珠宝展揭幕$'):
        m.update('珠宝展揭幕',chapter='小镇珠宝展 5/5',crown='已合成')
        return m.pick('^为珠宝展揭幕$')
    if '打造月桂冠冕' in s and m.find('^去做月桂冠冕'):
        needs=s.split('还缺')[-1].split('集齐')[0] if '还缺' in s else ''
        shape=next((k for k in ('水滴','圆形') if k in needs),'')
        m.update('筹展 · '+('还缺'+needs.strip() if shape else '制作月桂冠冕'),chapter='筹展 4/5 · 月桂冠冕',crown=shape or '制作')
        m.j.shaped=False;m.j.cut=0;m.j.moved=False
        return m.pick('^去加工坊$' if shape else '^去做月桂冠冕$')
    if m.data.get('crown')=='制作' and '月桂冠冕' in s and '去上柜' in s and m.find('^关闭$'):
        m.update('筹展 · 加冕',crown='已合成')
        return m.pick('^关闭$')
    if m.data.get('crown')=='制作' and not m.followed:
        if '首饰工坊 · 1 → 2 级' in s and '筹展 4/5' in s and '扩建费 16,000 金币' in s and m.j.balance>=120000:
            return m.pick('^升级 · 16,000 金币$')
        if '高级定制 月桂冠冕' in s and m.find('^看成品'):
            if not getattr(m,'metal',False):
                m.metal=True
                if m.pick('^白金'):return True
            for slot,style in [('桂叶 原色','翡翠'),('花枝 无花','小白花'),('额饰 素边','星坠')]:
                if slot in s:return m.pick('^'+style+r'\s+＋') or m.pick('^'+slot[:2])
            return m.pick('^看成品')
        if '高级定制 月桂冠冕' in s and m.find('^确认制作$'):
            fee=re.search(r'典藏款总工费 ([\d,]+)',s)
            if not fee or int(fee[1].replace(',',''))>min(4000,m.j.balance//15) or '比卖裸石多' not in s:return False
            m.update('合成 · 月桂冠冕')
            return m.pick('^确认制作$')
        if '高级定制 月桂冠冕' in s and '选宝石' in s and '/3' in s:
            if '选宝石 3/3' in s:return m.pick('^去装饰')
            role='主石合适|偏小|水滴' if '选宝石 0/3' in s else '侧石|圆形'
            options=m.p.get_by_role('checkbox',name=re.compile(role),checked=False)
            for n in range(options.count()):
                b=options.nth(n)
                if b.is_visible() and b.is_enabled():
                    m.j.check(False);b.click();m.p.wait_for_timeout(400);return True
            return False
        if '首饰工坊' in s and '图纸册' in s and m.find(r'^典藏款\s+可用\s+月桂冠冕'):
            return m.pick(r'^典藏款\s+可用\s+月桂冠冕')
    if m.data.get('crown') in ('水滴','圆形') and not m.followed:
        shape=m.j.shape=m.data['crown']
        if '估价明细' in s and m.find('^关闭$'):return m.pick('^关闭$')
        if '我的材料' in s and m.find('^帮客人加工宝石$'):
            if getattr(m,'cutting',False):
                m.cutting=False;return m.pick('^小镇$')
            m.cutting=True
            return m.pick('^开石$') or m.pick('^继续$')
        if '拖入切型' in s:
            m.cutting=True
            if not m.j.shaped and m.find('^'+shape+'，'):
                m.j.shaped=True;return m.pick('^'+shape+'，')
            return m.pick('^按这个切型打磨') or m.pick('^打磨'+shape+'刻面')
        if '加工坊 ↑' in s and not m.find('^结束聊天$'):
            import townlogic
            return townlogic.turn(m.p,m.j)
    if '第一张请柬' in s and m.find('^小满一家$'):return m.pick('^小满一家$')
    if '请柬寄到了' in s and m.find('去布展'):
        m.update('开幕请柬 · 小满一家',chapter='我的第一场珠宝展 4/5')
        return m.pick('去布展')
    if '号展柜' in s and '选一件裸石或首饰' in s and '首展' in s:return m.pick('人气.*首展|人气')
    if '我的第一场珠宝展 · 5/5' in s and '第一张门票' in s:
        m.update('小满买下第一张票',chapter='我的第一场珠宝展 5/5')
        return m.pick('^关闭$')
    if '为珠宝节攒口碑'==m.data.get('chapter') and not m.find('^结束聊天$'):
        import townfestival
        result=townfestival.plan(m,s,home)
        if result is not None:return result
    if '星光祝福已生效' in s:return m.pick('^收下宝石$')
    if m.find('^首次免费许愿$'):return m.pick('^首次免费许愿$')
    if '估价明细' in s and m.find('^挑选首饰款式') and not m.followed:
        return m.pick('^✦ 许愿升至.+首次免费$') or m.pick('^挑选首饰款式')
    if '首饰工坊 ↑' in s and not m.followed and m.data.get('chapter'):
        if '看可用' in s and m.find(r'^(基础款|精工款)\s+可用'):
            return m.pick(r'^基础款\s+可用') or m.pick(r'^精工款\s+可用')
        if '选宝石 1/1' in s and '主石合适' in s:return m.pick('^去装饰')
        if '自由设计' in s and m.find('^应用$') and '2/2 件' in s:return m.pick('^应用$')
        if '自由设计' in s and m.find('^看成品'):
            if '自由装饰 0/2' in s and m.pick('^羽翼每件'):return True
            if '纹样 经典' in s and '2/2 件' in s:
                if m.pick(r'^星芒\s+星月'):return True
                if '其他纹样' not in s and m.pick('^纹样'):return True
            return m.pick('^看成品')
        if m.find('^确认制作$'):
            fee=re.search(r'总工费 ([\d,]+)',s)
            if not fee or int(fee[1].replace(',',''))>min(3000,m.j.balance//15) or '比卖裸石多' not in s:return False
            m.update('主线 · 为海报制作首饰')
            return m.pick('^确认制作$')
    if '新作完成' in s and m.find('^去选海报主角'):return m.pick('^去选海报主角')
    if '作品留在库里' in s and '开幕海报' in s:return m.pick('^挑一件首饰')
    if '作品仍归你' in s:return m.pick(r'ct\s*›$')
    if '开幕海报' in s and m.find('^好，我去做一件'):return m.pick('^好，我去做一件')
    if home and '为珠宝节攒口碑' in s and m.find('^开店手记$') and m.find('打招呼，有新故事') and getattr(m,'greeted_day',0)!=m.current:
        b=m.find('打招呼，有新故事')
        m.j.check(False)
        loc=m.p.get_by_role('button',name=b[0],exact=True)
        if loc.count()==1:
            loc.click(force=True,timeout=1100);m.p.wait_for_timeout(480)
            m.greeted_day=m.current;return True
    if home and m.find('^结束聊天$'):
        if m.find('^给你的靴子加个记号吧$'):return m.pick('^给你的靴子加个记号吧$')
        if '雨靴小满' in s and '水滴裸石' in s and '冻结 200 金币' in s and m.j.balance>25000 and not m.followed and m.find('^接下委托$'):
            m.followed=True;m.offer='水滴裸石';m.update('小满的委托',accepted=m.offer)
            return m.pick('^接下委托$')
        if '＋1' not in s and '冻结' not in s and '接下委托' not in s and dialogue(m,s):return True
        return m.pick('^结束聊天$')
    if '小满要水滴形' in s:
        m.j.shape='水滴';m.in_work=True;m.offer='水滴裸石';m.followed=True
        m.update('主线 · 雨靴上的水滴',accepted=m.offer,chapter='我的第一场珠宝展')
        if '预计符合委托' in s and m.find('^按这个切型打磨'):return m.pick('^按这个切型打磨')
        if '打磨水滴刻面' not in s:return m.pick('^水滴，')
        if '预计符合委托' not in s:return False
        return m.pick('^打磨水滴刻面')
    if '主线 · 2/3' in s and m.find('^试试另一种切型'):return m.pick('^试试另一种切型')
    if m.find('^结束聊天$') and '＋1' in s:
        m.update('已收下剧情奖励')
        m.j.wait(.85,False)
        return True
    if m.find('^结束聊天$') and re.search(r'主线 · \d+/\d+',s):
        return dialogue(m,s)
    if m.find('^结束聊天$'):return m.items[-1][0]=='结束聊天' and m.pick('^结束聊天$')
    if m.find('^收进开店手记$'):return m.pick('^收进开店手记$')
    if '已接 0' in s and '待接委托' in s and m.data.get('chapter'):
        return m.pick('^港口来信[\\s\\S]*未读') or m.pick('^小镇$')
    if '我的材料' in s and m.data.get('chapter') and m.find('^帮客人加工宝石$') and not m.followed:
        return m.pick('^小镇$')
    if not m.followed and m.data.get('chapter') and '原石铺 ↑' not in s and '明日换货' not in s and m.find('^小镇$') and m.find('^主线 ·') and not m.find('^结束聊天$'):
        return m.pick('^小镇$')
    if home and '开店手记' in s and m.find('^开店手记$') and not m.find('^打烊'):
        if m.data.get('crown')=='制作' and '做月桂冠冕' not in s:m.update('筹展 · 加冕',crown='已合成')
        tasks=[b for b in m.items if b[0].endswith('›') and not re.search(r'\d+/\d+',b[0])]
        task=tasks[-1] if tasks else None
        if task:
            visitors=re.search(r'展厅累计来客 (\d+)/(\d+)',s)
            if visitors and not getattr(m,'finished_visit',False):
                m.visitors_left=max(0,int(visitors[2])-int(visitors[1]))
                m.finished_visit=True
                return m.pick('^珠宝展厅$')
            chapter=re.search(r'我的第一场珠宝展 \d/5',s)
            m.update('主线 · '+task[0].splitlines()[0],chapter=chapter[0] if chapter else tasks[0][0].strip(' ›\n')[:40])
            if not re.search('打烊|结束今天|重置|重新开店|支付|购买|接下|花费|售出',task[0]):
                return m.pick('^'+re.escape(task[0])+'$')
        return False
    return None

def dialogue(m,s):
    """Only choose replies that follow the NPC dialog's close control."""
    import brain,talk
    idx=m.items.index(m.find('^结束聊天$'))
    choices=[b for b in m.items[idx+1:] if not re.search('解锁|小镇|工坊|夜航码头|珠宝店|结束今天|手记|账本|原石铺|邮局|宝石库|许愿池|展厅',b[0]) and re.fullmatch('[\u4e00-\u9fff，！。？、]{2,18}',b[0]) and not re.search('买|付|花费|出售|卖|接单|确认|重置|放弃|打烊|冻结|金[币额]|清空|扣|充值|结算|消耗|删除|销毁|捐|交出|交付|换取|交换|赠送|送出',b[0])]
    if not choices:return False
    if len(choices)>1 and brain.ready():
        prompt='你在宝石小镇。为了推进灯塔主线，选择最合适的故事回复。只返回一个从 1 开始的序号，不确定回复 0。'+s.split('主线 ·')[-1][:320]+str([(n+1,b[0]) for n,b in enumerate(choices)])
        ans=brain.ask(talk.ChatHandle(m.j),lambda *a:None,prompt,budget=8)
        if not ans.isdigit() or not 1<=int(ans)<=len(choices):return False
        target=choices[int(ans)-1]
    else:target=choices[0]
    m.update('剧情对话 · '+target[0])
    if target not in gem.view(m.p)[1]:return False
    return m.pick('^'+re.escape(target[0])+'$')

