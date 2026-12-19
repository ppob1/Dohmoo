"""Local task history. Row bodies and the key for the exact-match index use user DPAPI."""
from contextlib import closing,contextmanager
import os,sqlite3,hmac,json
import win32crypt
from desktop import Halt

def protect(data,entropy=None):
    return win32crypt.CryptProtectData(data,'LocalPilot tasks',entropy,None,None,1)

def unlock(data,entropy=None):
    try:return win32crypt.CryptUnprotectData(data,entropy,None,None,1)[1]
    except Exception as ex:raise Halt('当前 Windows 账户无法读取任务记忆') from ex

def packed(v):
    return json.dumps(v,ensure_ascii=False,separators=(',',':')).encode('utf8')

def read_blob(path):
    if not path.exists():return []
    try:
        items=json.loads(unlock(path.read_bytes()))
        if not isinstance(items,list):raise ValueError
        return items
    except (OSError,ValueError) as ex:raise Halt('本地记录损坏或无法读取，已保留原文件') from ex

def write_blob(path,rows):
    data=protect(packed(rows))
    tmp=path.with_suffix('.tmp')
    try:
        with tmp.open('wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)

class History:
    def __init__(self,path,clean,eligible):
        self.path=path
        self.legacy=path.with_suffix('.bin')
        self.clean=clean;self.eligible=eligible

    def token(self,key,goal,kind,app):
        return hmac.digest(key,packed((self.clean(goal),kind,app)),'sha256')

    def put(self,db,key,row):
        tag=self.token(key,row['goal'],row['kind'],row['app'])
        blob=protect(packed(row),tag)
        db.execute('INSERT OR REPLACE INTO history(tag,visible,payload) VALUES(?,?,?)',
                   (tag,int(self.eligible(row['goal'])),blob))

    @contextmanager
    def connection(self,clear=False):
        # No open handles between commands. Multiple processes serialize writes.
        try:
            with closing(sqlite3.connect(self.path,timeout=3)) as db,db:
                db.execute('PRAGMA secure_delete=ON')
                db.execute('BEGIN IMMEDIATE')
                db.execute('CREATE TABLE IF NOT EXISTS metadata(id INTEGER PRIMARY KEY,wrapped BLOB NOT NULL)')
                db.execute('CREATE TABLE IF NOT EXISTS history(seq INTEGER PRIMARY KEY,tag BLOB UNIQUE NOT NULL,visible INTEGER NOT NULL,payload BLOB NOT NULL)')
                db.execute('CREATE INDEX IF NOT EXISTS recent ON history(visible,seq)')
                current=db.execute('SELECT wrapped FROM metadata WHERE id=1').fetchone()
                if clear:
                    db.execute('DELETE FROM history')
                    self.legacy.unlink(missing_ok=True)
                if not current or clear:
                    key=os.urandom(32)
                    db.execute('INSERT OR REPLACE INTO metadata VALUES(1,?)',(protect(key),))
                    if not clear:
                        # Ordered newest first in V21. Keep source until explicit clear.
                        for row in reversed(read_blob(self.legacy)):
                            self.put(db,key,row)
                else:key=unlock(current[0])
                yield db,key
        except (sqlite3.Error,ValueError,TypeError,KeyError,OSError) as ex:
            raise Halt('本机任务记忆无法读写，请检查磁盘和旧记录') from ex

    def record(self,row):
        with self.connection() as (db,key):
            self.put(db,key,row)

    def replace(self,rows):
        with self.connection(clear=not rows) as (db,key):
            db.execute('DELETE FROM history')
            for row in reversed(rows):self.put(db,key,row)

    @staticmethod
    def unpack(rows):
        return [json.loads(unlock(payload,tag)) for tag,payload in rows]

    def all(self):
        with self.connection() as (db,_):
            return self.unpack(db.execute('SELECT tag,payload FROM history ORDER BY seq DESC'))

    def page(self,page,size):
        with self.connection() as (db,_):
            total=db.execute('SELECT COUNT(*) FROM history WHERE visible=1').fetchone()[0]
            rows=db.execute('SELECT tag,payload FROM history WHERE visible=1 ORDER BY seq DESC LIMIT ? OFFSET ?',
                            (size,(page-1)*size))
            return total,[r for r in self.unpack(rows) if self.eligible(r['goal'])]

    def match(self,goal,app):
        with self.connection() as (db,key):
            tag=self.token(key,goal,'桌面',app)
            found=self.unpack(db.execute('SELECT tag,payload FROM history WHERE tag=? AND visible=1',(tag,)))
            if not found:return []
            row=found[0]
            if row['done'] and self.clean(row['goal'])==self.clean(goal) and row['app']==app and row['kind']=='桌面':
                return row.get('steps',[])
            return []

