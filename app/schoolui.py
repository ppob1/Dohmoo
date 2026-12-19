"""Local-only learning dashboard. Examples are summarized, never exported by the UI."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog,QLabel,QHBoxLayout,QVBoxLayout,QPushButton,QComboBox,QTextBrowser
import time,html,studylog as log,academy
def display(db,selected='备料'):
 blocks=[]
 for k,title in sorted(log.NAMES.items(),key=lambda kv:kv[1]!=selected):
  history=[s for s in db['skills'] if s['kind']==k]
  samples=[r for r in db['samples'] if r['kind']==k]
  exams=[r for r in db['exams'] if r['kind']==k]
  if not history and not samples:
   if title==selected:blocks.append(f'<p>{title} 尚无样本，先完成一次对应任务。</p>')
   continue
  s=academy.current(db,k) or (history[-1] if history else None)
  label=academy.labels[s['state']] if s else '积累中'
  hits=s['uses'] if s else 0
  blocks.append(f'<p><b style="font-size:16px">{title}</b>　<span style="color:#1b776d">{label}</span>　{len(samples)} 条样本　{len(exams)} 次考试　当前方法调用 {hits} 次</p>')
  if s:blocks.append('<p>'+html.escape(s['text'])+'</p>')
  if k=='tank' and samples:
   import tankstudy
   rounds=[a['metrics'] for a in samples if a['metrics'].get('stages')]
   if rounds:
    blocks.append('<p><b>分关练习</b>　'+tankstudy.describe(rounds[-20:])+'</p>')
    last=rounds[-1]
    reasons=[tag for a in last['events'] for tag in a['flags']]
    blocks.append(f"<div>上局 {last['fps']} 帧/秒　决策 {last['lag_ms']} ms　受阻 {last['blocked']} 次</div>")
    blocks.append('<div>结束与损命线索　'+('、'.join(dict.fromkeys(reasons)) or '无')+'</div>')
   if db.get('validations'):
    test=db['validations'][-1]
    blocks.append('<p><b>最近独立考试</b>　'+tankstudy.describe(test['rows'])+'</p>')
   for sample in reversed(samples[-3:]):
    m=sample['metrics']
    if 'ended' not in m:continue
    label='通关' if m.get('won') else '提前结束' if m['ended'] else '到时'
    blocks.append(f"<div>V{m.get('build',m['engine'])}　{m['score']} 分　第 {m['level']} 关　生命 {m['lives']}　{label}　{m['lag_ms']} ms　校准 {m['corrected']}　避弹 {m.get('dodged',0)}</div>")
  for x in reversed(exams[-3:]):
   g=x['grade'];unit='中位分' if k=='tank' else f'答对题数 / {g["count"]}'
   if k=='tank':
    lives=[sum(p[side]['lives'] for p in x['pairs']) for side in ('plain','guided')]
    unit=('旧法对新法　' if x.get('baseline') else '无提示对方法　')+f"生命合计 {lives[0]} → {lives[1]}　中位分"
   if 'clears' in g:blocks.append(f"<div>过关总数 {g['clears'][0]} → {g['clears'][1]} 关</div>")
   if k=='tank' and 'ended' in g:blocks.append(f"<div>提前结束 {g['ended'][0]} → {g['ended'][1]} 局</div>")
   blocks.append('<div style="color:#566777">'+time.strftime('%m-%d %H:%M',time.localtime(x['at']))+f'　{unit}　{g["base"]} → {g["guided"]}　{academy.labels[x["after"]]}</div>')
  blocks.append('<br><hr>')
 return ''.join(blocks) or '<p>还没有样本。完成一次自主项目、建模或坦克试玩后回来查看。</p>'
class School(QDialog):
 def __init__(self,host):
  super().__init__(host,Qt.Dialog|Qt.WindowStaysOnTopHint)
  self.host=host;self.setWindowTitle('哆沐 · 学习中心');self.resize(620,560)
  self.setStyleSheet('''QDialog{background:#f2f5f7} QWidget{font:14px "Microsoft YaHei UI";color:#172636}
  QPushButton,QComboBox{background:white;padding:7px 11px;border:1px solid #dde4ea;border-radius:9px}
  QPushButton:hover{background:#e3f3ef} QTextBrowser{background:white;border:0;border-radius:13px;padding:13px}
  QPushButton#go{background:#166c63;color:white}''')
  box=QVBoxLayout(self);box.setContentsMargins(22,18,22,20);box.setSpacing(12)
  self.title=QLabel();self.title.setStyleSheet('font-size:19px;font-weight:600');box.addWidget(self.title)
  box.addWidget(QLabel('考试对照组在左，候选在右。坦克每轮三局练习，新方法再考六局。F8 停止。'))
  self.browser=QTextBrowser();self.browser.setOpenLinks(False);box.addWidget(self.browser)
  self.note=QLabel('自主学习会提炼和考试。已启用的方法可单独复验或停用。');self.note.setWordWrap(True);box.addWidget(self.note)
  line=QHBoxLayout();box.addLayout(line)
  self.kind=QComboBox();self.kind.addItems(['备料','性能','建模','坦克']);line.addWidget(self.kind)
  for label,act in [('自主学习','自主学习'),('复验','能力考试'),('停用','停用技能'),('暂停学习','暂停'),('刷新','')]:
   b=QPushButton(label);line.addWidget(b)
   if act=='自主学习':b.setObjectName('go')
   if act=='暂停':self.toggle=b
   b.clicked.connect(lambda _,op=act:self.submit(op))
  self.kind.currentIndexChanged.connect(lambda *_:self.refresh())
  self.train=QPushButton('持续训练坦克大战');self.train.clicked.connect(lambda *_:self.submit('持续训练'));box.addWidget(self.train)
  self.refresh()
 def refresh(self):
  tank=self.kind.currentText()=='坦克'
  self.train.setVisible(tank)
  self.train.setText('停止当前坦克任务' if getattr(getattr(self.host,'current',None),'requires_memory128',False) else '持续训练坦克大战')
  self.note.setText('自主学习训练一轮，复验独立玩五局。持续训练会循环，按 F8 停止。' if tank else '自主学习会提炼和考试。已启用的方法可单独复验或停用。')
  try:
   db=log.load(self.host.engine) if self.host.remember else log.default()
   self.toggle.setText('恢复学习' if db['paused'] else '暂停学习')
   self.title.setText(('学习中心   ·   '+str(len(db['samples']))+' 条本机样本'+('    已暂停' if db['paused'] else '')) if self.host.remember else '本机记忆已关闭')
   self.browser.setHtml(display(db,self.kind.currentText()) if self.host.remember else '请先在设置中开启本机记忆。')
  except Exception:self.browser.setPlainText('本机学习库无法读取，原文件已保留。')
 def submit(self,act):
  if not act:self.refresh();return
  if act=='持续训练' and getattr(self.host.current,'requires_memory128',False):
   self.host.abort(False);self.note.setText('本次坦克任务已停止。');self.refresh();return
  if self.host.current or self.host.answer:
   self.note.setText('有任务在进行，请先让它完成或按 F8 停止。');return
  if not self.host.remember:return
  s=self.toggle.text() if act=='暂停' else act+' '+self.kind.currentText()
  self.close();self.host.view('console');self.host.start(s)

