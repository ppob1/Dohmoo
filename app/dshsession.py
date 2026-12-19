"""One user-owned DSH conversation. Never discover or import a sidebar session."""
from contextlib import contextmanager
from pathlib import Path
import hashlib, os, re, tempfile
import win32event, win32crypt, pywintypes
from desktop import Halt

CWD = Path(os.environ['LOCALAPPDATA']) / 'LocalPilot' / 'DSH'
POINTER = Path(__file__).with_name('dsh-session.bin')
from dohmoo_config import path as config_path,RUNTIME
HOME=config_path('dsh_home',RUNTIME/'home')
ID = re.compile(r'session-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}')
_volatile = None
_INVALID = '无法核实哆沐的 DSH 会话，请先新建会话'

@contextmanager
def exclusive(job=None):
    # Serialize both the read and the native invocation across LocalPilot processes.
    key = hashlib.sha256(str(POINTER).casefold().encode()).hexdigest()
    mutex = win32event.CreateMutex(None, False, 'Local\\LocalPilotDSH-' + key)
    try:
        while True:
            if job is not None:
                job.check(False)
            result = win32event.WaitForSingleObject(mutex, 40)
            if result in (win32event.WAIT_OBJECT_0, win32event.WAIT_ABANDONED):
                break
            if job is None or result != win32event.WAIT_TIMEOUT:
                raise Halt('DSH 会话正在使用，请稍后再试')
        try:
            yield
        finally:
            win32event.ReleaseMutex(mutex)
    finally:
        mutex.Close()

def _binding():
    return f'LocalPilot shared DSH v1\n{POINTER}\n{HOME}\n{CWD}'.encode()

def _log(sid):
    # DSH 0.2.2 session-persistence-jsonl projectKey, Windows path.
    raw = re.sub(r'[\\/:]+', '-', str(CWD)).encode('utf-16le')
    chars = (chr(int.from_bytes(raw[i:i+2], 'little')) for i in range(0, len(raw), 2))
    slug = ''.join(c if re.fullmatch('[a-zA-Z0-9._-]', c) else f'~{ord(c):04X}' for c in chars)
    return HOME / 'sessions' / ('--' + slug.lstrip('-')[:251] + '--') / sid / 'session.v4.jsonl.zstd'

def _proof(sid):
    if not isinstance(sid,str) or not ID.fullmatch(sid):
        raise Halt(_INVALID)
    path = _log(sid)
    if path.resolve(strict=True) != path:
        raise Halt(_INVALID)
    # Allow DSH web to append more turns without importing or decoding their text.
    with path.open('rb') as f:
        prefix = f.read(512)
    if len(prefix) < 512:
        raise Halt(_INVALID)
    return sid + ' ' + hashlib.sha256(prefix).hexdigest()

def current(ephemeral=False):
    try:
        if ephemeral:
            entry = _volatile
            if not entry or entry[0] != _binding():
                return ''
            proof = entry[1]
        else:
            if not POINTER.exists():
                return ''
            with POINTER.open('rb') as f:
                data = f.read(4097)
            if len(data) > 4096:
                raise Halt(_INVALID)
            proof = win32crypt.CryptUnprotectData(data, _binding(), None, None, 1)[1].decode('ascii')
        sid = proof.partition(' ')[0]
        if _proof(sid) != proof:
            raise Halt(_INVALID)
        return sid
    except FileNotFoundError:
        return ''  # DSH history was removed. The next successful run starts a new thread.
    except (OSError, ValueError, pywintypes.error) as ex:
        raise Halt(_INVALID) from ex

def remember(sid, ephemeral=False):
    """Called under exclusive() only after checking both native receipts."""
    global _volatile
    proof = _proof(sid)
    if ephemeral:
        _volatile = (_binding(), proof)
        return
    tmp = None
    try:
        blob = win32crypt.CryptProtectData(proof.encode(), 'LocalPilot DSH', _binding(), None, None, 1)
        with tempfile.NamedTemporaryFile(dir=POINTER.parent,delete=False) as f:
            tmp = Path(f.name)
            f.write(blob)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, POINTER)
    except (pywintypes.error,OSError) as ex:
        raise Halt('无法保存 DSH 会话编号') from ex
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)

def reset():
    """Detach only. Never remove native DSH history."""
    global _volatile
    with exclusive():
        try:
            POINTER.unlink(missing_ok=True)
        except OSError as ex:
            raise Halt('无法重置 DSH 会话编号') from ex
        _volatile = None
