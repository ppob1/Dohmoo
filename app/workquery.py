"""Bounded SELECT over local values. No model-supplied code, file I/O or extensions."""
import sqlite3 as sql,re,time,math,statistics
def ident(n):return '"'+n.replace('"','""')+'"'
class Median:
    def __init__(self):self.v=[]
    def step(self,x):
        if x is not None:self.v.append(float(x))
    def finalize(self):return statistics.median(self.v) if self.v else None
FUNCS=set('abs avg coalesce count dense_rank first_value group_concat ifnull instr lag lead length like lower ltrim max median min nullif rank replace round row_number rtrim substr substring sum total trim upper typeof iif'.split())
def auth(action,t,col,db,trig):
    if action==sql.SQLITE_SELECT:return sql.SQLITE_OK
    if action==sql.SQLITE_READ and re.fullmatch(r'[ft]\d+',t):return sql.SQLITE_OK
    if action==sql.SQLITE_FUNCTION and col.lower() in FUNCS:return sql.SQLITE_OK
    return sql.SQLITE_DENY
def number(vs):
    return all(x is None or type(x) in (int,float,bool) or (type(x)==str and re.fullmatch(r'-?(?:0|[1-9]\d{0,12})(?:\.\d+)?',x)) for x in vs)
def query(j,tables,q,sources=None):
    if not isinstance(q,str) or len(q)>2200 or not re.match(r'\s*(?:SELECT|WITH)\b',q,re.I):raise ValueError('仅限单条 SELECT 查询')
    c=sql.connect(':memory:')
    try:
        c.create_aggregate('median',1,Median)
        c.execute('PRAGMA temp_store=MEMORY')
        c.execute('PRAGMA trusted_schema=OFF')
        for key,rows in tables.items():
            if not re.fullmatch(r'[ft]\d+',key):raise ValueError('非法表编号')
            spec=','.join(ident(n)+(' NUMERIC' if number(v) else '') for n,v in zip(rows[0],zip(*rows[1:]))) if len(rows)>1 else ','.join(map(ident,rows[0]))
            c.execute('CREATE TABLE '+key+'('+spec+')')
            c.executemany('INSERT INTO '+key+' VALUES('+','.join('?'*len(rows[0]))+')',rows[1:])
        c.execute('PRAGMA query_only=ON')
        for k,n in [(sql.SQLITE_LIMIT_LENGTH,64000),(sql.SQLITE_LIMIT_EXPR_DEPTH,40),(sql.SQLITE_LIMIT_COLUMN,50),(sql.SQLITE_LIMIT_COMPOUND_SELECT,10),(sql.SQLITE_LIMIT_VDBE_OP,8000)]:c.setlimit(k,n)
        if hasattr(sql,'SQLITE_DBCONFIG_DQS_DML'):c.setconfig(sql.SQLITE_DBCONFIG_DQS_DML,False)
        reads=set()
        def restrict(action,t,col,db,trig):
            if action==sql.SQLITE_READ and db in (None,'main') and t in tables:reads.add(t)
            return auth(action,t,col,db,trig)
        c.set_authorizer(restrict)
        end=time.monotonic()+1.8
        c.set_progress_handler(lambda:int(time.monotonic()>end or j.cancel.is_set()),2000)
        cur=c.execute(q)
        if not reads or any(not re.search(r'\bFROM\b',s,re.I) for s in re.split(r'\bUNION(?:\s+ALL)?\b',q,flags=re.I)):
            raise ValueError('不允许把答案直接写成常量表。请查询真实数据列，跨表时按关联键 JOIN，再计算。')
        if sources is not None:sources.update(reads)
        head=[x[0] for x in cur.description]
        if len(set(n.casefold() for n in head))!=len(head) or any(len(n)>90 for n in head):raise ValueError('请用不同短别名')
        out=[head]
        for r in cur:
            if len(out)>500 or len(out)*len(head)>6000:raise ValueError('结果太大，请先聚合或限制行数')
            if any(isinstance(v,bytes) or type(v)==float and not math.isfinite(v) or len(str(v))>2048 for v in r):raise ValueError('结果含长文本或非法值，请重选列')
            out.append(list(r))
        return out
    finally:c.close()
