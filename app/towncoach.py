"""Learn verified navigation recoveries. Never use a model to buy, accept, deliver or reset."""
import re,json,time,hashlib
import gem,desktop as d
from townservice import _read,_write
SAFE=('关闭','返回','回到小镇','回小镇 ›','收进图纸册','收下图纸','我知道了','知道了','稍后再说','回加工坊','返回加工坊','继续加工','继续打磨','返回小镇','回到加工坊','返回邮局')
def normalized(buttons):
    return [' '.join(b[0].split()) for b in buttons]
def key(buttons):
    shape=sorted(set(re.sub(r'[\d.,]+','#',x) for x in normalized(buttons)))
    return hashlib.sha256(json.dumps(shape,ensure_ascii=False).encode()).hexdigest()[:20]
def observed(buttons):
    return bool(set(normalized(buttons)).intersection({'工坊设置','今日账本','帮客人加工宝石','去抛光','开始剥皮','原石铺','加工坊'}))
def restore(j,p,book='townlessons.json',seen=None,report=None):
    j.check(False)
    if p.url!=gem.URL or getattr(j,'settling',None)!=None or getattr(j,'delivery_before',None)!=None:return False
    text,bs=gem.view(p);names=normalized(bs)
    if len(bs)>14 or '确认重置' in text or '确认清除' in text:return False
    choices=[x for x in SAFE if names.count(x)==1]
    if not choices:return False
    fingerprint=key(bs)
    if seen is not None:
        if fingerprint in seen or len(seen)>=5:return False
        seen.add(fingerprint)
    table=_read(book).get('rules',{})
    rule=table.get(fingerprint,{})
    reused=rule.get('action') in choices and rule.get('success',0)>0
    if reused:label=rule['action']
    else:
        label=choices[0]
        if len(choices)>1:
            import brain,talk
            if not brain.ready():return False
            prompt='请选择唯一可安全关闭遮挡或返回加工的导航按钮，不要接受任务、花钱、结算或重置。只回复从1开始的编号，无法判断返回0。'+json.dumps(choices,ensure_ascii=False)
            result=brain.ask(talk.ChatHandle(j),lambda *a:None,prompt,budget=8)
            if not result.isdecimal() or not 1<=int(result)<=len(choices):return False
            label=choices[int(result)-1]
    before=re.search(r'([\d,]+) Lv\.', ' '.join(text.split()))
    if not before:return False
    j.check(False)
    now=gem.view(p)[1]
    if key(now)!=fingerprint or normalized(now).count(label)!=1:return False
    b=now[normalized(now).index(label)]
    if b!=bs[names.index(label)]:return False
    gem.click(p,b)
    good=False
    for _ in range(7):
        j.check(False);p.wait_for_timeout(125)
        after,new=gem.view(p)
        amount=re.search(r'([\d,]+) Lv\.', ' '.join(after.split()))
        if amount and amount[1]!=before[1]:break
        if amount and key(new)!=fingerprint and observed(new):
            good=True;break
    if good:
        table[fingerprint]={'action':label,'success':int(rule.get('success',0))+1,'replays':int(rule.get('replays',0))+int(reused)}
    else:table.pop(fingerprint,None)
    _write(book,rules=dict(list(table.items())[-64:]))
    if report:report('replay' if reused else 'discover',label,good)
    return good


def summary():
    rows=[r for r in _read('townlessons.json').get('rules',{}).values() if r.get('action') in SAFE]
    return '宝石小镇已验证 %d 种返回操作，成功复用 %d 次。'%(len(rows),sum(r.get('replays',0) for r in rows))+('已记住'+ '、'.join(sorted({r['action'] for r in rows}))+'。' if rows else '')
