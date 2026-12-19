"""An isolated, visible Chrome page. No personal profile, downloads, model JS or model URLs."""
import asyncio,concurrent.futures as futures,threading,time,re,io,uuid
from urllib.parse import urlsplit,quote_plus
from PIL import Image,ImageDraw
import desktop as d,flows
from desktop import Halt,Cancelled
ENGINES={'网页':'https://www.so.com/s?q=', '百科':'https://en.wikipedia.org/w/index.php?search=', '视频':'https://search.bilibili.com/all?keyword=', '项目':'https://github.com/search?type=repositories&q=', 'Python':'https://www.python.org/search/?q='}
HOSTS={'www.so.com','baike.so.com','en.wikipedia.org','zh.wikipedia.org','search.bilibili.com','www.bilibili.com','github.com','www.python.org','docs.python.org','peps.python.org'}
def allowed(link):
    try:
        u=urlsplit(link)
        if u.scheme!='https' or u.port not in (443,None) or u.username or u.password or u.hostname not in HOSTS:return False
        if re.search(r'login|sign[_-]?in|oauth|auth/|logout|account|/edit|action=|[?&]token=|/download|\.exe|\.zip|\.pdf|/settings|/redirect|/link\?|/payment|/cart|/delete|/join|special:',link,re.I):return False
        if u.hostname=='github.com' and not re.fullmatch(r'/search|/[\w.-]+/[\w.-]+/?',u.path):return False
        if u.hostname=='www.bilibili.com' and not u.path.startswith('/video/'):return False
        return True
    except ValueError:return False
