"""Constrained plans for visible Excel selections. No formula or code evaluation."""
from decimal import Decimal
import re,json,brain
from desktop import Halt

def plan(engine,j,goal,table,img,why=''):
    spec=('根据选区和问题只给一条 JSON 查询计划，不计算答案。'
          '格式 {"filters":[["字段","=","原文"]],"fields":["字段"],"op":"sum","id":"标识列名"}。'
          'filters 是 AND 条件，只用表内原值，保留所有条件。id 选用户要列出的编号列或首列。'
          'op 为 sum(一列之和)、product(两列逐行相乘再求和，数量乘单价时选用)、count(计数，fields为空)。'
          '字段名必须逐字匹配表头，过滤值必须在用户请求中。条件不清楚返回 {}。')
    hints={key:list(dict.fromkeys([str(r[i]) for r in table[1:]]))[:12] for i,key in enumerate(table[0])}
    prompt=spec+json.dumps({'请求':goal,'字段和样例':hints,'校验反馈':why},ensure_ascii=False)
    reply=brain.ask(j,lambda a,b:engine.ui.status(j,'Basalt 正在规划选区分析',why or b),prompt,brain.scaled(img),215)
    try:return json.loads(reply.strip().removeprefix('＇＇＇json').removeprefix('```json').removesuffix('```'))
    except ValueError:return {}
def calculate(goal,table,query):
    head=table[0]
    if not isinstance(query,dict):raise Halt('计划格式异常')
    op=query.get('op');columns=query.get('fields');tests=query.get('filters');key=query.get('id')
    if key not in head or not isinstance(columns,list) or not isinstance(tests,list):raise Halt('列名或筛选条件不完整')
    if not isinstance(op,str) or len(columns)!={'sum':1,'product':2,'count':0}.get(op) or any(k not in head for k in columns):raise Halt('运算与列名不匹配')
    if re.search('乘|×|[＊*]',goal) and op!='product':raise Halt('需要两列逐项相乘')
    if op=='count' and not re.search('笔数|计数|数量有多少|多少[行筆笔项条]|几[笔条行]',goal):raise Halt('用户未要求计数')
    if any(c not in goal for c in columns) or len(set(columns))!=len(columns):raise Halt('请直接使用用户说出的数值列名')
    if op=='product' and not re.search('乘|×|[＊*]',goal):raise Halt('请明确说明两列相乘。')
    if op=='sum' and not re.search(r'求和|合计|总额|金额|总计',goal):raise Halt('请选择具体运算。')
    if any(re.search('(?:列出|列明|显示)'+re.escape(c),goal) and key!=c for c in head):raise Halt('输出标识列必须与问题一致')
    idx=[head.index(c) for c in columns];checks=[]
    for test in tests:
        if not isinstance(test,list) or len(test)!=3 or test[0] not in head or test[1]!='=':raise Halt('仅支持列值相等条件')
        i=head.index(test[0]);v=str(test[2])
        if not v or v not in goal or not any(str(r[i])==v for r in table[1:]):raise Halt('筛选值不属于指定列')
        if any(v in str(r[k]) and str(r[k])==v for k in range(len(head)) if k!=i for r in table[1:]) and head[i] not in goal:raise Halt('有同名筛选值，请指明列名')
        if any(k==i for k,_ in checks):raise Halt('同一字段出现多次限制')
        checks.append((i,v))
    for i,k in enumerate(head):
        if i in idx:continue
        for v in set(str(r[i]) for r in table[1:]):
            if len(v)>=2 and v in goal and v not in ''.join(head) and not any(v in a for a in head) and (i,v) not in checks:
                if not any(v!=u and v in u for _,u in checks):raise Halt('遗漏筛选条件，请核对「'+k+'」')
    if not checks and re.search('筛选|且|符合|限定|只算|只要|仅统计',goal):raise Halt('未识别完整的筛选条件')
    for k in head:
        match=re.search(re.escape(k)+r'\s*(?:为|等于|是|=)\s*',goal)
        if match:
            chosen=dict(checks).get(head.index(k))
            if not chosen:raise Halt('遗漏明确的筛选列')
            if not re.match(re.escape(chosen)+r'(?=$|[，、。！,.\s]|且|同时|以及|并|和|的|再|按|共|合计|求和|有多少)',goal[match.end():]):
                raise Halt('指定的「'+k+'」与筛选值不一致')
    if re.search(r'不等|不是|不含|排除|不要|除了|或|大于|小于|超过|以下|以上|至少|最多|平均|扣除|税率|折扣|汇率|除以|减去|排序|倒序|升序|降序|按.+分组|分别|排在|去重|[<>％%]',goal):
        raise Halt('当前核算只支持相等条件、计数、求和或两列相乘汇总。')
    total=Decimal(0);detail=[]
    for n,row in enumerate(table[1:],2):
        if not all(str(row[i])==v for i,v in checks):continue
        value=Decimal(1)
        for i in idx:
            if type(row[i]) not in (float,int):raise Halt('参与核算的数据不是有效数值。')
            value*=Decimal(str(row[i]))
        total+=value
        detail.append((row[head.index(key)],value))
    if not detail:raise Halt('未找到符合条件的记录。')
    return total,detail,checks
def report(engine,j,s,src,img):
    table=src[2]
    why=''
    for attempt in range(2):
        j.check()
        query=plan(engine,j,s,table,img,why)
        try:
            total,detail,tests=calculate(s,table,query)
            break
        except Halt as exc:
            if attempt:raise
            why='上次计划有误。'+str(exc)+'。只修正错误，不放宽条件。'
            j.table_repair=str(exc)
            engine.ui.status(j,'复核分析条件',why)
    j.table_plan=query
    caption='，'.join(table[0][i]+'='+v for i,v in tests) or '所有选中行'
    if query['op']=='count':
        return f'{caption} · 共 {len(detail)} 笔\n'+'、'.join(str(k) for k,_ in detail)
    return f'{caption} · 共 {len(detail)} 笔，合计 {total:,.2f}\n'+' × '.join(query['fields'])+'\n'+'\n'.join(f'{k}  {v:,.2f}' for k,v in detail)
