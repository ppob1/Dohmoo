"""Experience distilled as tool vocabulary and validation evidence, not executable steps."""
import re,time,collections
import taskhistory
def path(e):return e.book.path.with_name('workskill.bin')
def clear(e):path(e).unlink(missing_ok=True)
def terms(goal):
    words=re.findall(r'[a-z]{2,}|[\u4e00-\u9fff]+',goal.lower())
    return {k for w in words for k in ([w] if w.isascii() else [w[n:n+2] for n in range(len(w)-1)])}
def tags(room,goal):
    import hashlib
    return {hashlib.sha256(t.encode()).hexdigest()[:16] for t in terms(goal)}|{p.suffix.lower() for p in room.files.values()}
def hint(e,j,room,goal):
    if not j.remember:return []
    keys=tags(room,goal)
    try:items=taskhistory.read_blob(path(e))
    except Exception:j.memory_warning=True;return []
    chosen=[]
    for r in items:
        common=set(r['tags'])&keys
        if len(common)>=3:chosen.append((len(common)/len(keys.union(r['tags'])),r['pattern']))
    chosen.sort(key=lambda r:-r[0])
    return [r[1] for r in chosen[:2]]
def learn(agent):
    if not agent.j.remember or agent.j.cancel.is_set():return
    funcs=set();reviewed=False;corrected=set()
    for r in agent.history:
        a=r['tool']
        if r['ok'] and a['op']=='query':
            funcs.update(re.findall(r'\b(?:COUNT|SUM|AVG|MEDIAN|MAX|MIN|ROUND|GROUP BY|ORDER BY|DISTINCT|JOIN|CASE|HAVING|ROW_NUMBER|UNION ALL|WHERE)\b',a['sql'].upper()))
            reviewed=True
        if not r['ok'] and a['op'] in ('report','query','read','excel','finish'):corrected.add(a['op'])
    if not reviewed:return
    pattern={'上次用过且可运行的运算':sorted(funcs),'已回读的输出':sorted(agent.exported),'出现过失败的工具':sorted(corrected)}
    notes=[]
    errors=' '.join(str(r['result']) for r in agent.history if not r['ok'])
    for clue,tip in [('syntax error','列名可能与保留字冲突，使用双引号引用列名'),('no such column','以读到的原表头为准，不要用缩写代替'),('数字未出现','正文之前先计算所需指标，附上结果，不要自行拼数'),('比较措辞','比较前标明单位和比较列，核对排序'),('常量','从输入表计算，不能用常量模拟记录')]:
        if clue in errors:notes.append(tip)
    if notes:pattern['注意']=notes
    file=path(agent.e)
    keys=sorted(tags(agent.room,agent.goal))
    cache=[r for r in taskhistory.read_blob(file) if r['tags']!=keys]
    taskhistory.write_blob(file,[{'tags':keys,'pattern':pattern}]+cache[:63])
def check_report(body,tables,notes=()):
    if not tables:return
    numeric={float(n) for text in notes for n in re.findall(r'[-+]?\d+(?:\.\d+)?',text)}
    for t in tables.values():
        for row in t[1:]:
            for x in row:
                try:numeric.add(float(x))
                except (ValueError,TypeError):
                    if isinstance(x,str) and len(x)<500:
                        for literal in re.findall(r'(?<![\w.])[-+]?\d+(?:\.\d+)?',x):numeric.add(float(literal))
    # Report text must be anchored to a value on the supporting tables.
    numbers=re.findall(r'(?<![A-Za-z0-9])[-+]?\d+(?:\.\d+)?',re.sub(r'(?m)^\s*\d+[、.)．]\s*','',body))
    missing=[n for n in numbers if float(n) not in numeric]
    if missing:raise ValueError('报告中的数字未出现在所附表格中 '+str(missing[:5])+'。请查询并附表，或删掉没有逐项依据的数字，只写表内事实。')
def needed(goal):
    return [k for k,s in [('excel',r'excel|工作簿|xlsx'),('report',r'网页|html')] if re.search(s,goal,re.I) and not re.search(r'(?:不需要|不要|无需|不用)(?:生成|交付)?\s*(?:'+s+r')',goal,re.I)]
