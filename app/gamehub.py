"""Game sessions share only the perception, policy and feedback interfaces."""
from pathlib import Path
import os,time,re,json
import gamepilot as gp,gem,flows,desktop as d,townservice as svc
from playwright.sync_api import sync_playwright,Error as BrowserError
BASE='https://www.chiark.greenend.org.uk/~sgtatham/puzzles/js/'
GAMES={name:BASE+name+'.html' for name in ('samegame','flip','pegs','flood')}
GAMES['2048']='https://play2048.co/'
GOAL='自己理解当前单人游戏。阅读可见规则，尽量提高得分、推进并完成这一局。不用解答、提示、重开或离开游戏。'
SHOP='你负责经营当前游戏，最重要的是推进主线、解锁玩法和升级，兼顾委托与净收益。根据当前任务、界面提示和真实结果自行决定下一步，拒绝机械重复。只用游戏里已有的资源，保留至少20万游戏金币。不能清除进度或操作真实货币。'
def info(row):
    return f"{row['game']} · 第 {row['n']} 步 · {row['model_ms']} ms\n{row['subgoal'][:38]} · {row['target'][:26]} · {row['note'][:30]}"
def begin(p):
    p.on('popup',lambda popup:popup.close())
    p.on('dialog',lambda box:box.dismiss())
    p.on('download',lambda dl:dl.cancel())
    p.context.clear_permissions()
def shop(j,p):
    begin(p)
    state=svc._read('townstate.json')
    if state.get('pending'):raise d.Halt('存在尚未核实的结算，请先核对')
    if state.get('accepted'):raise d.Halt('存在旧版未核实委托，未擅自继续')
    state={k:state[k] for k in ('coins','day','closed','orders','deliveries') if k in state}
    state.update(vision=True,pending=0,accepted='',phase='正在观察',chapter='Basalt 自主探索')
    svc._write('townstate.json',**state)
    session=gp.Session(j,p,gem.URL,SHOP,'琢光镇',report=gp.log)
    stale=0;repeats=[];stops=0
    while not p.is_closed():
        j.check(False)
        row,obs=session.step()
        visible=' '.join(obs['text'].split())
        money=re.search(r'([\d,]+)\s*Lv\.',visible)
        day=re.search(r'第\s*(\d+)\s*天',visible)
        if money:state['coins']=int(money[1].replace(',',''))
        if day:state['day']=int(day[1])
        state.update(phase=gp.clean(row['note'],46),chapter='Basalt · '+gp.clean(row['subgoal'],38),steps=row['n'])
        svc._write('townstate.json',**state)
        if state.get('coins',250000)<200000:raise d.Halt('已到经营保留金额，等待核对')
        stale=stale+1 if row['result'] in ('error','stalled','loop','stop') or not row['acted'] else 0
        signature=(row['scene'],row['target'],str(row['points']))
        repeats.append(signature);repeats=repeats[-18:]
        if row['result']=='stop':
            stops+=1
            if stops>=3 or '无效' not in row['note']:raise d.Halt('模型暂停 · '+row['note'][:70])
        else:stops=0
        if stale>=7 or repeats.count(signature)>5:raise d.Halt('探索没有新进展 · '+row['subgoal'][:40])
        j.wait(.45,False)
def train(engine,j,names=None,limit=8):
    j.gaming=True;j.background=True
    report=[]
    def emit(row):
        gp.log(row)
        engine.ui.status(j,'Basalt · 网页游戏训练',info(row))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(flows.BROWSER),headless=True,args=['--mute-audio','--disable-background-networking'])
        try:
            for name in names or GAMES:
                j.check(False)
                url=GAMES[name]
                ctx=browser.new_context(viewport={'width':1060,'height':860},accept_downloads=False)
                p=ctx.new_page()
                try:
                    begin(p)
                    engine.ui.status(j,'打开独立游戏 · '+name,'正在载入，F8 停止')
                    p.goto(url,wait_until='domcontentloaded',timeout=26000)
                    p.locator('canvas:visible').first.wait_for(timeout=16000)
                    p.wait_for_timeout(1300)
                    session=gp.Session(j,p,url,GOAL,name,report=emit)
                    progress=acted=stuck=0
                    for _ in range(limit):
                        row,obs=session.step()
                        progress+=row['result']=='progress'
                        acted+=int(row['acted'])
                        stuck=stuck+1 if row['result'] in ('stalled','error','loop') else 0
                        if row['result']=='stop' or stuck>=5:break
                    report.append(f'{name} · 执行 {acted} 步，指标改善 {progress} 次')
                except (BrowserError,d.Halt) as exc:
                    report.append(name+' · '+(str(exc)[:55] if isinstance(exc,d.Halt) else '网页未就绪'))
                finally:ctx.close()
        finally:browser.close()
    return '练习记录（指标改善不等于通关）\n'+'\n'.join(report)
def recent():
    try:
        with (d.ROOT/'game-events.jsonl').open('rb') as f:
            f.seek(max(0,os.fstat(f.fileno()).st_size-24000))
            offset=f.tell()
            rows=[json.loads(x) for x in f.read().splitlines()[int(offset>0):] if x]
        return '\n'.join(info(r) for r in rows[-3:]) or '暂无练习记录'
    except (OSError,ValueError):return '暂无练习记录'


def methods():
    import hashlib
    try:data=json.loads((d.ROOT/'game-methods.json').read_text(encoding='utf8'))
    except (ValueError,OSError):data={}
    rows=[]
    for name,url in dict(GAMES,琢光镇=gem.URL).items():
        entries=data.get(hashlib.sha256(url.encode()).hexdigest()[:20],[])
        if entries:rows.append(name+' · '+entries[-1]['hint'])
    return '根据可见指标提炼的假设，仍需在新局验证。\n'+'\n'.join(rows) if rows else '还没有足够的可验证进展。'
