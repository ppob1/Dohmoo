"""Read the dedicated game viewport. Never inspect app state or modify the page."""
from hashlib import sha256
from io import BytesIO
import json

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import Error as PlaywrightError
import gem

# Only rendered text, accessible control names, on-screen values and hit targets.
_VIEW = r"""({url,idx,points}) => {
    if (location.href !== url || !document.body) return null;
    const width = innerWidth, height = innerHeight;
    const clean = s => (s || '').replace(/\s+/g, ' ').trim();
    function shown(el) {
        return el.checkVisibility({opacityProperty:true,visibilityProperty:true,
                                    contentVisibilityAuto:true});
    }
    function hit(el,x,y) {
        const top = document.elementFromPoint(x,y);
        return top && el.contains(top);
    }
    const selector = 'select,button,[role=button],canvas,input[type=button],input[type=submit],input[type=range],input[type=checkbox],input[type=radio],[role=radio],[role=checkbox],[role=slider],[role=switch]';
    function target(el,x,y) {
        const top = document.elementFromPoint(x,y);
        if (!top || !el.contains(top) || top.closest('a[href],[inert],[aria-disabled=true],:disabled')) return false;
        const inner = top.closest(selector+',input,textarea,select,iframe,[contenteditable=true]');
        return !inner || inner===el;
    }
    const rendered = new Map(), text = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const range = new Range();
    for (let n; n=walker.nextNode();) {
        const el = n.parentElement;
        if (!el || el.closest('script,style,textarea,canvas,select,svg title') || !shown(el)) continue;
        const style=getComputedStyle(el);
        if (style.fontSize==='0px' || /^rgba\(.+, 0\)$/.test(style.webkitTextFillColor)) continue;
        range.selectNodeContents(n);
        const visible = Array.from(range.getClientRects()).some(r => {
            const left=Math.max(0,r.left), right=Math.min(width,r.right);
            const top=Math.max(0,r.top), bottom=Math.min(height,r.bottom);
            if (right<=left || bottom<=top) return false;
            let parent = el;
            while (parent && getComputedStyle(parent).pointerEvents==='none') parent=parent.parentElement;
            return parent && hit(parent,(left+right)/2,(top+bottom)/2);
        });
        if (!visible) continue;
        const part = clean(n.nodeValue);
        if (!part) continue;
        text.push(part);
        for (let p=el; p && p!==document.body; p=p.parentElement) {
            if (!rendered.has(p)) rendered.set(p,[]);
            rendered.get(p).push(part);
        }
    }
    const words = el => (rendered.get(el)||[]).join(' ');
    function name(el) {
        const refs = clean(el.getAttribute('aria-labelledby')).split(' ');
        const label = refs.map(id => id && words(document.getElementById(id))).join(' ').trim();
        return label || clean(el.getAttribute('aria-label')) ||
            Array.from(el.labels||[],words).join(' ').trim() || words(el) ||
            (el.matches('input[type=button],input[type=submit]') && clean(el.value)) ||
            clean(el.getAttribute('title')) ||
            Array.from(el.querySelectorAll('img[alt],svg')).filter(shown)
                .map(n=>clean(n.alt || n.getAttribute('aria-label') || n.querySelector('title')?.textContent))
                .filter(Boolean).join(' ');
    }
    const controls=[], state=[], nodes=[];
    const candidates = selector+',label,progress,meter,[role=progressbar],svg,[role=grid],table,div,section';
    for (const el of document.querySelectorAll(candidates)) {
        const linked=el.tagName==='LABEL'?el.control:null;
        if(el.tagName==='LABEL'){
            if(!linked || !linked.matches('input[type=checkbox],input[type=radio]') || linked.disabled ||
                linked.matches(':disabled,[aria-disabled=true]') || el.querySelector('button,a[href],select,textarea,iframe'))continue;
            const inner=linked.getBoundingClientRect();
            if(shown(linked)&&inner.width>=2&&inner.height>=2&&target(linked,inner.x+inner.width/2,inner.y+inner.height/2))continue;
        }
        const board = !linked && !el.matches(selector+',progress,meter,[role=progressbar]');
        if (board && !el.matches('svg,[role=grid],table') &&
            !(el.childElementCount>=9 && getComputedStyle(el).display.includes('grid'))) continue;
        if (!shown(el)) continue;
        const r=el.getBoundingClientRect();
        if (board && (Math.min(r.width,r.height)<120 ||
            el.closest('button,[role=button],a[href]') ||
            el.querySelector(selector+',a[href],input,textarea,select,iframe') ||
            nodes.some(n=>n.contains(el)))) continue;
        const x=Math.round(r.left+r.width/2), y=Math.round(r.top+r.height/2);
        if (r.width<2 || r.height<2 || !hit(el,x,y)) continue;
        if (el.matches('progress,meter,[role=progressbar]')) {
            state.push([name(el),el.value,el.max,el.getAttribute('aria-valuenow')]);
            continue;
        }
        if (!target(el,x,y)) continue;
        if(el.tagName==='SELECT'){
            const title=name(el)||'下拉框'
            const list=[...document.querySelectorAll('select')];
            const choices=[...el.options].filter(q=>!q.disabled&&!q.hidden&&!q.closest('optgroup[disabled],optgroup[hidden]')&&
                getComputedStyle(q).display!=='none'&&clean(q.label));
            state.push(['select',title,clean(el.selectedOptions[0]?.label),choices.map(q=>clean(q.label))])
            for (const q of choices.slice(0,32)) {
                if(q.selected || choices.filter(n=>n.label===q.label).length!==1)continue;
                nodes.push(el);
                controls.push({id:controls.length+1,label:'下拉选择 '+title.slice(0,36)+' → '+clean(q.label).slice(0,96),kind:'button',
                    select:list.indexOf(el),option:q.label,x,y,w:Math.round(r.width),h:Math.round(r.height)})
            }
            continue
        }
        const kind = linked ? 'checkbox' : board || el.matches('canvas') ? 'canvas' :
                     el.matches('input[type=range],[role=slider]') ? 'range' :
                     el.matches('input[type=checkbox],input[type=radio],[role=radio],[role=checkbox],[role=switch]') ? 'checkbox' : 'button';
        const label = (name(el) || kind).slice(0,160);
        const s=['aria-pressed','aria-expanded','aria-selected','aria-checked','aria-valuenow','aria-valuetext']
            .map(attr=>el.getAttribute(attr));
        if (kind==='range') s.push(el.value,el.min,el.max);
        if (kind==='checkbox') s.push((linked||el).checked,(linked||el).indeterminate);
        state.push([kind,label,s]);
        nodes.push(el);
        controls.push({id:controls.length+1,label,checked:kind==='checkbox'?!!((linked||el).checked||el.getAttribute('aria-checked')==='true'):undefined,x,y,w:Math.round(r.width),h:Math.round(r.height),kind});
    }
    if (idx && (!nodes[idx-1] || points.some(([x,y])=>!target(nodes[idx-1],x,y)))) return null;
    return {width,height,text:text.join('\n'),controls,state};
}"""


