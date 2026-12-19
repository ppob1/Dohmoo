"""Verified low-risk navigation by destination and controls, never by stored position."""
import hashlib,re
import decide,speed

def eligible(goal):
    import taskbook
    return taskbook.eligible(goal) and not re.search('不要|别|禁止|取消|不许|不想|除非|如果|必须|先点|然后|顺便|同时|之后|填写|切换到|更改为|选择|还要|[?？]',goal)

def scene(rows):
    # Store no screenshots, raw values, coordinates, window titles or input labels.
    keys=sorted((v['role'],decide.clean(v['name'])) for v in rows if decide.panel(v) and not v.get('secret') and v['role']!='Edit')
    if len(set(keys))<2:return ''
    return hashlib.sha256(repr(keys).encode()).hexdigest()[:24]

def find(book,goal,app,terminal,rows):
    import taskbook
    if not terminal or not eligible(goal) or not app or not isinstance(book,taskbook.Book):return []
    if app in {'msedge.exe','chrome.exe','firefox.exe','brave.exe'}:return []
    scene_id=scene(rows)
    if not scene_id:return []
    for data in book.history.page(1,80)[1]:
        if data.get('app')!=app or data.get('target')!=terminal or data.get('scene')!=scene_id:continue
        if not data['done'] or not eligible(data['goal']):return []
        steps=data.get('steps') or []
        if not steps or len(steps)>6:return []
        if all(s.get('op')=='click' and s.get('scene') and decide.panel(s) and s['role']!='Edit' and taskbook.eligible(s['name']) for s in steps):
            return steps
        return []
    return []
