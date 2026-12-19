"""Select relevant UIA controls, retaining original ids and geometry."""
import re
from desktop import Halt
def shortlist(rows,goal):
    def rank(v):
        s=v['name'].strip().lower()
        if not s:return -1
        if len(s)>1 and s in goal.lower():return 100+min(len(s),20)
        common=sum(1 for k in range(min(48,len(s)-1)) if s[k:k+2] in goal.lower())
        return 5*common+2*bool(v['focus'])+int(v['role']=='Edit')
    chosen=sorted(rows,key=rank,reverse=True)[:88]
    return [(v['id'],v['role'],v['name'][:54],bool(v['focus']),v['cx'],v['cy']) for v in sorted(chosen,key=lambda v:v['id'])]
def spatial(rows,goal,item):
    if not item['name']:return
    group=[v for v in rows if v['name']==item['name']]
    if len(group)<2:return
    # Apply only modifiers that explicitly belong to this name.
    m=re.search(r'(最左边|最右边|最上面|最下面|左侧|右侧|左边|右边|上方|下方|上面|下面|左上角|右上角|左下角|右下角|最左|最右|最上|最下)(?:的)?[「“]?'+re.escape(item['name']),goal)
    if m:
        for ch,axis,sign in [('左','cx',1),('右','cx',-1),('上','cy',1),('下','cy',-1)]:
            if ch not in m[1]:continue
            edge=min(sign*v[axis] for v in group)
            group=[v for v in group if sign*v[axis]-edge<=12]
    else:
        anchors=[v for v in rows if len(v['name'])>=2 and v['name']!=item['name'] and re.search(re.escape(v['name'])+r'(?:这一行|这行|那一行|同行|所在行|右边|右侧)(?:的)?[「“]?'+re.escape(item['name']),goal)]
        if len(anchors)==1:
            a=anchors[0]
            group=[v for v in group if abs(v['cy']-a['cy'])<=max(7,min(a['h'],v['h'])//2) and ('右' not in goal or v['cx']>a['cx'])]
    if len(group)!=1:raise Halt('有同名控件。可以说“点击右侧的设置”，或用显示编号指定位置')
    return group[0]

