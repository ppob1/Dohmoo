"""Named, explicit visual observations. No image, window title or UI dump on disk."""
import time,re,threading
import desktop as d,watchview,brain,scenememo,localreply,taskhistory,taskbook
from desktop import Halt
LOCK=threading.RLock()
def path(e):return e.book.path.with_name('sightlog.bin')
def clear(e):
    with LOCK:path(e).unlink(missing_ok=True)
def entries(e):
    p=path(e)
    with LOCK:
        rows=taskhistory.read_blob(p)
        valid=[r for r in rows if 0<=time.time()-r[0]<30*86400]
        if rows!=valid:taskhistory.write_blob(p,valid)
        return valid
def remember(e,j,name,answer):
    if not j.remember or not localreply.clean(name+answer) or taskbook.private.search(name+answer):
        raise Halt('未开启任务记忆或画面含敏感字段，未写入。')
    with LOCK:
        rows=entries(e)
        if not rows or rows[-1][1:]!=[name,answer]:
            j.check()
            if j.voice_hold:raise Halt('已暂停。')
            taskhistory.write_blob(path(e),(rows+[[time.time(),name,answer]])[-256:])
def run(e,j,s):
    sequence=re.fullmatch(r'长期记录画面变化[，,：: ]*([\w-]{1,24})[。 ]*',s)
    if sequence:
        if not j.remember:raise Halt('请先开启任务记忆。')
        name=sequence[1]
        answer=scenememo.handle(e,j,'连续记录画面变化，'+name+'的数值或状态分别是什么')
        if not answer.startswith('观察到'):return answer
        remember(e,j,name,answer)
        return answer+' 已归入「'+name+'」。'
    m=re.fullmatch(r'(记住当前画面|回顾画面记录|忘掉画面记录)[，,：: ]*([\w-]{1,24})[。 ]*',s)
    if not m:return
    action,name=m.groups();j.chat=True
    if not j.remember:raise Halt('请先开启任务记忆。')
    if action=='忘掉画面记录':
        with LOCK:taskhistory.write_blob(path(e),[r for r in entries(e) if r[1]!=name])
        return '已忘掉该主题的画面记录。'
    if action=='回顾画面记录':
        found=[time.strftime('%m-%d %H:%M',time.localtime(r[0]))+' '+r[2] for r in entries(e) if r[1]==name]
        return '\n'.join(found[-5:]) or '没有该主题的画面记录。'
    j.strict_visual=True
    image,box=watchview.frame(e,j);key=scenememo.key(j)
    answer=brain.ask(j,lambda a,b:e.ui.status(j,'整理可见状态',b),'请描述当前窗口与主题「'+name+'」相关的可见进度、状态、数值或错误，限80字。只陈述事实，保留数值和单位，不含个人信息、姓名或路径。',brain.scaled(image),155)
    final,rect=watchview.frame(e,j)
    if box!=rect or key!=scenememo.key(j) or watchview.patch(image,final):raise Halt('画面已变化，没有写入长期记忆。')
    remember(e,j,name,answer)
    return '记下了「'+name+'」的状态。'+answer
