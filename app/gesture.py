"""Bounded same-window press, slide, and release. No unattended button holds."""
import math,re,time
import desktop as d,flows
from desktop import Halt
def parse(s):
    s=re.sub(r'^(?:请|帮我|麻烦你|在当前窗口|用鼠标|把鼠标|把|从)+','',s.strip(' 。'))
    m=re.fullmatch(r'(?:(?:按住|摁住|长按)(?:鼠标)?(?:左键)?|鼠标左键按住)?(?:慢慢|缓慢|快速)?(?:往|向|朝)?(左上|左下|右上|右下|上|下|左|右)(?:方|边)?(?:滑动|拖动|拖拽|拉|拖|滑)([一二两三四五六七八九十百零\d]{1,5})?(?:个)?(?:像素|一点|一下)?',s)
    if m and ('拖' in s or '按住' in s or '摁住' in s or '长按' in s or m[1] in ('左','右')):
        z=m[2] or ('65' if '一点' in s else '200')
        return ('cursor',m[1],z)
    m=re.fullmatch(r'(.{1,30}?)(?:慢慢)?(?:拖动|拖拽|拖|拉)到(.{1,30})',s)
    if m:return ('pair',m[1],m[2])
def amount(t):
    from actions import number
    if t.isdigit():return int(t)
    if t.count('百')==1:
        a,b=t.split('百')
        return number(a or '一')*100+number(b.lstrip('零') or '零')
    return number(t)
def drag(j,start,end,slow=False):
    if not 12<=math.dist(start,end)<=1900:raise Halt('请指定 12 到 1900 像素的窗口内拖动')
    if not all(d.owns(j.hwnd,*p) for p in (start,end)):raise Halt('拖动范围超出窗口或有遮挡')
    d.glide(j,*start)
    j.wait(.035)
    d.hands_off()
    if math.dist(d.gui.GetCursorPos(),start)>3 or not d.owns(j.hwnd,*start):raise Halt('起点已变化')
    prev=start;duration=1.55 if slow else min(1.12,.27+math.dist(start,end)/1400)
    j.emit(d.api.mouse_event,d.con.MOUSEEVENTF_LEFTDOWN,0,0,0,0)
    try:
        j.wait(.091)
        t=time.perf_counter()
        while True:
            j.check()
            if math.dist(d.gui.GetCursorPos(),prev)>15:raise Halt('已让出鼠标')
            k=min(1,(time.perf_counter()-t)/duration);q=k*k*(3-2*k)
            prev=tuple(round(x+(y-x)*q) for x,y in zip(start,end))
            if not d.owns(j.hwnd,*prev):raise Halt('路径被遮挡，已松开')
            j.emit(d.api.SetCursorPos,prev)
            if k>=1:break
            j.wait(.009)
        j.wait(.053)
    finally:d.api.mouse_event(d.con.MOUSEEVENTF_LEFTUP,0,0,0,0)
def run(engine,j,s,req):
    from actions import RISK,number_cmd,norm
    import deskplan
    deskplan.guard(j)
    kind,a,b=req
    if RISK.search(s):raise Halt('敏感目标请手动拖动')
    box=d.rect(j.hwnd)
    origin=d.gui.GetCursorPos()
    def resolve():
        if kind=='cursor':
            n=amount(b)
            if not 12<=n<=1600:raise Halt('请指定 12 到 1600 像素')
            return origin,(origin[0]+n*(('右' in a)-('左' in a)),origin[1]+n*(('下' in a)-('上' in a)))
        rows=d.bridge.controls(j)
        def target(t):
            i=number_cmd(t) if t.endswith('号') else None
            if i is not None:
                if not engine.saved:raise Halt('先显示编号')
                h,r,old,stamp=engine.saved
                if h!=j.hwnd or r!=box or time.monotonic()-stamp>16 or not 1<=i<=len(old):raise Halt('编号失效')
                v=old[i-1]
                hits=[x for x in rows if all(x[k]==v[k] for k in ('cx','cy','name','role'))]
            else:hits=[x for x in rows if norm(x['name'])==norm(t)]
            if len(hits)!=1 or not hits[0]['name'] or RISK.search(hits[0]['name']):raise Halt('无法唯一确认拖动目标')
            return hits[0]['cx'],hits[0]['cy']
        return target(a),target(b)
    p,r=resolve()
    if not all(d.owns(j.hwnd,*v) for v in (p,r)):raise Halt('起点或终点不在当前窗口')
    for x,y in [p,r]:
        f=d.bridge.read(f'point {x} {y}',j)
        if not f or f['secret'] or RISK.search(f['name']):raise Halt('无法确认拖动区域安全')
    if j.safe or kind=='pair' or flows.exe(j.hwnd)=='explorer.exe':
        engine.ui.mark(j,[dict(cx=x,cy=y,id=i+1,name='拖动') for i,(x,y) in enumerate((p,r))],20)
        j.confirm('核对拖动方向。由 1 拖到 2，可能移动内容。')
        engine.ui.mark(j,[],0);j.wait(.12)
    if d.rect(j.hwnd)!=box or resolve()!=(p,r):raise Halt('窗口或目标发生变化')
    if kind=='cursor' and not j.safe and flows.exe(j.hwnd)!='explorer.exe' and math.dist(origin,d.gui.GetCursorPos())>10:raise Halt('起点已移动')
    drag(j,p,r,'慢' in s)
    engine.saved=None
    return '已拖动并松开 · '+str(round(math.dist(p,r)))+' 像素'

