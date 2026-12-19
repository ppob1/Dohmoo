"""Open the approved local DSH UI or refocus it. Never switch model engines."""
import hashlib
import os
from pathlib import Path
import subprocess as sp
import threading
import time

import pythoncom
from win32com.shell import shell, shellcon

import brain
import browserwindow
import desktop as d
from desktop import Halt
import flows

_BASE = Path(brain.CONTROL).parent
_SCRIPT = _BASE / 'launch.pyw'
_PYTHON = Path(os.environ['LOCALAPPDATA']) / 'Programs/Python/Python313/pythonw.exe'
_LINK = 'DSH ① 主力 Basalt.lnk'
_LOCK = threading.Lock()
_pending = None


def _shortcut():
    pythoncom.CoInitialize()
    try:
        root = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_DESKTOPDIRECTORY, 0, 0))
        link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER,
                                          shell.IID_IShellLink)
        link.QueryInterface(pythoncom.IID_IPersistFile).Load(str(root / _LINK))
        return Path(link.GetPath(0)[0]), link.GetArguments(), Path(link.GetWorkingDirectory())
    except pythoncom.com_error:
        raise Halt('找不到或无法核对桌面上的 ' + _LINK) from None
    finally:
        pythoncom.CoUninitialize()


def _command():
    # Use fixed arguments, not shell execution or an arbitrary shortcut target.
    exe, args, cwd = _shortcut()
    if (exe != _PYTHON or cwd != _BASE or args != f'-X utf8 "{_SCRIPT}" Basalt' or not exe.is_file()):
        raise Halt('DSH 快捷方式与已授权的本地程序不符，未启动')
    # This launcher forwards --web-only and this controller skips switch() for it.
    for path, digest in (
        (_SCRIPT, '4b4bee1e5aae5f45829e12122c78cd18992cde2537ca4e6d941dcb29ccb84783'),
        (Path(brain.CONTROL), '1058e5583304ed53904a0786dec87ee86908d412e00f3911bb47bf229eb74919'),
    ):
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise Halt('DSH 启动器已变更，无法核实只开网页模式')
    return [str(exe), '-X', 'utf8', str(_SCRIPT), 'Basalt', '--web-only']


# Use DSH's read-only identity checks in its own Python environment. No URL,
# authentication parameter, document text or window title enters the output.
_STATUS = """
import sys
sys.path.insert(0, sys.argv[1])
import controller as c
web = c.web_owner() is not None
others = [c.health(name) for name in ('Strata', 'Flash')]
print(int(web), int(any(h.get('loaded') or h.get('loading') for h in others)))
"""


def _read(args):
    try:
        return sp.run(args, cwd=_BASE, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL,
                      timeout=8, check=True, creationflags=sp.CREATE_NO_WINDOW).stdout.decode('ascii').strip()
    except (OSError, sp.SubprocessError, UnicodeError):
        raise Halt('无法核实 DSH 服务或窗口，未重复打开') from None


def _status():
    result = _read([brain.PY, '-I', '-B', '-c', _STATUS, str(_BASE)])
    if result not in ('0 0', '0 1', '1 0', '1 1'):
        raise Halt('DSH 服务状态不明，未启动')
    return result[0] == '1', result[-1] == '1'


# Query only the outer browser document URL and tab names through Windows UIA.
# A name match alone can prevent duplication but never authorizes activation.
_WINDOWS = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$element=[Windows.Automation.AutomationElement]
$types=[Windows.Automation.ControlType]
$scope=[Windows.Automation.TreeScope]::Descendants
$docs=New-Object Windows.Automation.PropertyCondition($element::ControlTypeProperty,$types::Document)
$tabs=New-Object Windows.Automation.PropertyCondition($element::ControlTypeProperty,$types::TabItem)
foreach($h in @(__HANDLES__)) {
    $root=$element::FromHandle([IntPtr]$h)
    $doc=$root.FindFirst($scope,$docs)
    if ($doc) {
        $url=$doc.GetCurrentPropertyValue([Windows.Automation.ValuePattern]::ValueProperty)
        if ($url -is [string] -and $url -match '^http://127\.0\.0\.1:3081(?:/|$)') {
            Write-Output "$h verified"
            continue
        }
    }
    $names=$root.FindAll($scope,$tabs)
    if ($doc) { $names=@($doc)+@($names) }
    foreach ($tab in $names) {
        if ($tab.Current.Name -match '(?:^|\s[\u2014-]\s)DeepSeek Harness(?:$|\s[-,])') {
            Write-Output "$h ambiguous"
            break
        }
    }
}
"""


def _find():
    windows = browserwindow.windows()
    if not windows:
        return
    ids = ','.join(str(int(h)) for h in windows)
    ps = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    rows = _read([str(ps), '-NoProfile', '-NonInteractive', '-Command', _WINDOWS.replace('__HANDLES__', ids)])
    if not rows:
        return
    hits = [v for h, v in windows.items() if f'{h} verified' in rows.splitlines()]
    if len(hits) != 1:
        raise Halt('找到了同名标签页或多个 DSH 窗口，无法唯一核实。请先选中本机 DSH 页面')
    return hits[0]


def _activate(j, identity, prior):
    h = identity[0]
    j.check(False)
    if d.gui.GetForegroundWindow() != prior or browserwindow.identity(h) != identity:
        raise Halt('前台或 DSH 窗口已变化，停止切换')
    if prior != h:
        d.hands_off()
        if d.gui.IsIconic(h):
            d.gui.ShowWindow(h, 9)
        if d.gui.GetForegroundWindow() == prior:
            flows.activate(j, h, prior)
        j.wait(.12, False)
    j.hwnd = h
    j.check()
    if _find() != identity:
        raise Halt('未能复核 DSH 页面，未重复启动')
    j.check()
    return '已切换到 DeepSeek Harness 本机页面' if prior != h else 'DeepSeek Harness 已在前台'


def run(j):
    global _pending
    with _LOCK:
        j.check(False)
        if _pending is not None and _pending.poll() is None:
            raise Halt('DSH 正在启动，请等待已有窗口')
        prior = d.gui.GetForegroundWindow()
        cmd = _command()
        web, other = _status()
        j.check(False)
        identity = _find()
        if identity:
            if not web:
                raise Halt('已找到 DSH 页面，但本机服务未就绪，未重复打开')
            return _activate(j, identity, prior)
        if other:
            raise Halt('DSH 正在使用其他模型，未切换或启动新会话')
        j.check(False)
        if d.gui.GetForegroundWindow() != prior:
            raise Halt('前台窗口已切换，请重新发出指令')
        _pending = sp.Popen(cmd, cwd=_BASE, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL,
                            creationflags=sp.CREATE_NO_WINDOW)
        deadline = time.monotonic() + 80
        while _pending.poll() is None:
            if time.monotonic() > deadline:
                raise Halt('DSH 启动仍在进行，未重复启动')
            j.wait(.15, False)
        j.check(False)
        if _pending.returncode or not _status()[0]:
            raise Halt('未能确认本机 DSH 服务，未重试')
        for _ in range(3):
            j.wait(.35, False)
            identity = _find()
            if identity and identity[0] == d.gui.GetForegroundWindow():
                j.hwnd = identity[0]
                j.check()
                return '已启动 DeepSeek Harness，已核实本机页面'
        raise Halt('已请求启动 DSH，未确认前台页面。请检查浏览器，未重复打开')
