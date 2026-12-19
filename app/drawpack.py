"""Non-manufacturing orthographic layout from the validated millimetre model."""
from projectstate import Rebuild
from officebom import rows
import io
def bounds(parts):
    axes=[[min(p[4+i]-p[i+1]/2 for p in parts),max(p[4+i]+p[i+1]/2 for p in parts)] for i in range(3)]
    return axes,[b-a for a,b in axes]
def drawing(parts):
    axes,span=bounds(parts);types=rows(parts)
    f=lambda n:f'{n:.3f}'.rstrip('0').rstrip('.')
    dim=' × '.join(map(f,span))+' mm'
    panels=[]
    def view(cx,cy,u,v,label):
        scale=min(382/span[u],228/span[v])
        w,h=span[u]*scale,span[v]*scale
        l,t=cx-w/2,cy-h/2
        elements=[f'<text x="{cx}" y="{cy-166}" text-anchor="middle" class="tag">{label}</text>']
        for p in parts:
            x=l+(p[u+4]-axes[u][0])*scale;y=t+h-(p[v+4]-axes[v][0])*scale
            a=p[u+1]*scale;b=p[v+1]*scale
            if v==1 and p[0]=='cylinder':
                shape=f'<circle cx="{x}" cy="{y}" r="{a/2}"/>'
            else:shape=f'<rect x="{x-a/2}" y="{y-b/2}" width="{a}" height="{b}"/>'
            elements.append('<g stroke="#16405a" stroke-width="1.6" fill="#4f95b4" fill-opacity=".08">'+shape+'</g>')
            if p[0]=='cylinder':
                elements.append(f'<path d="M{x} {y-b/2-6}v{b+12}" stroke="#26827e" stroke-dasharray="8 4 2 4"/>')
        elements.append(f'''<g stroke="#16776d" fill="none" stroke-width="1.3"><path d="M{l} {t+h+5}v38m{w} 0v-38M{l} {t+h+32}h{w}M{l-5} {t}h-40v{h}h40"/>
        <path d="M{l-6} {t+h+38}l12 -12m{w-12} 12l12 -12M{l-51} {t+6}l12 -12m-12 {h+12}l12 -12"/></g>
        <text x="{cx}" y="{t+h+55}" text-anchor="middle">{f(span[u])}</text>
        <text transform="translate({l-55},{cy})rotate(-90)" text-anchor="middle">{f(span[v])}</text>''')
        return ''.join(elements)
    for args in [(315,307,0,2,'01　正视投影　X / Z'),(885,307,1,2,'02　侧视投影　Y / Z'),(315,719,0,1,'03　俯视投影　X / Y')]:
        panels.append(view(*args))
    markup='''<html><meta charset=utf-8><style>@page{size:A3 landscape;margin:0}body{margin:0;font:17px "Microsoft YaHei";color:#12324b}section{width:420mm;height:297mm;overflow:hidden;break-after:page}svg{width:100%;height:100%}text{fill:#21536a}.tag{font-size:20px;font-weight:bold;fill:#10766d}.title{font-weight:bold;font-size:32px;fill:white}</style>'''
    def page(title,body,index):
        return f'''<section><svg viewBox="0 0 1320 933"><rect width="1320" height="933" fill="#ffffff"/><rect width="1320" height="93" fill="#12324b"/><text class="title" x="51" y="58">{title}</text><text x="1266" y="56" text-anchor="end" style="fill:white;font-size:23px">DOHMOO　/　{index:02}</text>{body}<path stroke="#8faabd" d="M45 884h1230"/><text x="50" y="916">投影独立缩放，轮廓叠加以核对位置。单位 mm，尺寸以数字为准。概念核对用，未校核公差和连接结构。</text><text x="1260" y="916" text-anchor="end">{len(parts)} 件</text></svg></section>'''
    body=''.join(panels)+f'''<path stroke="#cadce4" d="M600 115v750M36 512h1235"/><text class="tag" x="645" y="575">04　外形包络与规格</text><text x="645" y="623" style="font-size:29px">{dim}</text>'''
    for i,(k,name,x,y,z,count) in enumerate(types[:5]):
        body+=f'<text x="645" y="{669+39*i}">{k}　{name}　 {f(x)} × {f(y)} × {f(z)}　 /　{count} 件</text>'
    if len(types)>5:body+='<text x="1020" y="861">完整规格见明细页</text>'
    markup+=page('装配核对图　 /　外形尺寸',body,1)
    for first in range(0,len(parts),14):
        body=''
        for i,p in enumerate([None]+parts[first:first+14]):
            y=153+i*49
            if p:
                group=next(r for r in types if tuple(r[2:5])==tuple(p[1:4]) and (r[1]=='圆柱')==(p[0]=='cylinder'))
                vals=[f'{first+i:02}',group[0],group[1]]+list(map(f,p[1:]))
            else:vals=['序号','规格','形状','X 尺寸','Y 尺寸','Z 尺寸','中心 X','中心 Y','中心 Z']
            if i%2==0:body+=f'<rect x="45" y="{y-30}" width="1225" height="46" fill="#edf6fa"/>'
            for k,v in enumerate(vals):body+=f'<text x="{67+132*k}" y="{y}">{v}</text>'
        markup+=page('零件位置　 /　圆柱 X、Y 均为直径',body,2+first//14)
    return markup+'</html>'
def export(j,folder,parts):
    from playwright.sync_api import sync_playwright
    from tankdesk import CHROME
    j.check(False)
    with sync_playwright() as pw:
        b=pw.chromium.launch(headless=True,executable_path=CHROME,args=['--disable-background-networking'])
        try:
            p=b.new_page();p.set_content(drawing(parts));p.evaluate('document.fonts.ready')
            p.pdf(path=folder/'装配核对图.pdf',prefer_css_page_size=True,print_background=True)
        finally:b.close()
def verify(data,parts):
    import pypdfium2 as pdf
    try:
        doc=pdf.PdfDocument(data['装配核对图.pdf'])
        try:
            if len(doc)!=1+(len(parts)+13)//14:raise ValueError()
            for i in range(len(doc)):
                p=doc[i];t=p.get_textpage();s=t.get_text_bounded();t.close();p.close()
                lines=[' '.join(row.split()) for row in s.splitlines()]
                if len(s)<50 or f'DOHMOO / {i+1:02}' not in lines[0]:raise ValueError()
                fmt=lambda n:f'{n:.3f}'.rstrip('0').rstrip('.')
                if i==0:
                    if ' × '.join(map(fmt,bounds(parts)[1]))+' mm' not in lines:raise ValueError()
                else:
                    kinds=rows(parts)
                    for num in range((i-1)*14,min(i*14,len(parts))):
                        part=parts[num]
                        k=next(r for r in kinds if tuple(r[2:5])==tuple(part[1:4]) and (r[1]=='圆柱')==(part[0]=='cylinder'))
                        if ' '.join([f'{num+1:02}',*k[:2],*map(fmt,part[1:])]) not in lines:raise ValueError()
        finally:doc.close()
    except Exception as err:raise Rebuild('图纸页数或内容有误') from err

