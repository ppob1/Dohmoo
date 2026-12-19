"""Per-installation paths. No changes to the system or to other assistants."""
import json, os, sys, shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
CONFIG=ROOT/'local.json'
DATA=json.loads(CONFIG.read_text('utf-8-sig')) if CONFIG.is_file() else {}
def get(key,default=''):
    return os.environ.get('DOHMOO_'+key.upper()) or DATA.get(key) or default
def path(key,default):
    p=Path(os.path.expandvars(str(get(key,default)))).expanduser()
    return p if p.is_absolute() else ROOT/p
MINI=path('voice','models')
RUNTIME=path('dsh_runtime','runtime')
PY=str(path('dsh_python',sys.executable))
CONTROL=str(RUNTIME/'desktop-qwen/controller.py')
LOG=path('basalt_log',RUNTIME/'logs/qwen-basalt.out.log')
PORT=int(get('port',8082))
MODEL=get('model','qwen4-abliterated-basalt')
API=get('api','basalt')
if not (1<=PORT<=65535 and API in ('basalt','openai')):raise ValueError('请检查 local.json 中的 api 和 port')
pf=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))
x86=Path(os.environ.get('ProgramFiles(x86)',str(pf)))
BLENDER=path('blender',shutil.which('blender.exe') or next(iter(sorted((pf/'Blender Foundation').glob('Blender */blender.exe'),reverse=True)),'runtime/blender.exe'))
BROWSER=path('browser',next((p for p in (pf/'Google/Chrome/Application/chrome.exe',x86/'Microsoft/Edge/Application/msedge.exe',pf/'Microsoft/Edge/Application/msedge.exe',Path(os.getenv('LOCALAPPDATA','.'))/'Google/Chrome/Application/chrome.exe') if p.is_file()),'runtime/chrome.exe'))

