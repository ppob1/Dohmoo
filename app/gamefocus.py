"""Visual grounding for repeated equal-sized marks. No board rules or game selectors."""
import numpy as np
import colorsys,math
from PIL import ImageDraw,ImageFont
def pitch(a,axis):
    dif=np.abs(np.diff(a.astype(np.int16),axis=axis)).max(axis=2)
    edges=(dif>37).mean(axis=1-axis)
    n=len(edges)+1
    ix=np.where(edges>.17)[0]
    if len(ix)<3:return None
    runs=np.split(ix,np.where(np.diff(ix)>3)[0]+1)
    peaks=np.asarray([round(t.mean()+.5) for t in runs])
    if not 4<=len(peaks)<=80:return None
    best=()
    for first in peaks[:5]:
        if first>.26*n:continue
        for last in peaks[-5:]:
            if last<.74*n:continue
            for k in range(3,min(18,n//15)+1):
                step=(last-first)/k
                if step<13:continue
                points=np.linspace(first,last,k+1)
                residual=np.abs(peaks[:,None]-points[None,:]).min(axis=0)
                hits=int((residual<max(2,step*.06)).sum())
                if hits<len(points)*.78:continue
                score=(hits*1.45-len(points)*.65-(residual.clip(0,5).sum()*.12),step,first,k)
                if score>best:best=score
    if not best:return None
    _,step,x,k=best
    return [round(x+step*(i+.5)) for i in range(k)],step
def colour(a):
    rgb=np.median(a.reshape(-1,3),axis=0)
    h,s,v=colorsys.rgb_to_hsv(*(rgb/255))
    if v<.16:return '黑'
    if s<.19:return '白' if v>.8 else '灰'
    return ('红','橙','黄','黄绿','绿','青绿','青','天蓝','蓝','紫','品红','粉')[round(h*12)%12]
def annotate(obs):
    # Virtual targets exist only while reasoning. Dispatch always rechecks the parent canvas.
    im=obs['image'];buttons=list(obs['controls'])
    lst=[c for c in buttons if c['kind']=='canvas' and min(c['w'],c['h'])>=120]
    if len(lst)!=1:return obs,{}
    c=lst[0];x=c['x']-c['w']//2;y=c['y']-c['h']//2
    if x<0 or y<0 or x+c['w']>im.width or y+c['h']>im.height:return obs,{}
    a=np.array(im.crop((x,y,x+c['w'],y+c['h'])).convert('RGB'))
    col,row=pitch(a,1),pitch(a,0)
    if not col or not row or abs(col[1]/row[1]-1)>.1:return obs,{}
    if len(col[0])*len(row[0])>225:return obs,{}
    # Tiny tokens aligned with cells, keep the actual centre fully visible.
    img=im.copy();draw=ImageDraw.Draw(img)
    try:font=ImageFont.truetype('arialbd.ttf',10)
    except OSError:font=ImageFont.load_default()
    virtual={};lines=[];cells={}
    for j,v in enumerate(row[0]):
        elements=[]
        for i,u in enumerate(col[0]):
            cx,cy=x+u,y+v
            k=len(buttons)+len(virtual)+1
            color=colour(a[v-3:v+4,u-3:u+4])
            virtual[k]=(c['id'],cx,cy)
            cells[i,j]=(color,k)
            elements.append(str(k)+color)
            if col[1]>=23:
                draw.text((cx-round(col[1]*.4),cy-round(row[1]*.41)),str(k),font=font,fill='white',stroke_width=1,stroke_fill='#17171c')
        lines.append(' '.join(elements))
    head='视觉网格检测（可能有误，按当前截图复核）。每行从左到右，数字为临时点击编号，颜色为中心采样。推荐直接 click 编号、points=[]。不使用上个画面的坐标。'
    unseen=set(cells);regions=[]
    while unseen:
        pt=min(unseen);unseen.remove(pt)
        tone=cells[pt][0];stack=[pt];component=[]
        while stack:
            a,b=stack.pop();component.append(cells[a,b][1])
            for adj in ((a+1,b),(a-1,b),(a,b+1),(a,b-1)):
                if adj in unseen and cells[adj][0]==tone:
                    unseen.remove(adj);stack.append(adj)
        if len(component)>=2:regions.append((len(component),tone,sorted(component)))
    tips='；'.join(f'{tone}{n}格，编号'+','.join(map(str,c[:12])) for n,tone,c in sorted(regions,reverse=True)[:6])
    if tips:head+='\n可见的上下左右同色连片（仅描述形状，是否有用取决于游戏规则）'+tips+'。若游戏明确要求再次点已选区域，请参考上次落点和选中状态，别不断切换选择。'
    return dict(obs,image=img,grid=head+'\n'+'\n'.join(lines),virtual=virtual),virtual

