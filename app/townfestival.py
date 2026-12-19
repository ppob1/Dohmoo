"""Build reputation via disclosed materials and themed commissions."""
import re,gem
def plan(m,s,home):
    find=m.find;pick=m.pick;j=m.j
    if m.data.get('chapter')!='为珠宝节攒口碑' or m.followed:return None
    if '营业结算' in s or '结束第' in s:return None
    if m.finished and not home and find('^珠宝展厅$') and '珠宝展厅 ↑' not in s and not find('^关闭$'):
        m.finished_visit=True
        return pick('^珠宝展厅$')
    if find('^关闭$') and '已鉴定 重量' in s:
        stone=re.search(r'(圆形|水滴|椭圆)刻面 (\S+) (\S+色系) 已鉴定 重量 ([\d.]+) ct .*?净度 (\d+)%',s)
        if stone:m.checked_post=stone.groups()
        else:m.checked_post=True
        return pick('^关闭$')
    if '工坊图鉴' in s and find('^查看库位和扩容'):
        if not getattr(m,'checked_post',False):
            if pick('^'+m.design+'刻面') or pick(r'^(圆形|水滴|椭圆)刻面'):return True
            m.checked_post=True
        return pick('^委托邮局$')
    if '待接委托' in s and '已接 0' in s and getattr(m,'facet',False):
        ready=getattr(m,'checked_post',False)
        if not ready:return pick('^宝石库$')
        spec=re.search(r'主石 ≥ ([0-9.]+) ct · 净度 ≥ (\d+)%',s)
        kind=next((k for k in ('胸针 · 星月','吊坠 · 复古','戒指 · 简约','裸石') if k in s),None)
        if spec and kind and isinstance(ready,tuple) and j.balance>30000 and find(r'^交 (?:200|400) 接单$'):
            shape,name,color,carat,clarity=ready
            style={'胸针 · 星月':'圆形','吊坠 · 复古':'水滴','戒指 · 简约':'椭圆'}.get(kind)
            match=shape==style if style else ('切型不限' in s or shape in s) and (color in s or name in s)
            if match and float(carat)>=float(spec[1]) and int(clarity)>=int(spec[2]):
                m.followed=True;m.offer=kind;m.post=True
                m.update('委托 · 材料已核实',accepted=kind)
                return pick('^交 (?:200|400) 接单$')
        m.finished_visit=True
        return pick('^珠宝展厅$')
    if '估价明细' in s and find('^关闭$'):
        m.facet=True
        return pick('^关闭$')
    if '我的材料' in s and find('^帮客人加工宝石$'):
        if getattr(m,'facet',False):return pick('^委托邮局$')
        if find('^开石$') or find('^继续$'):
            m.cutting=True;m.j.cut=0;m.j.shaped=False;m.j.moved=False
            return pick('^开石$') or pick('^继续$')
        if m.bought:
            m.finished_visit=True;return pick('^珠宝展厅$')
        return pick('^原石铺$')
    if ('明日换货' in s or '原石铺 ↑' in s) and not find('^去开石') and not find('^买下原石') and not find('^关闭$'):
        if find('^露') and not m.bought and '已售出' not in s and j.balance>65000:return pick('^露')
        if not getattr(m,'checked_post',False):
            m.facet=True
            return pick('^宝石库$')
        m.finished_visit=True
        return pick('^珠宝展厅$')
    if '加工坊 ↑' in s and not find('^结束聊天$'):
        import townlogic
        if '拖入切型' in s:
            shape=getattr(m,'design','圆形')
            if not j.shaped and find('^'+shape+'，'):
                j.shaped=True;return pick('^'+shape+'，')
            return pick('^按这个切型打磨') or pick('^打磨'+shape+'刻面')
        return townlogic.turn(m.p,j)
    if '待接委托' in s and '已接 0' in s and not getattr(m,'facet',False):
        m.design='圆形' if '胸针' in s else '水滴' if '吊坠' in s else '椭圆'
        m.update('为珠宝节备料 · '+m.design)
        return pick('^加工坊$')
    return None

