"""Short Mandarin requests, recognized by intent grammar, not fuzzy matching across full sentences."""
import re

# A homophone is permitted only inside its grammatical slot. Never change
# a task name, count, free text or content following a search/dictation verb.
_PROTECT=re.compile(r'不要|别|不|未|没|否|莫|勿|禁止|拒绝|无需|停止说|假如|如果|输入|写|键入|搜|发送|转账|删除|确认|密码|付款|说|叫|念|读|例如|举例|测试|演示|复制|粘贴|记录|引用|转述|取消|吗|[?？“”「」]')
_LEAD=r'(?:请你|请|麻烦你|麻烦|帮我|你帮我|给我|替我|现在){0,3}'
_TOWN=r'(?:宝石(?:小镇|小缜|小阵|小正|小震|小珍|工坊|攻防|功方|公方|工房|工防)|琢光镇)'
_STATUS_TOWN=r'(?:(?:宝石|宝时|宝持|保持|保时)(?:小镇|小缜|小阵|小正|小震|小珍|小站|小战)|宝石工坊|琢光镇)'
_BUSINESS=r'(?:经|晶|金)(?:营|赢|莹|银)'
_INFO=r'(?:查看|看看|看下|看一下|查询|显示|查下|查一下|告诉我)?'
_BG=r'(?:后台|后抬)(?:任务|任物)'
_COUNT=r'(?:[一二两三四五六七八九十]|10|[1-9])'
def _phrase(text):
    if len(text)>65 or _PROTECT.search(text):return ''
    s=re.sub(r'[。！，,\s：:]+','',text)
    s=re.sub('^'+_LEAD,'',s)
    return re.sub('(?:一下吧|一下|谢谢|吧)$','',s)

def inquiry(text):
    """Only public game counters or queue overview, never a named result."""
    s=_phrase(text)
    if not s:return
    m=re.fullmatch(_INFO+_STATUS_TOWN+r'(?:目前|现在)?(?:的)?(状态|进度|情况|进展|赚了多少金币|有多少金币|金币数量|金币|多少金币)(?:怎么样|如何|了)?',s)
    if m:return '宝石小镇进度' if m[1] in ('进度','进展') else '宝石小镇状态'
    if re.fullmatch(_INFO+'后台'+_BUSINESS+'(?:的)?(?:状态|进度|情况)',s):return '后台经营状态'
    if re.fullmatch(r'(?:查看|看看|看下|查询|显示|列出|列一下|看一下)'+_BG+r'(?:的)?(?:列表|清单|状态|进度)?',s) or re.fullmatch(_BG+r'(?:的)?(?:列表|状态|清单|有哪些|进度)',s):
        return '后台任务列表'

def short_command(text):
    query=inquiry(text)
    if query:return query
    s=_phrase(text)
    if not s:return
    m=re.fullmatch(r'(?:暂停|停止|停下|停掉)(?:后台)?(?:'+_BUSINESS+r'|玩)?'+_TOWN,s)
    if m or re.fullmatch(r'(?:把|将)'+_TOWN+r'(?:暂停|停下|停掉|停止)(?:经营)?',s):
        return '停止宝石小镇'
    if re.fullmatch(r'(?:停止|暂停|停下|停掉)后台'+_BUSINESS,s):return '停止后台经营'
    if re.fullmatch(r'(?:打开|进入|启动)'+_TOWN,s):return '打开宝石小镇'
    if re.fullmatch(r'继续(?:自动)?(?:'+_BUSINESS+r'|玩)?'+_TOWN,s):return '继续经营宝石小镇'
    m=re.fullmatch(r'(?:(?:自动)?(?:'+_BUSINESS+r'|玩))'+_TOWN+r'(?:做|接|加工)?('+_COUNT+r')(?:单|胆|丹)',s)
    if m:return '经营宝石小镇'+m[1]+'单'
    # Continuous play is deliberately limited to the exact game name, a
    # duration/background marker and an explicit operation. No default duration.
    if re.fullmatch(r'(?:在)?(?:一直|后台|持续|连续)(?:自动)?(?:帮我)?(?:玩|经营)宝石小镇',s):return '一直玩宝石小镇'
    # Do not infer personal job names or correct the remaining operation text.
    return None
