"""Bounded feedback from visible game transitions. No action dispatch or replay.

Only hashed game/scene/move identifiers, outcome codes and times reach disk.
Predictions, goals, labels, pixels and exception messages never become evidence.
"""
from collections import deque
import hashlib
import json
from pathlib import Path
import re
import tempfile
import threading
import time
import unicodedata


_LOCK = threading.Lock()
_GAMES, _ROWS = 32, 128
_KEYS = ('ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Space')
_NOTES = dict(changed='界面变化，未证实进展', stalled='未见有效变化', loop='回到先前画面，避免循环',
              error='操作未核实', setback='出现失败或指标下降', score='得分上升', level='关卡或等级提升',
              progress='进度增加', win='出现胜利或通关提示')
_COUNTERS = dict(score='score|points|得分|分数|积分', level=r'level|lv\.?|stage|关卡|等级',
                 progress='progress|进度', lives='lives|生命值?|剩余生命')
_METRICS = {
    name: re.compile(r'(?:^|[|][ \t]*|(?<=[\d%])[ \t]+)(?:' + labels + r')\s*[:：]?\s*'
                     r'(\d{1,3}(?:,\d{3})+|\d{1,10})(?:\s*/\s*(\d{1,10})|(%))?'
                     r'(?=$|[\s|])', re.I | re.M)
    for name, labels in _COUNTERS.items()
}
_LOSS = re.compile(r'^(?:game over|you (?:lose|lost)|defeat|游戏结束|挑战失败|失败|战败)[!。 ]*$', re.I | re.M)
_WIN = re.compile(r'^(?:victory|you (?:win|won)|level (?:complete|cleared)|胜利|通关成功|挑战成功|过关成功)[!。 ]*$', re.I | re.M)
_CLOCK = re.compile(r'^((?:time(?: left)?|timer|elapsed|倒计时|剩余时间|用时)\s*[:：]?\s*)'
                    r'\d{1,4}(?:[.:]\d{1,3}){0,2}(?:[ \t]*(?:s|seconds?|秒))?[ \t]*$', re.I | re.M)


def _hash(*values):
    data = json.dumps(values, separators=(',', ':')).encode()
    return hashlib.sha256(data).hexdigest()[:24]


def _scene(obs):
    # In a canvas game the UI key may remain constant for the entire session.
    controls = obs.get('controls', [])
    board = not controls or any(c['kind'] in ('canvas', 'grid') for c in controls)
    ui = obs.get('key')
    text, clocks = _CLOCK.subn(r'\1#', obs.get('text', ''))
    # Only normalize dedicated timer lines in feedback, never change the
    # observation or the key used by the executor's pre-action checks.
    if not ui or (clocks and all(c['kind'] in ('button', 'canvas', 'grid') for c in controls)):
        ui = _hash(text, [(c['kind'], c['label']) for c in controls])
    if not board:
        return _hash(ui)
    # The coarse screen signature can miss a small sprite moving one cell.
    detail = None
    image = obs.get('image')
    if image is not None:
        from PIL import Image
        tiny = image.resize((64, 36), Image.Resampling.BOX)
        detail = hashlib.sha256(bytes(v >> 4 for v in tiny.tobytes())).hexdigest()
    return _hash(ui, obs.get('visual'), detail)


