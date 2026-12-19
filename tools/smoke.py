"""Headless checks without registering hotkeys, opening the mic or sending input."""
import os,sys,subprocess,ast,tempfile,json
from pathlib import Path
from types import SimpleNamespace as N
os.environ['QT_QPA_PLATFORM']='offscreen'
from start import APP,ROOT,compile_bridge,check_modules
check_modules()
compile_bridge()
for f in (*APP.glob('*.py'),*Path('tools').glob('*.py')):compile(f.read_text('utf-8-sig'),str(f),'exec')
import pilot as p,flows,tankplay,workroom,identity,voice
from PySide6.QtWidgets import QLabel
assert p.VERSION==128
assert flows.plan('打开演示网页，点击查看详情，把网页正文保存到记事本')==('body',False,True,True)
assert flows.plan('不要把网页正文保存到记事本') is None
assert identity.addressed('多木打开记事本','哆沐')[0]
assert workroom.scope('支架备料').joinpath('核对图.png').is_file()
assert tankplay.parse('右1守0',[])==('右',True,'守',None)
assert tankplay.parse('右1守0打开',[]) is None
r=subprocess.run([str(APP/'Controls66.exe')],input=b'bad-command\n',capture_output=True,timeout=10)
assert r.returncode==0 and r.stdout.strip()==b'null'
app=p.QApplication([])
class Preview(p.Pilot):
    def __init__(self,ini):
        p.QWidget.__init__(self,None,p.Qt.FramelessWindowHint|p.Qt.Tool)
        self.settings=p.QSettings(ini,p.QSettings.IniFormat)
        self.nickname='哆沐'
        self.speaker=N(select=lambda _:None)
        self.remember=self.autoStudy=self.safe=True
        self.autoDSH=self.chatDSH=self.folded=self.trayOnly=False
        self.current=self.answer=self.drag=None
        self.device='';self.vlevel=0;self.shortStatus='';self.statusEnd=0
        self.shutdown=p.th.Event();self.shutdown.set()
        self.build()
with tempfile.TemporaryDirectory() as t:
    preview=Preview(str(Path(t)/'test.ini'))
    preview.settingsPage(2)
    assert any('https://github.com/ppob1/Dohmoo/issues' in x.text() for x in preview.findChildren(QLabel))
    assert any(x.pixmap() and x.pixmap().width()==148 for x in preview.findChildren(QLabel))
    preview.deleteLater()
print('PASS · V128 · Python / UI Automation / 离线指令 / 否定指令 / 口音 / 项目 / 游戏动作 / 设置页与二维码')