# Extract only the current viewport. No form values, cookies, hidden content or script source.
VIEW=r"""() => {
 const w=innerWidth,h=innerHeight, links=[], lines=[], seen=new Set();
 function visible(e) {
   const b=e.getBoundingClientRect(),x=Math.min(w-2,Math.max(2,b.left+b.width/2)),y=b.top+Math.min(16,b.height/2);
   if (b.width<6||b.height<6||b.right<0||b.left>w||y<0||y>=h) return;
   const hit=document.elementFromPoint(x,y);
   if(!hit||!e.contains(hit)||getComputedStyle(e).visibility!=='visible')return;
   return [Math.round(x),Math.round(y)];
 }
 for (const a of document.querySelectorAll('a[href]')) {
    const pt=visible(a);if(!pt)continue;
    const text=(a.title&&a.title.length>a.innerText.length?a.title:(a.innerText||a.title||'')).replace(/\s+/g,' ').trim().slice(0,128);
    if(text.length<2)continue;
    if(seen.has(a.href)){
        const old=links.find(v=>v.url===a.href);
        if(old&&text.length>old.text.length){old.text=text;old.pt=pt;}
        continue;
    }
    links.push({url:a.href,text,pt});seen.add(a.href);
    if(links.length>=95)break;
 }
 const walk=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
 let n,k=0;
 while((n=walk.nextNode())&&k++<7000&&lines.length<125){
   const v=n.nodeValue.trim().replace(/\s+/g,' '),e=n.parentElement;
   if(!v||!e||e.closest('script,style,noscript,input,textarea,select,[contenteditable=true]'))continue;
   const range=document.createRange();range.selectNodeContents(n);
   const b=range.getBoundingClientRect();
   if(b.width<1||b.height<1||b.top>h||b.bottom<0||b.left>w||b.right<0)continue;
   const css=getComputedStyle(e);if(css.visibility!=='visible'||css.opacity==='0')continue;
   const hit=document.elementFromPoint(Math.max(1,Math.min(w-1,b.left+6)),Math.max(1,Math.min(h-1,b.top+8)));
   if(!hit||!e.contains(hit))continue;
   lines.push(v.slice(0,480));
 }
 return {links,lines,w,h,top:Math.round(scrollY),end:scrollY+h>=document.documentElement.scrollHeight-6,title:document.title,url:location.href};
}"""
class Browser:
    def __init__(self):
        self.loop=asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever,daemon=True).start()
        self.pw=self.b=self.p=None
        self.h=0
    def call(self,j,fn,*args,launch=False,limit=21):
        j.check(not launch)
        f=asyncio.run_coroutine_threadsafe(fn(*args),self.loop)
        end=time.monotonic()+limit
        try:
            while time.monotonic()<end:
                try:return f.result(.035)
                except futures.TimeoutError:
                    if f.done():raise Halt('页面超时')
                    j.check(not launch)
            raise Halt('网站响应超时')
        except (Halt,Cancelled):raise
        except Exception as e:
            if __import__('os').getenv('LP_TEST'):print('browser error',type(e).__name__,str(e)[:145],flush=True)
            raise Halt('浏览器无法完成此操作，可能是页面已关闭或网站超时')
        finally:
            if not f.done():f.cancel()
    async def route(self,route):
        r=route.request
        if r.method not in ('GET','HEAD') or r.resource_type in ('media','websocket','eventsource') or not r.url.startswith('https://'):
            return await route.abort()
        if r.is_navigation_request() and (not allowed(r.url) or r.frame!=self.p.main_frame):
            if __import__('os').getenv('LP_TEST'):print('blocked domain',urlsplit(r.url).hostname,flush=True)
            return await route.abort()
        u=urlsplit(r.url)
        if not u.hostname or not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,24}',u.hostname) or u.hostname.endswith(('.local','.internal','.localhost','.lan','.home','.test')):return await route.abort()
        return await route.continue_()
    async def create(self,tag):
        from playwright.async_api import async_playwright
        if not self.pw:self.pw=await async_playwright().start()
        if self.b and self.b.is_connected():await self.b.close()
        self.b=await self.pw.chromium.launch(executable_path=str(flows.BROWSER),headless=False,args=['--disable-gpu','--disable-background-networking','--window-position=38,48','--window-size=1280,935'])
        ctx=await self.b.new_context(viewport={'width':1240,'height':795},locale='zh-CN',accept_downloads=False,service_workers='block')
        self.p=await ctx.new_page()
        self.p.set_default_timeout(3500)
        await ctx.route('**/*',self.route)
        await self.p.set_content('<title>'+tag+'</title><body style="background:#102134;color:#d7eee9;font:22px Microsoft YaHei;padding:75px"><b style="color:#80ead0">LocalPilot　 /　 Basalt</b><h1>公开网页搜索</h1><p>准备读取网页 · 按 F8 停止</p></body>')
        await self.p.bring_to_front()
    async def dispose(self):
        if self.b and self.b.is_connected():await self.b.close()
        if self.pw:await self.pw.stop()
        self.b=self.p=self.pw=None
    def close(self):
        try:asyncio.run_coroutine_threadsafe(self.dispose(),self.loop).result(4)
        except Exception:pass
        self.loop.call_soon_threadsafe(self.loop.stop)
    def bind(self,j):
        before=d.gui.GetForegroundWindow()
        if j.hwnd and d.usable(before) and before!=j.hwnd:raise Halt('窗口已切换，请重试')
        if not self.h or not d.gui.IsWindow(self.h) or d.pid(self.h)!=getattr(self,'pid',None):
            tag='LocalPilot Search '+uuid.uuid4().hex[:9]
            self.call(j,self.create,tag,launch=True)
            for _ in range(40):
                j.wait(.04,False)
                wins=[h for h,t in d.windows() if tag in t and flows.exe(h) in flows.BROWSERS]
                if len(wins)==1:
                    self.h=wins[0];self.pid=d.pid(self.h);break
            else:raise Halt('未识别到独立搜索窗口')
        if d.gui.IsIconic(self.h):d.gui.ShowWindow(self.h,9)
        if d.gui.GetForegroundWindow()!=self.h:flows.activate(j,self.h,before)
        j.hwnd=self.h;j.wait(.13)
    async def reset(self):
        await self.p.goto('about:blank',wait_until='commit',timeout=3500)
        await self.p.set_content('<title>LocalPilot Search</title><body style="background:#102134;color:#c9fcef;font:28px Microsoft YaHei;padding:64px">LocalPilot · 等待新搜索</body>')
    async def visit(self,url):
        if not allowed(url):raise Halt('链接不在公开阅读范围内')
        r=await self.p.goto(url,wait_until='commit',timeout=12000)
        if r and r.status>=400:raise Halt('网站返回 '+str(r.status))
        for i in range(26):
            await asyncio.sleep(.2)
            try:
                text=await self.p.locator('body').inner_text(timeout=550)
                if len(text)>280 and i>=2:break
            except Exception:pass
        await asyncio.sleep(.25)
    async def scroll(self,amt):
        await self.p.mouse.wheel(0,amt)
        await asyncio.sleep(.38)
    async def snap(self):
        if self.p.url!='about:blank' and not allowed(self.p.url):
            if __import__('os').getenv('LP_TEST'):print('outside page',urlsplit(self.p.url).hostname,flush=True)
            if re.search(r'captcha|verify|challenge',self.p.url,re.I):raise Halt('网站要求人机验证，已停止。没有保存笔记，可指定其他公开来源')
            raise Halt('目标站点不可达或跳转到未支持的地址，已停止。请换一个来源')
        if await self.p.locator('input[type=password]:visible').count():raise Halt('登录页面停止读取')
        data=await self.p.evaluate(VIEW)
        if not data.get('url')==self.p.url:raise Halt('页面正在切换')
        raw=await self.p.screenshot(type='png',timeout=4000)
        data['links']=[a for a in data['links'] if allowed(a['url']) and not re.search('登录|下载|注册|购买|投稿|编辑|退出|赞助|打赏|删除|收藏|设置|广告',a['text'])][:36]
        for item in data['links']:
            if item['url'].startswith('https://www.bilibili.com/video/'):
                item['clean']=item['url'].split('?')[0]
        data['image']=Image.open(io.BytesIO(raw)).convert('RGB')
        return data
    async def coords(self,item):
        return await self.p.evaluate("""a=>{
            const [x,y]=a.pt, el=document.elementFromPoint(x,y)?.closest('a[href]');
            if(!el||el.href!==a.url)return null;
            const border=Math.max(0,(outerWidth-innerWidth)/2);
            return [(screenX+border+x)*devicePixelRatio,(screenY+outerHeight-innerHeight-border+y)*devicePixelRatio];
        }""",item)
    def point(self,j,item,view):
        pt=self.call(j,self.coords,item)
        if not pt:raise Halt('网页中的目标已变化，请重试')
        x,y=map(round,pt)
        if not d.owns(j.hwnd,x,y):raise Halt('链接被遮挡，请将搜索窗口移到前面')
        d.glide(j,x,y)
        j.wait(.08)
        self.verify(j,view)
        if not self.call(j,self.coords,item):raise Halt('链接已变化，停止打开')
    async def current(self):return (self.p.url,round(await self.p.evaluate('scrollY')))
    def verify(self,j,view):
        url,pos=self.call(j,self.current)
        if url!=view['url'] or abs(pos-view['top'])>5:raise Halt('页面已被手动切换或滚动，请重新发出指令')
        j.check()