def _move(obs, action):
    op = action['action']
    if op == 'key':
        return _hash(op, action.get('key'))
    if op in ('wait', 'stop'):
        return _hash(op)
    target = next((c for c in obs['controls'] if c['id'] == action.get('id')), {})
    # Bucket coordinates to avoid repeating a failed gesture a few pixels away.
    points = [(x // 10, y // 10) for x, y in action.get('points', ())]
    return _hash(op, target.get('id'), target.get('kind'), target.get('label'), points)


def _text(obs):
    # Control captions (e.g. level selectors) are not achievements.
    buttons = {c['label'].strip() for c in obs['controls'] if c['kind'] == 'button'}
    lines = [s.strip() for s in obs['text'][:16000].splitlines() if s.strip() not in buttons]
    text = unicodedata.normalize('NFKC', '\n'.join(lines))
    return re.sub(r'^第\s*(\d+)\s*关$', r'关卡 \1', text, flags=re.M)


def _evidence(before, after):
    a, b = _text(before), _text(after)
    if a == b:
        return ''
    if _LOSS.search(b):
        return 'setback'
    gained = ''
    for name, pattern in _METRICS.items():
        old, new = pattern.findall(a), pattern.findall(b)
        if len(old) != 1 or len(new) != 1 or old[0][1:] != new[0][1:]:
            continue
        left, right = [int(row[0].replace(',', '')) for row in (old[0], new[0])]
        if left > right:
            return 'setback'
        if left < right and name != 'lives':
            gained = name
    if _WIN.search(b) and not _WIN.search(a):
        return 'win'
    return gained


def _load(path):
    try:
        if path.stat().st_size > 1024 * 1024:
            return {}
        data = json.loads(path.read_text(encoding='utf8'))
        if type(data) is not dict or data.get('version') != 1 or type(data.get('games')) is not dict:
            return {}
        games = {}
        for name, rows in list(data['games'].items())[-_GAMES:]:
            if not re.fullmatch('[0-9a-f]{24}', name) or type(rows) is not list:
                continue
            games[name] = [r for r in rows[-_ROWS:] if type(r) is list and len(r) == 4
                           and all(type(v) is str and re.fullmatch('[0-9a-f]{24}', v) for v in r[:2])
                           and type(r[2]) is str and r[2] in _NOTES and type(r[3]) is int]
        return games
    except (OSError, ValueError, RecursionError):
        return {}


def _save(path, game, rows):
    with _LOCK:
        games = _load(path)
        games.pop(game, None)
        games[game] = rows
        data = dict(version=1, games=dict(list(games.items())[-_GAMES:]))
        path.parent.mkdir(parents=True, exist_ok=True)
        f = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
        tmp = Path(f.name)
        try:
            with f:
                f.write(json.dumps(data, separators=(',', ':')).encode())
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def _describe(action):
    op = action['action']
    if op == 'key':
        return action['key'] if action.get('key') in _KEYS else '按键'
    if op == 'wait':
        return '等待'
    kind = dict(click='点击', hold='长按', drag='拖动').get(op, '操作')
    return kind + '#' + str(int(action.get('id', 0)))


class Memory:
    def __init__(self, path, game):
        self.path = Path(path)
        self.game = _hash(game)
        self.rows = _load(self.path).get(self.game, [])
        self.recent = deque(maxlen=4)
        self.trail = deque(maxlen=12)

    def _reason(self, scene, move):
        now = time.time()
        stalls = 0
        for s, m, code, stamp in reversed(self.rows[-20:]):
            if (s, m) != (scene, move) or not 0 <= now - stamp < 1800:
                continue
            if code == 'stalled':
                stalls += 1
                if stalls >= 2:
                    return '多次无变化，请换方法'
            elif code in ('loop', 'error', 'setback'):
                return _NOTES[code] + '，请换方法'
            else:
                break
        return ''

    def blocked(self, obs, action):
        if action['action'] == 'stop':
            return ''
        return self._reason(_scene(obs), _move(obs, action))

    def context(self, obs):
        """Current-scene feedback, never executable coordinates or old page text."""
        scene = _scene(obs)
        options = [dict(action='key', key=k) for k in _KEYS] + [dict(action='wait')]
        options.extend(dict(action='click', id=c['id']) for c in obs['controls'][:80]
                       if c['kind'] in ('button', 'checkbox'))
        names = {_move(obs, a): _describe(a) for a in options}
        notes = []
        if self.recent:
            notes.append('本轮最近操作（编号仅属当时画面）' + '，'.join(self.recent))
        seen = set()
        for s, m, code, _ in reversed(self.rows):
            if scene != s or m in seen:
                continue
            seen.add(m)
            blocked = self._reason(s, m)
            if blocked and m in names:
                notes.append('暂避' + names[m] + '（' + blocked + '）')
            elif code in ('score', 'level', 'progress', 'win'):
                # No historical target is offered for clicking, even for a win.
                key = names.get(m)
                action = key + '后' if key in _KEYS else ''
                notes.append('此画面' + action + '曾观察到' + _NOTES[code] + '，请按当前目标重新判断')
            if len(notes) >= 6:
                break
        return '。'.join(dict.fromkeys(notes))

    def record(self, before, action, after, error=''):
        if action['action'] == 'stop':
            return dict(result='stalled', note='已停止')
        src, move = _scene(before), _move(before, action)
        dst = _scene(after) if after and not error else ''
        if self.trail and self.trail[-1][2] != src:
            self.trail.clear()
        if not dst:
            code = 'error'
        elif src == dst:
            code = 'stalled'
        else:
            code = _evidence(before, after)
            if not code or action['action'] == 'wait' and code != 'setback':
                code = 'changed'
        result = 'progress' if code in ('score', 'level', 'progress', 'win') else code
        if code == 'changed':
            entry = next((row for row in self.trail if row[0] == dst), None)
            if entry:
                # Suppress the original departure, not the safe way back.
                src, move, _ = entry
                result = code = 'loop'
                self.trail.clear()
            else:
                self.trail.append((src, move, dst))
        elif code != 'stalled':
            self.trail.clear()
        self.rows.append([src, move, code, int(time.time())])
        self.rows = self.rows[-_ROWS:]
        note = _NOTES[code]
        self.recent.append(_describe(action) + '后' + note)
        try:
            _save(self.path, self.game, self.rows)
        except OSError:
            note += '（经验暂存本轮）'
        return dict(result=result, note=note)
