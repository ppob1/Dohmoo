"""Conservative local recovery for named, non-destructive commands in mixed speech."""
import numpy as np,re,identity,accent
ALLOWED={'打开微信','打开记事本','打开浏览器','打开计算器','打开资源管理器','显示编号'}
BLOCK=re.compile(r'不|别|没|否|莫|勿|禁止|无需|取消|停止|假如|如果|输入|写|搜|发|转|删|确认|密|付|说|叫|念|读|例如|举例|听|测试|演示|复制|粘贴|记录|点击|设为|打开.*打开|然后|接着|或者|改成|改为|能否|吗|[?？]')
def focus(audio,text,name,decode,verify=None):
    if not name or not 16000<len(audio)<16000*9 or identity.addressed(text,name)[0]:return text
    if BLOCK.search(text):return text
    tails=[rest for i in range(1,len(text)) for called,rest in [identity.addressed(text[i:],name)] if called]
    if len(tails)!=1 or not tails[0].startswith(tuple(ALLOWED)):return text
    a=np.asarray(audio,np.float32)
    energy=np.sqrt(np.mean(a[:len(a)//320*320].reshape(-1,320)**2,axis=1))
    power=np.convolve(energy,np.ones(6)/6,'same')
    peak=power.max()
    if peak<.005 or not np.isfinite(peak):return text
    # Anchor to the loudest continuous group. Do not let an unrelated trailing
    # voice two seconds later set the boundary of the foreground command.
    center=int(power.argmax());seen=set();found=[]
    for factor,pad in ((.28,12),(.35,15),(.21,11),(.40,20)):
        v=np.where(power>=peak*factor)[0]
        spans=np.split(v,np.flatnonzero(np.diff(v)>24)+1)
        group=next(g for g in spans if center in g)
        start,end=max(0,group[0]-3),min(len(energy),group[-1]+pad)
        if (start,end) in seen or start<5 or not 32<=end-start<=175:continue
        if np.mean(energy[:start])>peak*.32:continue
        seen.add((start,end))
        s=decode(np.pad(a[start*320:end*320],(3200,4000)))
        called,tail=identity.addressed(s,name)
        if not called and name==identity.DEFAULT and s.startswith('多么'):
            # Allowed only when the full mix already has an exact wake alias.
            called,tail=True,s[2:]
        if BLOCK.search(s):return text
        if not called:continue
        cmd=accent.repair(tail)
        if cmd not in ALLOWED:continue
        if not tails[0].startswith(cmd):return text
        found.append(cmd)
        if len(found)==2 and found[0]==found[1]:
            if verify is not None and not verify(a[start*320:end*320]):return text
            return name+'，'+found[0]
    return text

