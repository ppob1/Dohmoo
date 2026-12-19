"""Town management. Operate only the rendered controls of the enrolled game."""
import re,math,time
import gem,merchant,desktop as d
def stroke(p,j,points,delay=5):
    j.check(False)
    if p.url!=gem.URL:raise d.Halt('游戏已切换')
    p.mouse.move(*points[0]);p.mouse.down()
    try:
        for point in points[1:]:
            j.check(False);p.mouse.move(*point)
            if delay:p.wait_for_timeout(delay)
    finally:p.mouse.up()
    p.wait_for_timeout(405)
    return True
def turn(p,j):
    txt,items=gem.view(p);s=' '.join(txt.split())
    money=re.search(r'([\d,]+) Lv\.',s)
    if money:j.balance=int(money[1].replace(',',''))
    def find(pat):
        return next((b for b in items if re.search(pat,b[0])),None)
    def pick(pat):
        b=find(pat)
        if b:
            j.check(False);gem.click(p,b);return True
    if '在边上划一刀' in s or '沿边再切一刀' in s:return stroke(p,j,[(252,y) for y in range(220,661,10)])
    if '再切大一点' in s or '换一边切' in s or '没露色' in s:
        j.cut=getattr(j,'cut',0)+1
        if j.cut>5:return False
        return stroke(p,j,[([413,336,378,295,352][j.cut-1],y) for y in range(210,681,11)])
    if '沿着这颗晶体剥皮' in s:
        import numpy as np,io
        from PIL import Image
        rgb=np.array(Image.open(io.BytesIO(p.screenshot())).convert('RGB'),dtype='int16')[210:638,70:604]
        y,x=np.where((rgb[:,:,0]>70)&(rgb[:,:,0]>rgb[:,:,2]+25))
        if len(x):
            pts=[]
            for top in range(0,420,21):
                span=x[(y>=top)&(y<top+21)]
                if len(span)<10:continue
                line=[(70+v,219+top) for v in range(int(span.min()),int(span.max())+1,10)]
                pts.extend(line[::1 if top%2 else -1])
            if pts:return stroke(p,j,pts[:145],3)
    if '已过磨' in s and not find('^辅助收尾') and '按住金点' in s:
        return merchant.turn(p,j,'定形 1% '+txt,items)
    if '来料加工完成' in s and '到账' in s:
        if j.settling:
            fee=re.search(r'工费\s*([\d,]+)',s)
            if not fee or j.balance-j.settling!=int(fee[1].replace(',','')):return False
            j.earned+=1;j.settling=None
        return False
    if '宝石已入库' in s:return False
    if pick('^先磨这颗'):return True
    if '拖入切型' in s and '按这个切型' not in s:
        if getattr(j,'shape','')=='水滴' and find('^水滴，') and not getattr(j,'shaped',False):
            j.shaped=True;return pick('^水滴，')
        if pick('^打磨(?:椭圆|圆形|水滴)刻面$'):return True
    if '交付委托' in s and find('^交付委托'):
        j.delivery_before=j.balance;return pick('^交付委托')
    if '我的材料' in s or '工坊图鉴' in s:return False
    if '选宝石 0/1' in s and ('偏小' in s or '主石合适' in s):
        opts=p.get_by_role('checkbox',name=re.compile('主石合适|偏小'))
        if opts.count()==1:
            j.check(False);opts.first.click();p.wait_for_timeout(370);return True
    if '选宝石 1/1' in s and '去装饰' in s:return pick('^去装饰')
    if '自由装饰' in s and '应用' in s and '精致' in s and '2/2' in s:return pick('^应用$')
    if '看成品' in s and '✓ 可交付' in s:
        if '偏好精致' in s and '0/2' in s:
            return pick('^枝叶每件') or pick('^自由装饰')
        return pick('^看成品')
    if '选藤叶纹样' in s:return pick('^藤叶') or pick('^纹样')
    if '图纸册' in s and '选石' in s and '料齐' in s:return pick('^(基础款|精工款)[\\s\\S]*料齐')
    return merchant.turn(p,j,txt,items)

def run(j):
    import gamehub
    from playwright.sync_api import sync_playwright
    if (d.ROOT/'gem-orders.bin').exists():raise d.Halt('先恢复有待结算的有限订单')
    with sync_playwright() as pw:
        from townservice import _read
        visible=_read('townview.json').get('visible',True)
        ctx,p=gem.open_shop(pw,not visible)
        try:
            if visible:
                import townview
                townview.show(p)
            gamehub.shop(j,p)
        finally:ctx.close()
