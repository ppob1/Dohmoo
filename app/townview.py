"""Noninteractive mouse halo painted in the game tab only."""
import gem
def show(p):
    if p.url!=gem.URL:return
    p.bring_to_front()
    p.evaluate("""() => {
        if(document.getElementById('dohmoo-pointer'))return;
        const root=document.createElement('div');
        root.id='dohmoo-pointer';
        root.style.cssText='position:fixed;left:0;top:0;pointer-events:none;z-index:2147483646;width:0;height:0;';
        document.documentElement.appendChild(root);
        const shadow=root.attachShadow({mode:'closed'});
        const cursor=document.createElement('div');
        cursor.style.cssText='position:absolute;pointer-events:none;border:2px solid white;border-radius:50%;width:15px;height:15px;background:rgba(40,162,246,.56);box-shadow:0 0 0 2px #2041699c,0 1px 12px #0cf;opacity:0;left:-9px;top:-9px';
        shadow.appendChild(cursor);
        let previous=0,fade;
        function draw(e,press) {
            if(e.isTrusted===false)return;
            const x=e.clientX,y=e.clientY;
            cursor.style.opacity=1;cursor.style.transform='translate('+x+'px,'+y+'px)';
            cursor.style.background=e.buttons?'#ffad28b0':'#20bcff99';
            clearTimeout(fade);fade=setTimeout(()=>cursor.style.opacity=0,1250);
            if(!press && (!e.buttons || performance.now()-previous<32))return;
            previous=performance.now();
            const t=cursor.cloneNode();shadow.appendChild(t);
            const a=t.animate([{scale:1,opacity:.9},{scale:press?3:.35,opacity:0}],{duration:press?550:380});
            a.onfinish=()=>t.remove();
        }
        window.addEventListener('pointerdown',e=>draw(e,true),{capture:true,passive:true});
        for(const k of ['pointermove','pointerup'])window.addEventListener(k,e=>draw(e,false),{capture:true,passive:true});
    }""")


def watch(job=None):
    """Focus only the dedicated Chrome instance belonging to the live worker."""
    import desktop as d,townservice as svc,pythoncom
    import win32com.client as cc
    if not svc.running():return '尚未经营。说“一直玩宝石小镇”启动。'
    worker=svc._read('townservice.json').get('pid')
    def windows():
        wmi=cc.GetObject('winmgmts:root\\cimv2')
        rows=[]
        for h,t in d.windows():
            if '琢光镇' not in t or 'Chrome' not in t:continue
            pid=d.pid(h)
            for proc in wmi.ExecQuery("SELECT CommandLine,ParentProcessId FROM Win32_Process WHERE Name='chrome.exe' AND ProcessId="+str(pid)):
                cmd=(proc.CommandLine or '').replace('"','').lower().split()
                if ('--user-data-dir='+str(d.ROOT/'GemProfile')).lower() not in cmd:continue
                parents=wmi.ExecQuery('SELECT ParentProcessId FROM Win32_Process WHERE ProcessId='+str(int(proc.ParentProcessId)))
                if any(int(row.ParentProcessId)==worker for row in parents):rows.append((h,pid))
        return rows
    pythoncom.CoInitialize()
    try:
        rows=windows()
        if len(rows)==1 and svc.running():
            h,pid=rows[0]
            if job and job.cancel.is_set():return '已取消观看。'
            if d.pid(h)==pid:
                if d.gui.IsIconic(h):d.gui.ShowWindow(h,9)
                flags=d.con.SWP_NOSIZE|d.con.SWP_NOMOVE|d.con.SWP_NOACTIVATE
                if not d.gui.GetWindowLong(h,d.con.GWL_EXSTYLE)&d.con.WS_EX_TOPMOST:
                    try:d.gui.SetWindowPos(h,d.con.HWND_TOPMOST,0,0,0,0,flags)
                    finally:d.gui.SetWindowPos(h,d.con.HWND_NOTOPMOST,0,0,0,0,flags)
                d.focus(h)
                if d.gui.GetForegroundWindow()==h:return '已显示游戏。蓝点移动，橙点按住。'
                if next((w for w,_ in d.windows() if d.usable(w) and not (d.gui.GetWindowLong(w,d.con.GWL_EXSTYLE)&d.con.WS_EX_TOPMOST)),None)==h:return '游戏窗口已显示。蓝点移动，橙点按住。'
                x,y,r,b=d.gui.GetWindowRect(h)
                if d.gui.GetAncestor(d.gui.WindowFromPoint(((x+r)//2,(y+b)//2)),2)==h:return '游戏窗口已显示。蓝点移动，橙点按住。'
                for window,_ in d.windows():
                    if window==h:return '游戏窗口已显示。蓝点移动，橙点按住。'
                    if not d.usable(window):continue
                    a,c,e,f=d.gui.GetWindowRect(window)
                    if min(r,e)>max(x,a) and min(b,f)>max(y,c):break
                d.gui.FlashWindow(h,True)
                return '游戏正在运行，请点击任务栏闪动的 Chrome 图标。'
    except Exception:pass
    finally:pythoncom.CoUninitialize()
    return '暂未找到独立游戏窗口。可以先查看宝石小镇状态。'
