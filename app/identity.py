"""The working brand and the user's local call name can change independently."""
import re
PRODUCT='Dohmoo 哆沐'
WINDOW=PRODUCT+' · 本地桌面助手'
DEFAULT='哆沐'
def addressed(text,name):
    t=text.strip()
    if not name:return False,text
    if name==DEFAULT and re.match(r'^(?:多目标|多目(?:标|的|相机|视觉)|多木(?:材|制)|多幕(?:剧|戏)|多部(?:门|分)|多步骤)',t):
        return False,text
    exact=[name]
    if name==DEFAULT:
        exact+=['Dohmoo','Doh moo','Duomu','Duo mu','多沐','多木','多目','多幕','哆木','哆目']
    elif name=='悠悠':exact+=['优优','幽幽','悠优','优悠','哟哟','yoyo','yo yo']
    elif name=='听风':exact+=['听封','听峰','挺风']
    for w in exact:
        if t.lower().startswith(w.lower()):
            return True,t[len(w):].lstrip('，,。！ ') or '你好'
    # A noisy first syllable can resemble everyday words. These near
    # matches may only route an explicit read-only overview. Never accept
    # them for names, confirmations, actions, commands or open conversation.
    if name==DEFAULT and re.match(r'^[多哆桌][部布步目幕木姆]',t):
        from speechintent import inquiry
        result=inquiry(t[2:].lstrip('，,。！ '))
        if result:return True,result
    return False,text
def say_as(t):
    return re.sub(r'(?i)\b(?:doh\s*moo|duo\s*mu)\b(?:\s*哆沐)?','哆沐',t)

