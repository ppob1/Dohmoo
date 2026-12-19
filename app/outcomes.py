"""Aggregate outcomes only, never commands, screenshots or user-supplied text."""
from pathlib import Path
import taskhistory,threading
lock=threading.Lock()
def path(e):return e.book.path.with_name('visual-outcomes.bin')
def clear(e):
 with lock:path(e).unlink(missing_ok=True)
def read(e,j,kind):
 if not getattr(j,'remember',False):return []
 with lock:return [row[1] for row in taskhistory.read_blob(path(e)) if row[0]==kind][-3:]
def save(e,j,kind,summary):
 if not getattr(j,'remember',False):return
 with lock:
  j.check(False)
  if j.voice_hold:return
  old=taskhistory.read_blob(path(e))
  taskhistory.write_blob(path(e),(old+[[kind,summary]])[-24:])
def game(rows,score):
 report={'总分':score}
 for k in (False,True):
  decisions=[r for r in rows if 'result' in r and r['choice'][1]==k]
  if decisions:
   report['开火' if k else '未开火']={'次数':len(decisions),'受阻':sum(r['result']['反馈']=='移动受阻' for r in decisions),
    '观察期得分':sum(r['result']['分差'] for r in decisions),'平均时长':sum(r['choice'][2] for r in decisions)//len(decisions)}
 return report

