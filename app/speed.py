import re
import desktop as d,flows
from taskbook import private,unsafe
# Navigation and editing are separate from one-way operations.
NAV=re.compile(r'^(?:.{0,12}(?:设置|选项卡|偏好设置|详情|属性|列表|目录|首页|主页|搜索框|输入框|工具栏|标签页|窗口|面板)|搜索|查找|返回|后退|前进|展开|折叠|查看|显示|刷新|编辑|更多|菜单|视图|帮助|外观|字体|查看详情|基本信息|settings|preferences|view|details|back|menu|search|home|more)$',re.I)
def navigation(j,element):
    if j.safe or not element or element.get('secret') or element.get('role') in ('Visual','Grid'):return False
    name=element['name']
    if not name or unsafe.search(name) or re.search(r'取消|关闭|重置|退出|保存|发送|delete|save|close|send|sign|buy|pay|confirm|remove|allow|submit',name,re.I):return False
    return bool(NAV.fullmatch(name) or element['role'] in ('TabItem','TreeItem','Edit'))
def auto_text(j,f,txt):
    if j.safe or f['secret'] or len(txt)>260 or private.search(txt) or '\n' in txt:return False
    proc=flows.exe(j.hwnd)
    if proc=='notepad.exe':return f['role'] in ('Edit','Document')
    if proc in flows.BROWSERS:
        return f['role']=='Edit' and bool(re.search(r'搜索|search|地址栏|address',f['name'],re.I))
    return False

