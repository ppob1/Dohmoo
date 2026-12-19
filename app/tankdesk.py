"""Isolated local keyboard-game adapter. Only rendered frames, visible UI and page keys."""
from pathlib import Path
import hashlib,re,json,time,io
from contextlib import contextmanager
from PIL import Image
import desktop as d,brain,talk
from desktop import Halt
from playwright.sync_api import sync_playwright,Error as BrowserError
URL='http://dohmoo-game.invalid/play'
from dohmoo_config import BROWSER
CHROME=str(BROWSER)
DIGEST='5090e6bfbc3f022d78d31d33093337bbb3242c3063a4e9874c641491ef0be8fe'
KEYS={'上':'ArrowUp','下':'ArrowDown','左':'ArrowLeft','右':'ArrowRight','停':None}
def request(text):
    return re.fullmatch(r'(?:请|帮我|让哆沐)?(?:试着|自动|自己)?(?:玩玩|玩一下|玩一局|玩|试玩)(?:桌面上的|桌面的)?坦克大战(?:游戏)?[。！ ]*',text)
@contextmanager
def session(visible):
    from win32com.shell import shell,shellcon
    src=Path(shell.SHGetFolderPath(0,shellcon.CSIDL_DESKTOPDIRECTORY,0,0))/'坦克大战.html'
    if not src.is_file():raise Halt('未找到桌面的坦克大战.html')
    data=src.read_bytes()
    if hashlib.sha256(data).hexdigest()!=DIGEST:raise Halt('游戏文件已更新，需重新适配。')
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=CHROME,headless=not visible,args=['--mute-audio','--disable-background-networking','--window-size=770,825'])
        try:
            ctx=b.new_context(viewport={'width':624,'height':690},accept_downloads=False,service_workers='block')
            ctx.route('**/*',lambda r:r.fulfill(status=200,content_type='text/html;charset=utf-8',body=data) if r.request.url==URL else r.abort())
            page=ctx.new_page();page.set_default_timeout(2000)
            page.on('popup',lambda p:p.close());page.on('dialog',lambda m:m.dismiss())
            page.goto(URL,wait_until='load')
            page.get_by_role('button',name='开始游戏',exact=True).click()
            yield page
        finally:b.close()
def hud(page):
    if page.url!=URL:raise Halt('游戏页面变化，已停止。')
    values=[int(n) for n in re.findall(r'\d+',page.locator('#hud').inner_text())]
    if len(values)!=5:raise Halt('无法辨认游戏计分栏。')
    return values
def plan(j,image,stats,previous='',feedback=''):
    prompt='你在操作坦克大战。画面是当前战场。判断自己的坦克，瞄准敌方，保护基地，避开障碍和子弹。方向控制移动和炮口。只给JSON {"方向":"上","开火":true}，方向只能为上、下、左、右、停。根据画面自行判断，不要使用预设路线。计分栏是得分、关卡、生命、敌人、连杀。'+json.dumps([stats,previous,feedback],ensure_ascii=False)
    raw=brain.ask(talk.ChatHandle(j),lambda *a:None,prompt,image,56)
    try:obj=json.loads(raw.strip().removeprefix('```json').removesuffix('```'))
    except ValueError:return
    if isinstance(obj,dict) and type(obj.get('方向'))==str and obj['方向'] in KEYS and type(obj.get('开火'))==bool:return [obj['方向'],obj['开火']]
def apply(page,held,cmd):
    keys={v for v in [KEYS[cmd[0]],'Space' if cmd[1] else None] if v}
    for k in held-keys:page.keyboard.up(k)
    for k in keys-held:page.keyboard.down(k)
    return keys


