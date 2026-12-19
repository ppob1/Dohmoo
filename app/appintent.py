"""Exact, explicitly configured program names. Never fuzzy-search the desktop."""
import re
import unicodedata

# Alias families use a whole name. A provider name alone is ambiguous.
_HARNESS = (r'(?:deepseek|迪普西克|迪普希克|迪普西科|迪普希科|深度求索)'
            r'-?(?:harness|哈尼斯|哈尼丝|哈内斯|哈纳斯|哈奈斯|汉尼斯|海尼斯|哈耐斯)')
_NAMES = {
    'dsh': (r'dsh|深度助手|迪艾斯艾(?:奇|尺|吃)|迪埃斯埃(?:奇|尺)|迪艾斯诶奇|' + _HARNESS),
}
_LAUNCH = r'(?:打开|开启|启动|调出|切换到|切到|进入|回到|转到|拉起|显示|运行|开一下)'
_PREFIX = r'(?:(?:麻烦你?|请你?|你帮我|帮我|给我|现在|先|把|我想|我要|替我)){0,4}'
_OWNER = r'(?:我的|我电脑上的|这个|电脑上的|桌面上的?)?'
_SUFFIX = r'(?:的?主?窗口|应用|软件|客户端|程序|界面)?'
_END = r'(?:一下吧|一下|吧|谢谢)?'


def request(raw):
    if not raw or len(raw) > 85:
        return
    text = re.sub(r'[\s。！，,]+', '', unicodedata.normalize('NFKC', raw)).casefold()
    match = (re.fullmatch(_PREFIX + _LAUNCH + r'(?:一下)?' + _OWNER + '(.+?)' + _SUFFIX + _END, text)
             or re.fullmatch(_PREFIX + _OWNER + '(.+?)' + _SUFFIX +
                             r'(?:给我|帮我)?(?:调出来|打开|切出来|显示出来|叫出来|启动|拉出来|唤出来)' + _END, text))
    if not match:
        return
    hits = [name for name, pattern in _NAMES.items() if re.fullmatch(pattern, match[1])]
    if len(hits) == 1:
        return hits[0]


def reserved(name):
    """Never turn a partial program name into a visual button click."""
    return bool(name and re.search(r'deepseek|dsh|迪普[西希]|迪[艾埃]斯|深度助手|深度求索|harness', name, re.I))
