"""At most one encrypted draft per project. Never replay commands on resume."""
import base64,hashlib,time
import taskhistory,workroom,workout
from desktop import Halt
def path(e,name):return e.book.path.with_name('draft98-'+hashlib.sha256(name.encode()).hexdigest()+'.bin')
def clear(e):
    for f in e.book.path.parent.glob('draft98-*.bin'):
        if len(f.stem)==72:f.unlink(missing_ok=True)
def checkpoint(a):
    if not a.job.remember:return
    file=path(a.e,a.room.name)
    record=dict(time=time.time(),goal=a.goal,index=a.room.index,history=a.history,used=sorted(a.used),reviews=a.reviews,
        tables={k:v for k,v in a.tables.items() if k.startswith('t')},texts={k:v[:12000] for k,v in a.texts.items() if a.room.files[k].suffix.lower() in ('.jpg','.jpeg','.png')},
        exported=a.exported,lineage={k:sorted(v) for k,v in a.lineage.items()},n=a.n,
        files={k:[base64.b64encode(v).decode(),workroom.sha(v)] for k,v in a.files.items()})
    if len(taskhistory.packed(record))>8_000_000:raise Halt('草稿超出可恢复大小。')
    taskhistory.write_blob(file,[record])
def restore(e,j,name,room):
    if not j.remember:raise Halt('续做需要先开启任务记忆。')
    records=taskhistory.read_blob(path(e,name))
    if not records or time.time()-records[0]['time']>7*86400:raise Halt('没有七天内的有效草稿。')
    record=records[0]
    if room.index!=record['index']:raise Halt('项目素材已经变化，不能沿用旧结果。请提出新目标。')
    return record
def load(a,r):
    a.n=r['n'];a.tables=r['tables'];a.history.extend(r['history']);a.used=set(r['used']);a.reviews=r['reviews']
    a.lineage={k:set(v) for k,v in r['lineage'].items()};a.exported=r['exported'];a.texts=r['texts']
    for k in a.used:
        if k not in a.texts:
            data=a.room.read(k)
            if isinstance(data,list):a.tables[k]=data
            else:a.texts[k]=data
    for k,(s,h) in r['files'].items():
        if k not in ('分析结果.xlsx','报告.html'):raise Halt('未知草稿')
        b=base64.b64decode(s,validate=True)
        if workroom.sha(b)!=h:raise Halt('草稿校验失败。')
        if k.endswith('xlsx'):workout.verify(b,a.choose({'sheets':a.exported['excel']}))
        a.files[k]=b
    a.status('继续自主项目','已恢复 '+str(len(a.history))+' 轮记录和 '+str(len(a.files))+' 份草稿')