import numpy as np
from concurrent.futures import ThreadPoolExecutor
def locate(img):
    small=np.asarray(img.convert('RGB'),dtype=np.int16)[52:676:3,::3,:]
    r,g,b=small.transpose(2,0,1)
    def centers(mask,limit):
        ys,xs=np.nonzero(mask);out=[]
        while len(xs)>=18 and len(out)<limit:
            bins=np.bincount((ys//8)*26+xs//8,minlength=26*26)
            index=bins.argmax()
            if bins[index]<9:break
            x=index%26*8+4;y=index//26*8+4
            group=(abs(xs-x)<=9)&(abs(ys-y)<=9)
            if group.sum()>=18:out.append((int(np.median(xs[group])*3),int(np.median(ys[group])*3+52)))
            xs=xs[~group];ys=ys[~group]
        return out
    me=centers((g>100)&(g-r>55)&(g-b>48),1)
    enemies=centers((r>173)&(r-g>79)&(abs(g-b)<19),7)
    return me[0] if me else None,enemies
DELTA={'上':(0,-1),'下':(0,1),'左':(-1,0),'右':(1,0)}
class Reflex:
    def __init__(self):
        self.anchor=None;self.since=0;self.ban={};self.turn='停';self.lock=0
    def step(self,cmd,pos,foes,now,score):
        if not cmd or not pos:return ['停',False],'观察'
        x,y=pos
        if not self.anchor or abs(x-self.anchor[0])+abs(y-self.anchor[1])>13 or self.anchor[-1]!=score:
            self.anchor=(x,y,score);self.since=now
        if now-self.since>.85 and self.turn in DELTA:
            self.ban[self.turn]=now+1.65;self.since=now;self.lock=0
        options={k:(dx,dy) for k,(dx,dy) in DELTA.items() if self.ban.get(k,0)<now and 16<x+dx*23<608 and 68<y+dy*23<660}
        reason='模型'
        key,fire=cmd
        if self.turn in options and now<self.lock:return [self.turn,fire],'保持'
        if options and foes:
            aim=[]
            for k,(dx,dy) in options.items():
                for ex,ey in foes:
                    ahead=(ex-x)*dx+(ey-y)*dy
                    side=abs((ex-x)*dy-(ey-y)*dx)
                    if 0<ahead<370 and side<21:aim.append((ahead,k))
            if aim and fire:
                key=min(aim)[1];reason='对齐'
        if key not in options and key!='停' and options:
            def loss(k):
                a,b=options[k]
                return min((min(abs(ex-x-a*44),abs(ey-y-b*44))+.16*(abs(ex-x-a*44)+abs(ey-y-b*44)) for ex,ey in foes),default=0)
            key=min(options,key=loss);reason='脱困';self.lock=now+.39
        if key!=self.turn:self.lock=max(self.lock,now+.14)
        self.turn=key
        return [key,fire],reason
def run(engine,j,seconds=30,visible=True,record=None):
    try:return play(engine,j,seconds,visible,record)
    except BrowserError as ex:raise Halt('本次试玩已停止，游戏窗口不可用。') from ex

def play(engine,j,seconds,visible,record):
    j.gaming=True
    if not brain.ready():raise Halt('请先启动 Basalt。')
    sub=d.Run(0);sub.confirm=j.confirm;sub.background=True
    with session(visible) as p,ThreadPoolExecutor(max_workers=1) as pool:
        start=time.monotonic();held=set();controller=Reflex();cmd=None
        history=[];future=None;last=None;reported=-1;decisions=0;stamp=0
        try:
            while time.monotonic()-start<seconds:
                j.check(False)
                if p.is_closed():raise Halt('已退出游戏窗口。')
                frame=p.screenshot()
                now=time.monotonic()-start
                if record:record(frame,now)
                state=hud(p)
                if p.locator('#btnGo').is_visible():break
                img=Image.open(io.BytesIO(frame))
                pos,foes=locate(img)
                if future and future.done():
                    choice=future.result()
                    if choice and now-requested<1.65:
                        cmd=choice;stamp=now;decisions+=1
                    future=None
                if future is None and not j.voice_hold:
                    hint={'绿方':pos,'红方':foes,'受阻':[k for k,t in controller.ban.items() if t>now]}
                    requested=now;future=pool.submit(plan,sub,img,state,cmd,hint)
                move,reason=controller.step(cmd if now-stamp<1.45 else None,pos,foes,now,state[0])
                j.check(False)
                if j.voice_hold:move=['停',False];reason='插话'
                held=apply(p,held,move)
                if (move,reason,state)!=last or not history or now-history[-1][0]>.4:
                    history.append([round(now,3),state,cmd,move,reason,pos,decisions]);last=(move,reason,state)
                if int(now)!=reported:
                    reported=int(now)
                    engine.ui.status(j,'坦克大战 · '+str(state[0])+' 分',f'第 {state[1]} 关 · 生命 {state[2]} · F8 停止')
                j.wait(.008,False)
            j.game_history=history;j.game_stats=hud(p);j.decisions=decisions
            if not p.is_closed():held=apply(p,held,['停',False])
            if not decisions:raise Halt('未得到有效的模型决策，已退出。')
            if visible:
                engine.ui.status(j,'本局结束',f'得分 {j.game_stats[0]} · 第 {j.game_stats[1]} 关')
                j.wait(1.35,False)
            return f'本局得分 {j.game_stats[0]}，第 {j.game_stats[1]} 关。'
        finally:
            sub.stop()
            if not p.is_closed():apply(p,held,['停',False])

