"""Accept a short correction only within the same foreground task and document."""
import re,time,hashlib
import desktop as d,decide
from desktop import Halt
CHANGE=re.compile(r'^(?:不对|等一下|停一下|等等)?[，,。\s]*(?:改看|改查|换成|改成|改为|换到|改到|换看)[，,。\s]*(.{1,65}?)[。！\s]*$')
def stamp(j,mode,payload):
    if getattr(j,'long',False):return
    j.turn_link=(time.monotonic(),j.hwnd,d.pid(j.hwnd),d.caption(j.hwnd),mode,payload)
def digest(src):return hashlib.sha256(repr(src).encode()).digest()
def link_table(j,s,src):
    if getattr(j,'sheet_hash',None) and j.sheet_hash!=digest(src):raise Halt('选区或内容已改变，未套用上一次条件。')
    if not re.search('合计|求和|多少笔|计数',s):return
    options=[]
    for i,key in enumerate(src[2][0]):
        values={r[i] for r in src[2][1:] if type(r[i])==str and re.fullmatch(r'[\w ]{2,20}',r[i])}
        for v in values:
            if re.search(re.escape(key)+r'\s*(?:为|等于|是|=)\s*'+re.escape(v)+r'(?=[，,。 ]|且|并|的|$)',s):
                options.append((key,v,values))
    if options:stamp(j,'sheet',(s,options,digest(src)))
def change(old,j,s):
    link=getattr(old,'turn_link',None)
    if link and link[4]=='sheet' and getattr(j,'source',None)=='voice' and s.startswith('改城'):
        s='改成'+s[2:]
    m=CHANGE.fullmatch(s.strip())
    if not m or not link or getattr(old,'cleared',False):return
    if getattr(old,'long',False):return
    at,h,pid,title,mode,data=link
    if time.monotonic()-at>55 or j.hwnd!=h or d.pid(h)!=pid or d.caption(h)!=title:return
    val=m[1].strip()
    if not re.fullmatch(r'[\w ]{2,26}',val) or decide.risky(val) or re.search('上传|写入|下载|关闭|保存|点击|输入|授权|执行|不要|取消|打开|替换|撤销|[?？]',val):return
    if mode=='nav':
        j.redirect='nav'
        return '在当前窗口查看'+val+'，直到看到'+val
    text,options,signature=data
    matches=[(key,v,n) for key,v,values in options for n in values if n!=v and val in (n,key+'为'+n,key+'改为'+n)]
    if len(matches)==1:
        key,v,n=matches[0]
        j.redirect='sheet';j.sheet_hash=signature
        return re.sub('('+re.escape(key)+r'\s*(?:为|等于|是|=)\s*)'+re.escape(v),lambda m:m[1]+n,text,count=1)
def allow(j,op,item,goal):
    if getattr(j,'redirect',None)!='nav':return
    import speed
    if op not in ('click','hover') or not item:raise Halt('改口后只允许定位和页面导航。')
    name=item.get('name','')
    if decide.risky(name) or not (speed.navigation(j,item) or (len(name)>=2 and name in goal and item.get('role') in ('Button','TabItem','TreeItem','Hyperlink'))):
        raise Halt('改口后的目标不明确，请说出具体的页面名称。')


def relisten(raw,decode):
    """Recover an ASR-clipped correction only with two matching full decodes."""
    if raw.startswith('部队改'):candidate='不对'+raw[2:]
    elif raw.startswith('改城'):candidate='改成'+raw[2:]
    else:candidate='改'+raw
    m=CHANGE.fullmatch(candidate)
    if not m or not re.fullmatch(r'[\w ]{2,14}',m[1]) or decide.risky(m[1]) or re.search('不|没|别|关|删|开|取消|确认|付款|上传|执行|保存|发送|输入|同意|授权|点击|提交',m[1]):return raw
    hits=0
    for pad in (1600,4000,4800,2400):
        s=decode(pad)
        if re.search('不要|不能|不准|别|取消|没有|假如|如果|停止',s):return raw
        if s==candidate:hits+=1
        if hits>=2:return candidate
    return raw

