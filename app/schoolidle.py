"""Interruptible, one-shot, low priority review. Never starts an application or controls the desktop."""
import threading,time
import desktop as d,brain,studylog,academy,studymethod
class Quiet:
 def __init__(self,host):self.host=host
 @property
 def remember(self):return bool(self.host.remember and self.host.autoStudy)
 def status(self,*args):pass
def cancel(e):
 j=getattr(e,'_review_job',None)
 if j:j.stop()
def schedule(e,source,kind,delay=10):
 from types import SimpleNamespace
 if not getattr(e.ui,'autoStudy',False) or not studylog.enabled(e,source):return
 if source.cancel.is_set() or kind not in studymethod.DESCRIPTIONS:return
 cancel(e)
 j=d.Run(0);j.background=True;j.remember=True;j.confirm=lambda *a:(_ for _ in ()).throw(d.Cancelled())
 e._review_job=j
 ctx=SimpleNamespace(book=e.book,ui=Quiet(e.ui))
 def run():
  try:
   j.wait(delay,False)
   if source.cancel.is_set() or e.job is not source or not ctx.ui.remember or not brain.ready():return
   if getattr(getattr(e.ui,'speaker',None),'playing',False):return
   db=studylog.load(ctx)
   if db['paused']:return
   if any(s['kind']==kind and s.get('reason')=='手动停用' for s in db['skills']):return
   existing=academy.current(db,kind)
   if existing and existing['state']=='active':return
   if kind=='tank':
    import tankstudy
    seen=set(x for r in db['skills'] if r['kind']=='tank' for x in r['source'])
    seen.update(db.get('tank_draft',{}).get('source',[]))
    fresh=[s for s in db['samples'] if s['kind']=='tank' and s['metrics'].get('stages') and s['id'] not in seen]
    if len(fresh)>=2:
     draft=tankstudy.propose(ctx,j,db)
     if draft:studylog.commit(ctx,j,lambda state:state.update(tank_draft=draft))
    return
   if not existing:
    prev=[v for v in db['skills'] if v['kind']==kind]
    seen=set(i for v in prev for i in v['source'])
    new=[r for r in db['samples'] if r['kind']==kind and r['id'] not in seen]
    if len(new)<2:return
    existing=studymethod.distill(ctx,j,kind)
   if existing and kind!='tank':academy.cycle(ctx,j,kind)
  except d.Cancelled:pass
  except Exception as ex:
   if not j.cancel.is_set():e.ui.error('idle review '+type(ex).__name__)
  finally:
   if e._review_job is j:e._review_job=None
 thread=threading.Thread(target=run,name='Local review',daemon=True)
 thread.start()
 return thread

