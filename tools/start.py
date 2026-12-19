"""Prepare dependencies, build the included UI Automation bridge and launch."""
from pathlib import Path
import subprocess as sp, sys, os, importlib.util, re
ROOT=Path(__file__).resolve().parents[1]
APP=ROOT/'app'
sys.path.insert(0,str(APP))
os.chdir(ROOT)
def check_modules():
    import dohmoo_config
    sys.path.insert(1,str(dohmoo_config.MINI/'deps'))
    missing=[k for k in ('PySide6','PIL','win32api','numpy','scipy','playwright','openpyxl','pypdfium2','sherpa_onnx','sounddevice') if not importlib.util.find_spec(k)]
    if not missing:return
    print('缺少 Python 依赖',', '.join(missing))
    if sys.prefix==sys.base_prefix or '--offline' in sys.argv:raise SystemExit('请使用 Start.cmd 或先在虚拟环境中安装 requirements.txt。')
    if input('从当前 pip 软件源安装 requirements.txt 到本目录的 .venv？[Y/n] ').strip().lower() not in ('','y','yes'):raise SystemExit(1)
    sp.check_call([sys.executable,'-m','pip','install','--only-binary=:all:','-r','requirements.txt'])
    importlib.invalidate_caches()
def compile_bridge():
    framework=Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319'
    exe=APP/'Controls66.exe'
    if exe.exists() and exe.stat().st_mtime_ns>=(APP/'Controls.cs').stat().st_mtime_ns:return
    refs=['UIAutomationClient','UIAutomationTypes','WindowsBase']
    cmd=[str(framework/'csc.exe'),'/nologo','/optimize+','/target:exe','/codepage:65001','/r:System.Web.Extensions.dll']
    for name in refs:cmd.append('/r:'+str(framework/'WPF'/(name+'.dll')))
    sp.check_call(cmd+['/out:Controls66.exe','Controls.cs'],cwd=APP)
def diagnose():
    import pilot,voice,brain,flows,blenddesk,dohmoo_config as cfg
    print('哆沐 V%d · Windows x64'%pilot.VERSION)
    print('桌面模块、语音库、控件桥已加载')
    for what,test,hint in [
        ('浏览器',flows.BROWSER is not None,'配置 browser'),
        ('中文麦克风',all(p.is_file() for p in [voice.folder/'model.int8.onnx',voice.folder/'tokens.txt',voice.MINI/'silero_vad.onnx']),'运行 Voice.cmd 或配置 voice'),
        ('本机推理服务',brain.ready(),'核对 api / port / model'),
        ('Blender',blenddesk.BLENDER.is_file(),'配置 blender'),
        ('DSH 控制器文件',Path(brain.CONTROL).is_file(),'配置 dsh_runtime，仍需版本校验'),
        ('性能日志',cfg.LOG.is_file(),'配置 basalt_log')]:
        print('  '+what+'    '+('检测到' if test else '未检测到 · '+hint))
    print('以上选项相互独立。文字指令和本地演示页不要求大模型。')
if __name__=='__main__':
    if os.name!='nt' or sys.maxsize<=2**32 or sys.version_info[:2]!=(3,13):raise SystemExit('请使用 Windows x64 和 Python 3.13 x64。')
    check_modules()
    compile_bridge()
    if '--voice' in sys.argv:
        from voice_setup import main
        main()
    elif '--check' in sys.argv:diagnose()
    else:
        import pilot
        sp.Popen([str(Path(sys.executable).with_name('pythonw.exe')),'-B','-X','utf8',str(APP/'pilot.py')],cwd=APP,creationflags=sp.CREATE_NO_WINDOW)

