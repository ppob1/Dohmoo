"""Single policy for user-directed and planned clicks. A coordinate is not a verified label."""
import re,unicodedata
from desktop import Halt
PAGES=re.compile(r'^(?:应用(?:程序)?(?:设置|列表|商店|管理|信息|详情)|下载(?:目录|文件夹|列表|记录|历史|管理器)|运行状态|运行记录|已安装的应用|默认应用|应用和功能|应用|下载)$')
EXTRA=re.compile(r'打赏|订阅|续费|充值|提现|交易|兑换|签署|永久|清理|清空|关机|重启|购买|结束进程|封禁|充值|解绑|取消订单|移至回收站|恢复出厂|开通|抹掉|新建订单|checkout|subscribe|erase|terminate|shutdown|destroy|authorize|grant|checkout|\bapply\b',re.I)
ROLES={'Button','Hyperlink','TreeItem','ListItem','TabItem','Edit','MenuItem','RadioButton','SplitButton','ComboBox'}
PANEL=re.compile(r'^(?:[一-龥A-Za-z0-9 ]{0,16}(?:详情|选项|面板|视图|菜单|页面|列表|偏好|设置|管理器|工具栏|导航|标签页|主页|中心|信息|预览|历史|收藏夹|帮助)|音频|视频|声音|外观|概览|个人资料|返回|上一页|展开|收起|下一页|查找|更多|主页|首页|搜索|库|文档|settings|library|preferences|options|profile|details|menu|help|home|search|preview|audio|video|back|history|general|display|view)$',re.I)
def clean(t):
    t=unicodedata.normalize('NFKC',t).lower().strip()
    t=re.sub(r'(?:\(&?[a-z]\)|\s+(?:ctrl|alt|shift)\+[\w+]+|[.…›»>]+)$','',t)
    return re.sub(r'[\s&「」“”]','',t)
def risky(name,role='Button'):
    from actions import RISK
    name=clean(name)
    if PAGES.fullmatch(name) and (name not in ('应用','下载') or role in ('TabItem','TreeItem')):return False
    return bool(not name or RISK.search(name) or EXTRA.search(name))
def panel(v):
    return v.get('role') in ROLES and not risky(v['name'],v['role']) and bool(PANEL.fullmatch(clean(v['name'])) or PAGES.fullmatch(clean(v['name'])))
def pick(rows,goal):
    key=clean(goal)
    if not key:return []
    hits=[v for v in rows if clean(v['name'])==key]
    if hits:return hits
    if len(key)<2 or risky(key):return []
    return [v for v in rows if panel(v) and clean(v['name']) in {key+k for k in ('设置','选项','菜单','面板','列表','详情','页面','中心','视图','标签页')}]
def reason(j,v,goal,guessed=False,double=False,visual=False):
    from actions import norm
    import speed
    role=v['role'];name=v['name']
    if v.get('secret') or not v.get('enabled',True):raise Halt('不可操作或敏感控件')
    if j.safe:return '严格确认'
    if risky(name,role):return '敏感或未命名操作'
    if visual or role in ('Grid','Visual'):return '仅有坐标，未核实按钮'
    if double:return '双击可能打开或执行内容'
    if guessed:
        if role not in ROLES:return '无法核实控件类型'
        if clean(name) in clean(goal) or speed.navigation(j,v) or panel(v):return ''
        return '模型推断的目标与指令不同'
    return ''