def _read(p, url, idx, points):
    if not url.startswith(('https://','http://')) or p.url != url:
        raise RuntimeError('页面已离开指定游戏')
    view = p.evaluate(_VIEW, dict(url=url, idx=idx, points=points))
    if not view or p.url != url:
        raise RuntimeError('游戏页面不可读')
    # Keep progress and control state. Ignore position jitter, paint and animation.
    payload = [url, ' '.join(view['text'].split()), view.pop('state')]
    view['key'] = sha256(json.dumps(payload).encode()).hexdigest()[:24]
    return view


def _capture(p, url, idx=0, points=()):
    for _ in range(2):
        before = _read(p, url, idx, points)
        data = p.screenshot(type='png', scale='css', timeout=2600)
        view = _read(p, url, idx, points)
        if any(view[k]!=before[k] for k in ('width','height','key')):continue
        if idx and before['controls'][idx-1]!=view['controls'][idx-1]:continue
        image = Image.open(BytesIO(data)).convert('RGB')
        if image.size != (view['width'], view['height']):
            continue
        tiny = image.resize((8, 6), Image.Resampling.BOX)
        view['visual'] = ''.join(format(v >> 4, 'x') for v in tiny.tobytes())
        return view, image
    raise RuntimeError('游戏画面正在变化，需重新观察')


def _mark(image, controls):
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype('arialbd.ttf', 14)
    except OSError:
        font = ImageFont.load_default(size=14)
    occupied = [(c['x']-c['w']/2, c['y']-c['h']/2, c['x']+c['w']/2, c['y']+c['h']/2)
                for c in controls if c['kind']=='canvas']
    for c in controls[:48]:
        if c['kind'] == 'canvas' or 'option' in c:
            continue
        s = str(c['id'])
        w, h = max(18, round(font.getlength(s))+8), 18
        left = c['x'] - c['w']//2
        top = c['y'] - c['h']//2
        for x,y in ((left-w//2, top-h//2), (left, top), (left+c['w']-w, top)):
            x = min(max(x, 0), image.width-w-1)
            y = min(max(y, 0), image.height-h-1)
            if not any(x+w>=l and x<r and y+h>=t and y<b for l,t,r,b in occupied):
                break
        else:
            continue
        occupied.append((x,y,x+w+1,y+h+1))
        draw.rounded_rectangle((x,y,x+w,y+h), radius=5, fill='#ffe254', outline='#161618')
        draw.text((x+w/2,y+h/2), s, fill='#101014', font=font, anchor='mm')


def observe(p, url=gem.URL):
    """Return a CSS-pixel screenshot and one-based controls with centre coordinates."""
    view, image = _capture(p, url)
    marked=image.copy()
    _mark(marked, view['controls'])
    return dict(view, image=marked, original=image, url=url)


def verify(p, obs, idx, url=gem.URL, points=()):
    """Recheck the scene and hit target immediately before acting. Fail closed."""
    if not isinstance(obs,dict) or obs.get('url') != url or type(idx) is not int:
        return None
    if not 1 <= idx <= len(obs.get('controls',())):
        return None
    if not isinstance(points, (list,tuple)) or len(points)>8:
        return None
    for point in points:
        if not isinstance(point,(list,tuple)) or len(point)!=2 or any(type(n) is not int for n in point):
            return None
    if not isinstance(obs.get('visual'),str) or len(obs['visual'])!=144:
        return None
    try:
        view, _ = _capture(p, url, idx, points)
    except (RuntimeError, PlaywrightError, OSError):
        return None
    if any(view[k] != obs.get(k) for k in ('key','width','height')) or view['controls'][idx-1]!=obs['controls'][idx-1]:
        return None
    # Compare regional colours rather than demanding identical animated pixels.
    try:
        delta = [abs(int(a,16)-int(b,16)) for a,b in zip(view['visual'],obs['visual'])]
    except ValueError:
        return None
    if sum(delta) > len(delta) or max(delta) > 6:
        return None
    return view['controls'][idx-1]

