"""Resolve application names before attempting visual button search."""
from pathlib import Path
import re,os,subprocess as sp,time
import desktop as d,flows
import appintent
from desktop import Halt
WECHAT=Path(r'C:\Program Files\Tencent\Weixin\Weixin.exe')
def app_request(s):
    registered=appintent.request(s)
    if registered:return registered
    s=re.sub(r'^(?:(?:你好|麻烦|请|能不能|可以|你|帮我|给我|把|先|我想|我需要|我要|现在|请你|帮忙))+','',s)
    s=re.sub(r'(可以吗|好吗|一下吧|一下|吧|吗|行吗)$','',s)
    m=re.fullmatch(r'(?:打开|开启|启动|运行|叫出|切换到|调出|切到|进入|回到|转到|拉起|显示)(?:一下)?(?:我的|我电脑上的|这个|电脑上的|桌面上的)?(.+?)(?:的?主?窗口|应用|软件|客户端|程序|界面)?',s)
    if not m:m=re.fullmatch(r'(?:我的)?(.+?)(?:的?主?窗口|软件|客户端|应用)?(?:给我)?(?:调出来|打开|切出来|显示出来|叫出来|启动|拉出来|唤出来)',s)
    if not m:return
    name=m[1]
    return {'微信':'微信','wechat':'微信','weixin':'微信','即事本':'记事本','记式本':'记事本','计算机程序':'计算器'}.get(name,name)
def wechat(j):
    def candidates():
        hits=[]
        def check(h,_):
            if d.gui.IsWindowVisible(h) and d.gui.GetWindowText(h).lower() in ('微信','wechat','weixin') and flows.exe(h) in ('weixin.exe','wechat.exe'):
                hits.append(h)
            return True
        d.gui.EnumWindows(check,None)
        return hits
    j.check(False)
    before=d.gui.GetForegroundWindow()
    if d.usable(before) and j.hwnd and before!=j.hwnd:raise Halt('窗口已改变，请再说一次')
    start=time.monotonic();invoked=False
    while time.monotonic()-start<5:
        j.check(False)
        wins=candidates()
        front=d.gui.GetForegroundWindow()
        if front in wins:
            j.hwnd=front;j.wait(.12)
            if j.hwnd in candidates():return '微信已经在前台' if before==front else '微信已打开，已确认前台窗口'
        if len(wins)>1:raise Halt('发现多个微信主窗口，请先选择需要的微信')
        if front!=before and front and d.usable(front) and front not in wins:raise Halt('前台切到其他应用，停止调起微信')
        if wins:
            h=wins[0]
            if d.gui.IsIconic(h):d.gui.ShowWindow(h,9)
            if d.gui.GetForegroundWindow()==before:flows.activate(j,h,before)
        elif not invoked and WECHAT.is_file():
            j.check(False)
            sp.Popen([str(WECHAT)],cwd=str(WECHAT.parent));invoked=True
        j.wait(.09,False)
    raise Halt('未能确认微信主窗口。请检查托盘或登录状态')
def mic_question(s):
    return bool(re.fullmatch(r'(?:你好|喂|小助手)?(?:你|现在|我|可以|能不能|能|有没有|有|是否|已|已经|在|还|到底|正常)*(?:听到|听见|听得到|听得见|收到|识别到|听清|听清楚|听懂)(?:了|我|的|声音|说话|说的|话|语音|没有|没|吗|嘛|么|啊|呀)*|(?:测试|检查)(?:一下)?(?:语音|麦克风)|(?:语音|麦克风)测试',s))
