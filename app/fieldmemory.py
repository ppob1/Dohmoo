"""Remember verified schema roles, never source values or output paths."""
import taskhistory
from desktop import Halt
def path(engine):return engine.book.path.with_name('fieldmemory.bin')
def lookup(engine,j,head):
    if not getattr(j,'remember',False):return
    from blenddesk import header
    by_key={header(c):c for c in head}
    if len(by_key)!=7:return
    try:
        for keys in taskhistory.read_blob(path(engine)):
            if len(keys)==7 and set(keys)==set(by_key):return [by_key[k] for k in keys]
    except (Halt,KeyError,TypeError,ValueError):return
def commit(engine,j,fields):
    from blenddesk import header
    if not getattr(j,'remember',False) or j.cancel.is_set():return
    try:
        history=taskhistory.read_blob(path(engine))
        keys=[header(c) for c in fields]
        if keys not in history:taskhistory.write_blob(path(engine),[keys]+history[:63])
    except (Halt,OSError,TypeError):j.memory_warning=True
def clear(engine):path(engine).unlink(missing_ok=True)

