import sys,os,time,threading as th,traceback,ctypes as C,re,math,queue
from pathlib import Path
import desktop as d,glass
from PySide6.QtCore import QPoint
from PySide6.QtGui import QRegion
from PySide6.QtWidgets import QScrollArea
from actions import Engine,stop_phrase,norm,Halt,Cancelled
import brain,talk,apps,flows,accent,identity,background,pilotmetrics,duplex31
from pilotstage import VERSION
from PySide6.QtCore import Qt,QTimer,QRectF,QPointF,QSize,QSettings,QObject,Signal,QEvent
from PySide6.QtGui import QColor,QIcon,QPainter,QPen,QFont,QPainterPath,QBrush,QLinearGradient,QPixmap,QGuiApplication,QCursor,QFontMetrics
from PySide6.QtWidgets import (QApplication,QFrame,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QPushButton,QCheckBox,QComboBox,QSizePolicy,QMenu,QSystemTrayIcon)
from controls_ui import Toggle,Picker
ROOT=Path(__file__).resolve().parent
ACCENT='#71f1c8';INK='#112c31'
def log(s):
    with (ROOT/'local.log').open('a',encoding='utf8') as f:f.write(time.strftime('%F %T')+' '+s+'\n')
def icon(style,size=22,color='#dcf2f6'):
    m=QPixmap(size*2,size*2);m.fill(Qt.transparent)
    p=QPainter(m);p.setRenderHint(QPainter.Antialiasing);p.scale(size/12,size/12)
    p.setPen(QPen(QColor(color),1.7,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    def line(a,b,c,z):p.drawLine(QPointF(a,b),QPointF(c,z))
    if style=='logo':
        g=QLinearGradient(0,0,22,22);g.setColorAt(0,QColor('#a1f7d2'));g.setColorAt(1,QColor('#38c6ce'))
        p.setBrush(g);p.setPen(Qt.NoPen);p.drawRoundedRect(QRectF(1,1,22,22),7,7)
        path=QPainterPath(QPointF(5,11));path.lineTo(18.6,5);path.lineTo(13,19);path.lineTo(10.7,13.4);path.closeSubpath()
        p.fillPath(path,QColor('#10313a'));p.setPen(QPen(QColor('#71f1c8'),1.1));line(10,14,15,9)
    elif style=='keyboard':
        p.drawRoundedRect(QRectF(2,5,20,14),3,3)
        for x in (6,10,14,18):
            for y in (9,12):p.drawPoint(QPointF(x,y))
        line(8,15.5,16,15.5)
    elif style=='dot':
        p.drawEllipse(QPointF(12,12),8,8);p.setBrush(QColor(color));p.drawEllipse(QPointF(12,12),1.5,1.5)
    elif style=='up':line(5,15,12,8);line(12,8,19,15)
    elif style=='mic':
        p.drawRoundedRect(QRectF(9,2,6,13),3,3);p.drawArc(QRectF(5,4,14,14),180*16,180*16);line(12,18,12,22);line(9,22,15,22)
    elif style=='send':line(12,20,12,4);line(5,11,12,4);line(19,11,12,4)
    elif style=='stop':p.setPen(Qt.NoPen);p.setBrush(QColor(color));p.drawRoundedRect(QRectF(5,5,14,14),3,3)
    elif style=='fold':line(5,12,19,12)
    elif style=='close':line(6,6,18,18);line(18,6,6,18)
    elif style=='more':
        for y,x in [(6,9),(12,15),(18,8)]:
            line(3,y,x-2,y);line(x+2,y,21,y);p.drawEllipse(QPointF(x,y),2,2)
    elif style=='target':
        p.drawRoundedRect(QRectF(3,4,18,13),2,2);line(12,17,12,20);line(8,20,16,20)
    elif style=='marks':
        for x in [4,14]:
            for y in [4,14]:p.drawRoundedRect(QRectF(x,y,6,6),1,1)
    elif style=='eye':
        path=QPainterPath(QPointF(2,12));path.cubicTo(8,2,16,2,22,12);path.cubicTo(16,22,8,22,2,12);p.drawPath(path);p.drawEllipse(QPointF(12,12),3,3)
    p.end();m.setDevicePixelRatio(2)
    return QIcon(m)
def box(parent,vertical=True,gap=8,pad=0):
    layout=(QVBoxLayout if vertical else QHBoxLayout)(parent)
    layout.setContentsMargins(pad,pad,pad,pad);layout.setSpacing(gap)
    return layout
def label(text,css=''):
    w=QLabel(text);w.setTextFormat(Qt.PlainText);w.setStyleSheet(css)
    return w
def button(text,cb,style='',tip='',size=None):
    w=QPushButton(text);w.setFocusPolicy(Qt.NoFocus);w.setCursor(Qt.PointingHandCursor)
    w.setToolTip(tip or text);w.setAccessibleName(tip or text)
    if style:w.setStyleSheet(style)
    if size:w.setFixedSize(*size)
    w.clicked.connect(lambda checked=False:cb())
    return w
def tool(t,cb,tip,width=29):
    w=button('',cb,'QPushButton{background:transparent;border:none;border-radius:8px;padding:0}QPushButton:hover{background:#344558}',tip,(width,width));w.setIcon(icon(t,18));return w
class Level(QWidget):
    def __init__(self):
        super().__init__();self.setFixedSize(54,24);self.val=0;self.listening=False
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.setPen(Qt.NoPen)
        p.setBrush(QColor(ACCENT if self.listening else '#68809c'))
        for i,a in enumerate((3,6,11,7,15,10,6,13,7,4)):
            h=min(22,(a*(.6+self.val*1.2) if self.listening else a*.6))
            p.drawRoundedRect(QRectF(i*5.2,12-h/2,2.9,h),1.4,1.4)
        p.end()
class Overlay(QWidget):
    def __init__(self,screen,items):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        for attr in (Qt.WA_TranslucentBackground,Qt.WA_ShowWithoutActivating,Qt.WA_TransparentForMouseEvents):self.setAttribute(attr)
        self.scr=screen;self.setGeometry(screen.geometry());self.items=items
        self.show();self.raise_()
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);r=self.scr.devicePixelRatio();g=self.scr.geometry()
        left,top=g.x(),g.y();p.setFont(QFont('Segoe UI',10,QFont.Bold))
        for v in self.items:
            x=(v['cx']-left)/r;y=(v['cy']-top)/r
            if not self.rect().contains(round(x),round(y)):continue
            w=min(460,max(24,v.get('w',46)/r));h=min(200,max(22,v.get('h',34)/r))
            main=len(self.items)==1
            if v.get('role')=='Grid' and not main:
                w,h=v['w']/r,v['h']/r
                tile=QRectF(x-w/2,y-h/2,w,h)
                p.setPen(QPen(QColor('#203b51'),2));p.setBrush(QColor(20,60,85,16));p.drawRect(tile)
                p.setPen(QPen(QColor('#87ebde'),1));p.drawRect(tile)
                p.setPen(Qt.NoPen);p.setBrush(QColor('#133a4a'))
                tag=QRectF(x-13,y-10,26,20);p.drawRoundedRect(tag,6,6)
                p.setPen(QColor('#ccfff3'));p.drawText(tag,Qt.AlignCenter,str(v['id']))
                continue
            if main:
                p.setPen(QPen(QColor('#11293c'),5));p.setBrush(QColor(75,255,212,33))
                p.drawRoundedRect(QRectF(x-w/2,y-h/2,w,h),7,7)
                p.setPen(QPen(QColor('#7cffdc'),3));p.drawRoundedRect(QRectF(x-w/2,y-h/2,w,h),7,7)
                p.drawEllipse(QPointF(x,y),6,6)
            title=(v.get('name') or '目标')[:24] if main and not v.get('id') else str(v['id'])
            bw=max(24,p.fontMetrics().horizontalAdvance(title)+12)
            a=max(0,min(self.width()-bw,x-w/2));b=max(0,min(self.height()-22,y-h/2-10))
            z=QRectF(a,b,bw,21)
            p.setBrush(QColor('#1b3947'));p.setPen(QPen(QColor('#8ff6d6'),1.5));p.drawRoundedRect(z,6,6)
            p.setPen(QColor('#eafffa'));p.drawText(z,Qt.AlignCenter,title)
        p.end()
class MetricsLine(QWidget):
    """A click-through line below the bar, outside its glass mask."""
    def __init__(self,owner):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|
                         Qt.NoDropShadowWindowHint|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        for attr in (Qt.WA_TranslucentBackground,Qt.WA_ShowWithoutActivating,Qt.WA_TransparentForMouseEvents):
            self.setAttribute(attr)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAccessibleName('Basalt 速度和系统占用')
        self.owner=owner
        self.setWindowTitle('哆沐 · 性能')
        self.setFixedSize(284,29)
        self._line=''
        owner.installEventFilter(self)
    def eventFilter(self,owner,e):
        if e.type() in (QEvent.Hide,QEvent.Show,QEvent.Move,QEvent.Resize,QEvent.WindowStateChange):
            self.follow()
        return False
    def follow(self):
        host=self.owner
        if host.shutdown.is_set():
            self.hide();return
        region=host.screen().availableGeometry()
        if host.trayOnly or host.isMinimized():
            x=region.right()-self.width()-10
            y=region.bottom()-self.height()-5
        elif not host.isVisible():
            self.hide();return
        else:
            x=host.x()+(host.width()-self.width())//2
            y=host.y()+host.height()
            if y+self.height()>region.bottom()+1:y=host.y()-self.height()
        x=max(region.left(),min(x,region.right()-self.width()+1))
        y=max(region.top(),min(y,region.bottom()-self.height()+1))
        self.move(x,y)
        if not self.isVisible():self.show()
    def setText(self,line):
        if line==self._line:return
        self._line=line;self.setAccessibleDescription(line);self.update()
    def text(self):
        return self._line
    def paintEvent(self,e):
        stale=self._line.startswith('上次 ')
        items=[item.split(' ',1) for item in re.split(r'\s{2,}',self._line.removeprefix('上次 ').strip())]
        if len(items)!=4 or any(len(v)!=2 for v in items):return
        p=QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            p.setRenderHint(QPainter.TextAntialiasing)
            capsule=QRectF(1.5,3.5,self.width()-3,24)
            grad=QLinearGradient(0,3,0,28)
            grad.setColorAt(0,QColor(38,42,48,217));grad.setColorAt(1,QColor(21,24,29,212))
            p.setBrush(grad);p.setPen(QPen(QColor(255,255,255,58),.8));p.drawRoundedRect(capsule,12,12)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#a1a5ab' if stale or items[0][1]=='—' else '#a2d2f5'))
            p.drawEllipse(QPointF(12,15.5),2.25,2.25)
            title=QFont('Segoe UI');title.setPixelSize(11);title.setWeight(QFont.Medium)
            value=QFont('Segoe UI');value.setPixelSize(12);value.setWeight(QFont.DemiBold)
            p.setPen(QPen(QColor(255,255,255,52),1))
            p.drawLine(QPointF(152.5,10.5),QPointF(152.5,20.5))
            for (name,num),x,r in zip(items,[19,79,160,216],[75,150,213,276]):
                p.setFont(title);p.setPen(QColor('#c4c9d0'))
                p.drawText(QPointF(x,19.5),name)
                at=x+QFontMetrics(title).horizontalAdvance(name)+4
                p.setFont(value);p.setPen(QColor('#f8f9fb'))
                p.save();p.translate(at,19.5)
                p.scale(min(1.,(r-at)/max(1,QFontMetrics(value).horizontalAdvance(num))),1.)
                p.drawText(QPointF(0,0),num);p.restore()
        finally:p.end()
class Bus(QObject):
    event=Signal(object)
class Pilot(QWidget):
    def __init__(self):
        super().__init__(None,Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.Tool)
        self.setWindowTitle(identity.WINDOW);self.setWindowIcon(glass.logo());self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.settings=QSettings(str(ROOT/'preferences.ini'),QSettings.IniFormat)
        self.nickname=self.settings.value('nickname',identity.DEFAULT)
        self.autoDSH=VERSION>=38 and self.settings.value('autoDSH',False,type=bool)
        self.localReply=True
        self.chatDSH=self.settings.value('sameChat',False,type=bool)
        self.remember=self.settings.value('remember',True,type=bool)
        self.autoStudy=self.settings.value('autoStudy',True,type=bool)
        self.safe=self.settings.value('confirm',True,type=bool)
        self.bus=Bus();self.bus.event.connect(self.dispatch,Qt.QueuedConnection)
        self.shutdown=th.Event();self.engine=Engine(self)
        self.voice_ok=None;self.voice_target=None;self.mic=None;self.mic_pending=False;self.last=0;self.target=0;self.current=None
        self.overlays=[];self.answer=None;self.drag=None;self.revision=0;self.folded=False
        self.device=self.settings.value('device','');self.vlevel=0.;self.hoterrors=[]
        self.listenState='已关闭';self.testing=False;self.lastSound=0;self.signalAt=0;self.transcript=''
        self.testTimer=QTimer(self);self.testTimer.setSingleShot(True);self.testTimer.timeout.connect(self.endTest)
        self.speaker=talk.Duplex(lambda token,s:self.bus.event.emit(('output',token,s)))
        self.duplex_trial=False;self.enrollment=None;self.talking='';self.echoGuard=False
        self.build();self.makeTray()
        self.perf=pilotmetrics.Monitor()
        self.perfTimer=QTimer(self);self.perfTimer.timeout.connect(self.updateMetrics)
        self.updateMetrics();self.perfTimer.start(1000)
        self.markerTimer=QTimer(self);self.markerTimer.setSingleShot(True);self.markerTimer.timeout.connect(self.clearMarks)
        self.watch=QTimer(self);self.watch.timeout.connect(self.updateStatus);self.watch.start(95)
        self.updateStatus()
        self.modelTimer=QTimer(self);self.modelTimer.timeout.connect(self.health);self.modelTimer.start(10500)
        self.health()
        self.fit();g=QGuiApplication.primaryScreen().availableGeometry()
        self.move(g.right()-self.width()-24,g.top()+68)
        th.Thread(target=d.listen_keys,args=(self.hotkey,self.shutdown),daemon=True).start()
        def prepare():
            try:
                import voice
                self.bus.event.emit(('prepared',voice.Mic(self.voice),voice.devices(),voice.preferred(),voice.input_id('')))
            except Exception as e:self.bus.event.emit(('problem','语音模块初始化失败：'+str(e)[:80]))
        th.Thread(target=prepare,daemon=True).start()
    def build(self):
        self.setStyleSheet(glass.CSS)
        self.modeUI='bar';self.live=False;self.side=self.settings.value('side','right')
        self.dotY=self.settings.value('dotY',.32,type=float)
        self.restoreMode='bar';self.anchor=None;self.lastTray=None;self.trayOnly=False
        self.shell=glass.Shell(self)
        root=box(self,True,0);root.addWidget(self.shell)
        main=box(self.shell,True,0);self.top=QWidget();main.addWidget(self.top)
        top=box(self.top,False,3);top.setContentsMargins(10,8,10,8)
        self.badge=tool('logo',self.toggleMic,'开关麦克风 · Ctrl + Alt + 空格',39)
        self.badge.setIcon(glass.logo());self.badge.setIconSize(QSize(37,37));self.badge.setStyleSheet('background:transparent;border:none;padding:0')
        top.addWidget(self.badge)
        titles=QVBoxLayout();titles.setSpacing(0);titles.setContentsMargins(4,0,0,0);top.addLayout(titles,1)
        self.brand=label('哆沐',"font-size:14px;font-weight:650;color:#fff")
        self.brand.setToolTip(f'Dohmoo 哆沐 · V{VERSION} · 拖动标题移动，轻点展开')
        self.statusLine=label('麦克风已关','font-size:11px;color:#d5e1f5')
        for w in (self.brand,self.statusLine):
            w.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);titles.addWidget(w)
        def tiny(sym,cb,tip):
            b=tool(sym,cb,tip,29);b.setStyleSheet('');b.setObjectName('top');b.setIconSize(QSize(18,18));top.addWidget(b);return b
        self.quickStop=tiny('stop',self.abort,'停止并关麦 · F8');self.quickStop.setIcon(icon('stop',18,'#ffb5bd'));self.quickStop.hide()
        self.openBtn=tiny('keyboard',self.toggleConsole,'展开或收起指令与技能')
        self.cfg=tiny('more',self.toggleSettings,'展开或收起设置')
        self.foldBtn=tiny('dot',self.toDot,'收成一个点，吸附屏幕边缘')
        self.closeBtn=tiny('fold',self.toTray,'隐藏到系统托盘')
        self.metrics=MetricsLine(self)
        self.body=QWidget();main.addWidget(self.body);body=box(self.body,True,8);body.setContentsMargins(12,1,12,12)
        t=QHBoxLayout();self.cross=label('');self.cross.setPixmap(icon('target',15,'#bcd4fc').pixmap(15,15));t.addWidget(self.cross)
        self.targetText=label('','color:#d1dcf0;font-size:11px');self.targetText.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed);t.addWidget(self.targetText,1)
        self.healthLabel=label('本地','font-size:11px;color:#cad7ee');t.addWidget(self.healthLabel)
        self.mode=label('');self.mode.hide();self.lv=Level();self.lv.hide()
        body.addLayout(t)
        self.note=QFrame();self.note.setObjectName('group');info=box(self.note,True,5,11)
        self.heardText=label('','font-size:12px;color:#95f6da');info.addWidget(self.heardText);self.heardText.hide()
        self.message=label('准备好了','font-size:14px;font-weight:bold');self.message.setWordWrap(True);info.addWidget(self.message)
        self.detail=label('试试说「'+self.nickname+'，打开微信」','font-size:12px;color:#e1e8f9')
        self.detail.setWordWrap(True);self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.detailScroll=QScrollArea();self.detailScroll.setWidgetResizable(True);self.detailScroll.setWidget(self.detail)
        self.detailScroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);info.addWidget(self.detailScroll)
        self.trail=label('','font-size:11px;color:#a9ecd9');self.trail.hide();info.addWidget(self.trail)
        self.traceLabels=[];body.addWidget(self.note)
        self.approval=QWidget();row=box(self.approval,False,8)
        row.addWidget(button('取消',self.abort));row.addWidget(button('确认这一步',self.approve,'QPushButton{background:#ffe1a6;border:none;color:#322513;font-weight:bold;padding:8px 16px}'))
        body.addWidget(self.approval);self.approval.hide()
        cmd=QHBoxLayout();cmd.setSpacing(7)
        self.edit=QLineEdit();self.edit.setToolTip('持续读数 得分和生命  ·  跟踪目标 绿色坦克  ·  自主玩坦克大战  ·  自主建模 加上尺寸和用途');self.edit.setMaxLength(8192);self.edit.setPlaceholderText('告诉哆沐要做什么…');self.edit.setFixedHeight(36)
        self.edit.returnPressed.connect(self.submit);cmd.addWidget(self.edit)
        send=button('',self.submit,'QPushButton{background:#d4edff;border:0;border-radius:17px;padding:0}QPushButton:hover{background:white}','执行指令',(34,34))
        send.setIcon(icon('send',19,'#213458'));send.setIconSize(QSize(19,19));cmd.addWidget(send);body.addLayout(cmd)
        bar=QHBoxLayout();bar.setSpacing(5)
        self.micBtn=button('语音',self.toggleMic,tip='语音开关')
        self.marksBtn=button('编号',lambda:self.start('显示编号'))
        self.lookBtn=button('读屏',lambda:self.start('描述当前窗口最重要的信息和下一步操作建议'))
        self.skillBtn=button('技能',self.skillMenu,tip='个人教学、DSH 技能')
        self.stopBtn=button('停止',self.abort,tip='立即中断并关闭麦克风 · F8');self.stopBtn.setObjectName('stop')
        for w in (self.micBtn,self.marksBtn,self.lookBtn,self.skillBtn,self.stopBtn):w.setFixedHeight(31);bar.addWidget(w)
        body.addLayout(bar)
        self.outputLabel=label('','font-size:12px;color:#afe9f1');self.outputLabel.hide()
        self.extra=QScrollArea();self.extra.setWidgetResizable(True);self.extra.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content=QWidget();self.extra.setWidget(content);main.addWidget(self.extra);self.extra.hide()
        form=box(content,True,11);form.setContentsMargins(15,3,15,13)
        self.groups=[];self.tabs=[]
        rail=QFrame();rail.setStyleSheet('QFrame{background:rgba(0,5,25,60);border-radius:15px}')
        parts=box(rail,False,1,3);form.addWidget(rail)
        for i,text in enumerate(('聆听','声音','操作')):
            segment=button(text,lambda index=i:self.settingsPage(index),
                'QPushButton{border:0;background:transparent;border-radius:12px;color:#dae5f5;padding:4px 9px}QPushButton:checked{background:rgba(240,249,255,51);color:white;font-weight:600}QPushButton:hover:!checked{background:rgba(255,255,255,19)}')
            segment.setCheckable(True);segment.setFixedHeight(27)
            self.tabs.append(segment);parts.addWidget(segment)
        def section(text):
            group=QFrame();group.setObjectName('group');form.addWidget(group);self.groups.append(group)
            layout=box(group,True,10,14);layout.addWidget(label(text,'font-size:14px;font-weight:600;color:white'))
            return layout
        se=section('麦克风')
        row=QHBoxLayout();se.addLayout(row)
        self.devices=Picker();self.devices.setMinimumWidth(60);self.devices.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.devices.addItem('系统默认麦克风','');self.devices.currentIndexChanged.connect(self.changeDevice);row.addWidget(self.devices,1)
        self.testBtn=button('试音',self.testMic,tip='只试音，不执行指令');row.addWidget(self.testBtn)
        row.addWidget(button('插话测试',self.startTrial,tip='同步播报时说「改成明天」，只显示结果'))
        self.signal=label('麦克风已关','font-size:12px;color:#a9bdcf');self.signal.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed);se.addWidget(self.signal)
        self.audioReply=Toggle('语音回答');self.audioReply.setChecked(self.settings.value('reply',True,type=bool));self.audioReply.toggled.connect(self.replyMode)
        import tones
        row=QHBoxLayout();se.addLayout(row)
        self.nameBox=QLineEdit(self.nickname);self.nameBox.setMaxLength(5);self.nameBox.setFixedWidth(92)
        self.nameBox.setToolTip('助手的名字和唤醒词，支持 2 至 5 个字');self.nameBox.editingFinished.connect(self.rename)
        row.addWidget(self.nameBox)
        self.wake=Toggle('先喊名字唤醒');self.wake.setChecked(self.settings.value('wake',False,type=bool))
        self.requireName=self.wake.isChecked()
        self.wake.toggled.connect(self.setWake);row.addWidget(self.wake)
        self.noise=Toggle('自动降噪');self.noise.setChecked(self.settings.value('denoise',True,type=bool))
        self.noise.toggled.connect(self.noiseMode);se.addWidget(self.noise)
        self.owner=Toggle('优先听我');self.owner.setToolTip('实验功能，按录入的声音过滤其他说话者')
        self.owner.setEnabled(False);self.owner.toggled.connect(self.filterVoice);se.addWidget(self.owner)
        row=QHBoxLayout();se.addLayout(row)
        row.addWidget(button('录入我的声音',self.train));row.addWidget(button('移除声纹',self.forgetVoice))
        se=section('语音与回答');se.addWidget(self.audioReply)
        row=QHBoxLayout();se.addLayout(row);row.addWidget(label('语气'))
        self.styleBox=Picker();self.styleBox.addItems(tones.MODES)
        self.styleBox.setCurrentText(self.settings.value('tone','自动'));self.speaker.style=self.styleBox.currentText()
        self.styleBox.currentTextChanged.connect(self.toneMode);row.addWidget(self.styleBox,1)
        row.addWidget(button('试听语气',self.listenTone))
        self.natural=QCheckBox();self.natural.setChecked(self.settings.value('natural',False,type=bool))
        row=QHBoxLayout();se.addLayout(row);row.addWidget(label('音色'))
        self.voices=Picker()
        self.voiceKeys=('hui','yao','zm_009','zm_010','classic')
        self.voices.addItems(['慧慧  ·  快速','瑶瑶  ·  快速','Kokoro 09  ·  自然','Kokoro 10  ·  自然','Kokoro 45  ·  原版'])
        selected=self.settings.value('voiceId','classic' if self.natural.isChecked() else 'hui')
        if selected not in self.voiceKeys:selected='hui'
        self.voices.setCurrentIndex(self.voiceKeys.index(selected));row.addWidget(self.voices,1)
        self.natural.setChecked(selected in self.voiceKeys[2:])
        self.speaker.select(selected)
        self.voices.currentIndexChanged.connect(self.changeVoice)
        self.voiceHint=label('','font-size:11px;color:#b9d6ec')
        se.addWidget(self.voiceHint)
        se=section('操作与记忆')
        self.check=Toggle('严格确认');self.check.setToolTip('额外核对普通点击和输入');self.check.setChecked(self.safe);self.check.toggled.connect(self.safety);se.addWidget(self.check)
        self.tips=label('联网搜索会将关键词发到公开网站。\n试试“持续读数 得分和生命”或“跟踪目标 绿色坦克”。\n“自主建模”后说用途和尺寸，“自主玩坦克大战”由模型决策。\nCtrl + Alt + J 输入指令　·　Ctrl + Alt + M 编号\nF8 或连按两次 Esc 紧急停止。','font-size:12px;color:#adbed3');self.tips.setWordWrap(True);self.tips.setText('联网搜索会将关键词发到公开网站。')
        if VERSION>=38:
            self.autoBox=Toggle('复杂分析参考 DSH')
            self.autoBox.setChecked(self.autoDSH)
            self.autoBox.toggled.connect(self.setAutoDSH)
            self.autoBox.setToolTip('本机分析会参考可用的网页问答。')
            se.addWidget(self.autoBox)
        self.chatBox=Toggle('只读 DSH · 本机回答')
        self.chatBox.setChecked(self.chatDSH)
        self.chatBox.setToolTip('从已绑定会话读取最近完成的问答，不回写。说“本地回答”可跳过网页参考。')
        self.chatBox.toggled.connect(self.setChatDSH);se.addWidget(self.chatBox)
        details=label('普通语音不回写。独立任务单独留档。','color:#adbed3;font-size:11px')
        details.setWordWrap(True);se.addWidget(details)
        self.rememberBox=Toggle('本机加密记忆与长任务进度')
        self.rememberBox.setChecked(self.remember);self.rememberBox.toggled.connect(self.setMemory);se.addWidget(self.rememberBox)
        self.autoStudyBox=Toggle('空闲时复盘与做题')
        self.autoStudyBox.setChecked(self.autoStudy);self.autoStudyBox.toggled.connect(self.setStudy);se.addWidget(self.autoStudyBox)
        self.autoStudyBox.setEnabled(self.remember)
        row=QHBoxLayout();se.addLayout(row)
        for labelText in ('最近任务','清空任务记忆'):
            row.addWidget(button(labelText,lambda checked=False,t=labelText:self.start(t)))
        row=QHBoxLayout();se.addLayout(row)
        row.addWidget(button('学习中心',self.showSchool))
        row.addWidget(button('长任务',self.showTasks))
        row.addWidget(button('后台任务',self.showBackground))
        se.addWidget(self.tips)
        from github_panel import add_project
        add_project(se,ROOT/'github.png')
        se.addWidget(button('使用说明与快捷键',lambda:os.startfile(str(ROOT/'使用说明.txt'))))
        row=QHBoxLayout();se.addLayout(row)
        row.addWidget(button('宝石小镇 · 手动',lambda:self.start('打开宝石小镇')))
        row.addWidget(button('自动经营三单',lambda:self.start('经营宝石工坊三单')))
        self.foot=label('Ctrl + Alt + 空格  开关语音        F8  停止','color:#d0dfef;font-size:11px')
        self.foot.setAlignment(Qt.AlignCenter);form.addWidget(self.foot)
        self.settingsPage(0);self.body.hide();self.setFixedWidth(284)
    def settingsPage(self,index):
        for i,w in enumerate(self.groups):
            w.setVisible(i==index);self.tabs[i].setChecked(i==index)
        self.extra.widget().layout().invalidate()
        self.extra.verticalScrollBar().setValue(0)
        if self.modeUI=='settings':self.fit();QTimer.singleShot(0,self.fit)
    def skillMenu(self):
        menu=QMenu(self)
        def teach(prefix):
            self.openText();self.edit.setText(prefix);self.edit.setCursorPosition(len(prefix))
        def guide():
            self.noteText('教我一次，以后按名字调用','说“开始示范音频导航”，单击后说“结束示范”。也可说“记住技能快速切换，先点击指定按钮，然后显示编号”。再说“执行技能快速切换，目标是音频面板”。')
        if self.engine.lessons.demo:
            menu.addAction('结束示范并保存',lambda:self.start('结束示范'))
            menu.addAction('放弃示范',lambda:self.start('放弃示范'))
        else:
            menu.addAction('怎么教我',guide)
            menu.addAction('示范操作…',lambda:teach('开始示范'))
            menu.addAction('口述或输入步骤…',lambda:teach('记住技能'))
            menu.addAction('我的技能',lambda:self.start('查看我的技能'))
            lab=menu.addMenu('Basalt 视觉探索')
            for name in ['开始网页游戏训练','查看游戏探索','游戏学习记录','复核当前画面']:
                lab.addAction(name,lambda checked=False,s=name:self.start(s))
            shop=menu.addMenu('宝石小镇  ·  琢光镇')
            for title,cmd in [('打开游戏','打开宝石小镇'),('自动经营一单','经营宝石小镇一单'),('持续后台经营','一直玩宝石小镇'),('观看经营','观看宝石小镇'),('查看学到的操作','宝石小镇经验'),('查看后台状态','宝石小镇状态'),('停止后台经营','停止宝石小镇'),('继续订单','继续经营宝石小镇'),('查看进度','宝石小镇进度')]:
                shop.addAction(title,lambda checked=False,s=cmd:self.start(s))
            bg=menu.addMenu('后台任务')
            bg.addAction('任务列表',self.showBackground)
            bg.addAction('统计摘录文件夹',lambda:self.start('后台任务摘录统计，统计摘录文件夹'))
            bg.addAction('新建只读分析…',lambda:teach('后台任务分析，交给DSH，'))
            if self.engine._pool:
                for name,state in self.engine.pool.summary():
                    task=bg.addMenu(name+'  ·  '+state)
                    task.addAction('查看结果',lambda checked=False,n=name:self.start('查看后台任务'+n))
                    if state in ('排队中','运行中'):task.addAction('取消此项',lambda checked=False,n=name:self.start('取消后台任务'+n))
                bg.addAction('清理已结束的记录',lambda:self.start('清理已完成的后台任务'))
            menu.addAction('按名称执行…',lambda:teach('执行技能'))
            menu.addSeparator()
            menu.addAction('DSH 共享技能 · 只读',lambda:self.start('列出DSH技能'))
            menu.addAction('交给 DSH 分析…',lambda:teach('交给DSH，'))
            shared=menu.addMenu('DSH 共享会话')
            shared.addAction('查看会话编号',lambda:self.start('查看 DSH 会话'))
            shared.addAction('查看上条回答',lambda:self.start('读一下刚才的回答'))
            shared.addAction('上条回答存入新记事本',lambda:self.start('把刚才的回答保存到记事本'))
            shared.addAction('接手桌面指令',lambda:self.start('执行刚才的桌面指令'))
            def copyExample():
                QApplication.clipboard().setText('仅记录，不要调用工具。哆沐，桌面：打开摘录文件夹')
                self.expand();self.noteText('已复制桌面指令示例','在共享会话里发送这句，等待回答后说“执行刚才的桌面指令”。')
            shared.addAction('复制桌面指令示例',copyExample)
            shared.addAction('继续追问…',lambda:teach('继续 DSH，'))
            shared.addAction('转交上轮本地对话…',lambda:teach('把刚才的对话交给 DSH，'))
            shared.addAction('分析当前窗口…',lambda:teach('交给 DSH，分析当前窗口的'))
            shared.addAction('朗读网页最新回答',lambda:self.start('读一下DSH的回答'))
            if VERSION>=37:
                shared.addSeparator()
                shared.addAction('共享技能清单',lambda:self.start('列出共享技能'))
                shared.addAction('记住新偏好…',lambda:teach('记住共享记忆'))
                shared.addAction('查看共享记忆',lambda:self.start('列出共享记忆'))
            sid=getattr(self,'lastDshId','')
            if not sid:
                try:
                    import frontdesk
                    sid=frontdesk.sid(self.remember)
                except Halt:pass
            if sid:
                def copyId():
                    QApplication.clipboard().setText(sid)
                    self.expand();self.noteText('已复制 DSH 会话编号','刷新 DSH，粘贴到侧栏的“搜索会话名称”。即使显示未命名也能按编号查找。')
                menu.addAction('复制 DSH 会话编号 · '+sid[8:16],copyId)
            share=menu.addMenu('DSH 任务交接')
            share.addAction('预览摘要…',lambda:teach('预览任务摘要'))
            share.addAction('总结进度…',lambda:teach('交给DSH，结合长任务'))
            share.addAction('查看回执…',lambda:teach('查看任务回执'))
            share.addAction('清除回执…',lambda:teach('清除任务回执'))
            menu.addSeparator()
            menu.addAction('看整个桌面',lambda:self.start('看整个桌面'))
            menu.addAction('未完成任务',lambda:self.start('未完成任务'))
            menu.addSeparator()
            menu.addAction('新建命名任务…',lambda:teach('新建长任务'))
            menu.addAction('长任务列表',lambda:self.start('列出长任务'))
            menu.addAction('按名称继续…',lambda:teach('继续长任务'))
            menu.addAction('开始长任务…',lambda:teach('开始长任务，'))
            menu.addAction('长任务进度',lambda:self.start('长任务进度'))
            menu.addAction('继续长任务',lambda:self.start('继续长任务'))
        menu.exec(self.skillBtn.mapToGlobal(self.skillBtn.rect().bottomLeft()))
    def showTown(self,stop=False):
        import townservice
        if not self.answer:
            self.view('console');self.noteText('宝石小镇',townservice.stop() if stop else townservice.status())
    def showBackground(self):
        self.view('console');self.start('后台任务列表')
    def showSchool(self):
        import schoolui
        if not hasattr(self,'school'):self.school=schoolui.School(self)
        self.school.refresh();self.school.show();self.school.raise_();self.school.activateWindow()
    def showTasks(self):
        self.view('console');self.start('列出长任务')
    def makeTray(self):
        self.tray=QSystemTrayIcon(glass.logo(),self);self.menu=QMenu(self)
        for text,fn in [('显示悬浮条',lambda:self.view('bar')),('打开指令框',self.openText),('设置',self.openSettings),('学习中心',self.showSchool),('长任务列表',self.showTasks),('后台任务',self.showBackground),('观看宝石小镇',lambda:self.start('观看宝石小镇')),('宝石小镇状态',lambda:self.showTown()),('停止宝石小镇',lambda:self.showTown(True)),('吸附为小点',self.toDot),('隐藏到托盘',self.toTray),('语音开关',self.toggleMic),('立即停止  F8',self.abort),('退出哆沐',self.quit)]:
            if text in ('语音开关','退出哆沐'):self.menu.addSeparator()
            self.menu.addAction(text,fn)
        self.tray.setContextMenu(self.menu);self.tray.setToolTip(identity.WINDOW)
        self.tray.activated.connect(lambda v:self.view('bar') if v==QSystemTrayIcon.Trigger else None);self.tray.show()
    def contextMenuEvent(self,e):
        self.menu.popup(e.globalPos());e.accept()
    def showEvent(self,e):
        super().showEvent(e);QTimer.singleShot(0,lambda:glass.blur(self))
    def fit(self):
        g=self.screen().availableGeometry()
        if self.folded:
            self.setFixedSize(36,36);return
        if self.modeUI=='settings':
            self.extra.setFixedHeight(min(g.height()-100,735,self.extra.widget().sizeHint().height()+4))
        if self.modeUI=='console':
            w=self.width()-53
            needed=max(19,self.detail.fontMetrics().boundingRect(0,0,w,4096,int(Qt.TextWordWrap),self.detail.text()).height()+5)
            self.detail.setMinimumHeight(needed)
            self.detailScroll.setFixedHeight(min(needed+3,196,max(80,g.height()-280)))
            self.note.setFixedHeight(self.note.layout().sizeHint().height())
            self.detailScroll.setVisible(bool(self.detail.text()))
            self.note.layout().invalidate();self.body.layout().invalidate();self.shell.layout().invalidate()
        self.layout().invalidate();self.layout().activate()
        height=max(56,self.layout().sizeHint().height(),self.layout().totalHeightForWidth(self.width()))
        if self.modeUI=='bar':height=56
        elif self.modeUI=='console':height=max(height,56+self.body.layout().sizeHint().height())
        self.setFixedHeight(height);glass.mask(self)
        reserve=self.metrics.height()
        self.move(max(g.left(),min(self.x(),g.right()-self.width()+1)),max(g.top(),min(self.y(),g.bottom()-self.height()-reserve+1)))
        self.metrics.follow()
    def view(self,mode):
        if self.answer and mode!='console':mode='console'
        g=self.screen().availableGeometry()
        if self.modeUI=='bar':self.anchor=self.pos()
        old=self.modeUI;self.modeUI=mode;self.folded=mode=='dot';self.trayOnly=False
        self.top.setVisible(not self.folded);self.body.setVisible(mode=='console');self.extra.setVisible(mode=='settings')
        self.brand.setText('设置' if mode=='settings' else '哆沐')
        self.cfg.setIcon(icon('close' if mode=='settings' else 'more',18))
        self.openBtn.setIcon(icon('up' if mode=='console' else 'keyboard',18))
        self.setFixedWidth({'dot':36,'bar':284,'console':338,'settings':360}[mode])
        if mode=='settings':self.extra.verticalScrollBar().setValue(0)
        self.setToolTip('哆沐 · 单击展开，拖动移位，右键设置' if self.folded else '')
        self.show();self.fit()
        if self.folded:self.snap(self.screen(),self.side,self.dotY)
        else:
            if self.anchor is not None:
                pos=QPoint(self.anchor)
                if pos.x()+142>g.center().x():pos.setX(pos.x()+284-self.width())
                self.move(pos)
            self.fit()
        self.shell.update();glass.blur(self);QTimer.singleShot(0,self.fit)
    def snap(self,scr,side,y):
        g=scr.availableGeometry();self.side=side;self.dotY=max(0,min(1,y))
        y=round(g.top()+(g.height()-36)*self.dotY)
        x=g.right()-19 if side=='right' else g.left()-16
        self.move(x,y)
        # Mask the hidden half as well, so it cannot spill onto a second monitor.
        self.setMask(QRegion(0 if side=='right' else 16,0,20,36))
        self.anchor=QPoint(g.right()-295 if side=='right' else g.left()+12,max(g.top(),y-10))
    def toDot(self):
        if self.answer:return
        if not self.folded:
            g=self.screen().availableGeometry()
            self.side='left' if self.geometry().center().x()<g.center().x() else 'right'
            self.dotY=(self.y()+10-g.top())/max(1,g.height()-36)
        self.view('dot')
    def toTray(self):
        if self.answer:return
        if not QSystemTrayIcon.isSystemTrayAvailable():self.toDot();return
        self.trayOnly=True;self.hide();self.metrics.follow()
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton and (self.folded or e.position().y()<56):
            self.drag=e.globalPosition().toPoint()-self.pos();self.origin=e.globalPosition().toPoint();self.moved=False
    def mouseMoveEvent(self,e):
        if self.drag is None:return
        if not self.moved and (e.globalPosition().toPoint()-self.origin).manhattanLength()<5:return
        self.moved=True
        if self.folded:self.clearMask()
        dest=e.globalPosition().toPoint()-self.drag
        self.shell.tug(e.position(),dest-self.pos())
        self.move(dest)
    def mouseReleaseEvent(self,e):
        if self.drag is None:return
        self.drag=None
        if not self.moved:
            if self.folded:self.view('bar')
            else:self.toggleConsole()
            return
        point=e.globalPosition().toPoint();scr=QGuiApplication.screenAt(point) or self.screen();g=scr.availableGeometry()
        if self.folded or (self.modeUI=='bar' and (self.x()<=g.left()+7 or self.x()+self.width()>=g.right()-7)):
            if not self.folded:self.view('dot')
            self.snap(scr,'right' if point.x()>g.center().x() else 'left',(point.y()-g.top()-18)/max(1,g.height()-36))
        else:
            self.fit()
            if self.modeUI=='bar':self.anchor=self.pos()
    def toggleFold(self):
        self.view('bar') if self.folded else self.toDot()
    def toggleConsole(self):
        self.view('bar' if self.modeUI=='console' else 'console')
    def expand(self):
        if not (self.folded or self.trayOnly or self.modeUI=='settings'):self.view('console')
    def openSettings(self):
        if self.modeUI!='settings' or self.trayOnly:
            self.restoreMode=self.modeUI if self.modeUI!='settings' else 'bar'
            self.dotRestore=self.side,self.dotY
            self.backToTray=self.trayOnly
            self.view('settings')
    def toggleSettings(self):
        if self.modeUI!='settings':self.openSettings();return
        if self.restoreMode=='dot':self.side,self.dotY=self.dotRestore
        self.view(self.restoreMode)
        if getattr(self,'backToTray',False):self.toTray()
    def rename(self):
        s=self.nameBox.text().strip()
        if not re.fullmatch(r'[一-龥A-Za-z]{2,5}',s) or stop_phrase(s):
            self.nameBox.setText(self.nickname);return
        if self.mic:self.mic.nickname=s
        self.nickname=s;self.settings.setValue('nickname',s);self.noteText('助手称呼已更新','可以说「'+s+'，打开微信」')
    def noiseMode(self,on):
        self.settings.setValue('denoise',on)
        if self.mic:self.mic.denoise=on
    def changeVoice(self,index):
        key=self.voiceKeys[index];self.speaker.select(key)
        self.natural.setChecked(index>=2)
        self.settings.setValue('voiceId',key)
        self.settings.setValue('natural',index>=2)
        self.outputLabel.clear()
        QTimer.singleShot(0,self.fit)
    def toneMode(self,s):
        self.settings.setValue('tone',s);self.speaker.style=s
    def listenTone(self):
        if self.testing or self.current:return
        self.speaker.speak('你好，我是'+self.nickname+'。别急，我在听。今天的任务完成啦！',self.natural.isChecked())
    def replyMode(self,on):
        self.settings.setValue('reply',on)
        if not on:self.speaker.interrupt();self.outputLabel.clear()
    def say(self,s):
        if s and self.audioReply.isChecked() and self.mic and self.mic.enabled and not self.testing:
            self.speaker.speak(s,self.natural.isChecked())
    def setAutoDSH(self,on):
        self.autoDSH=on;self.settings.setValue('autoDSH',on)
        self.engine.dsh_turn=0
    def setChatDSH(self,on):
        self.chatDSH=on;self.settings.setValue('sameChat',on)
        self.engine.dsh_turn=0
    def setStudy(self,on):
        self.autoStudy=on;self.settings.setValue('autoStudy',on)
        if not on:
            import schoolidle
            schoolidle.cancel(self.engine)
    def setMemory(self,on):
        self.autoStudyBox.setEnabled(on)
        if not on:
            import schoolidle
            schoolidle.cancel(self.engine)
        self.engine.dsh_turn=0;self.lastDshId=''
        self.remember=on;self.settings.setValue('remember',on)
        if hasattr(self,'school'):self.school.refresh()
        import taskshare
        taskshare.invalidate(self.engine)
        if not on and self.current:
            self.current.remember=False
            if getattr(self.current,'dsh_kind',None):self.abort(False)
    def safety(self,on):
        self.safe=on;self.settings.setValue('confirm',on)
    def changeDevice(self):
        self.device=self.devices.currentData() or '';self.settings.setValue('device',self.device)
        if self.mic and self.mic.enabled:
            enrolling=self.enrollment is not None
            self.mute()
            if not enrolling:self.toggleMic()
    def updateMetrics(self):
        # Monitor returns cached values. Sampling stays off the GUI thread.
        self.metrics.setText(self.perf.line())
        self.metrics.setToolTip(self.perf.tooltip())
        self.metrics.follow()
    def updateStatus(self):
        h=d.gui.GetForegroundWindow()
        if d.usable(h):self.target=h
        elif h and d.pid(h)!=os.getpid():self.target=0
        title=d.caption(self.target) or '请先选中目标窗口'
        self.targetText.setText(self.targetText.fontMetrics().elidedText(title,Qt.ElideRight,252))
        self.targetText.setToolTip(title)
        on=bool(self.mic and self.mic.enabled)
        self.mode.setText(('● '+self.listenState) if on else '麦克风已关')
        if on:
            age=time.monotonic()-self.lastSound
            val=max(0,min(16,int(16*(1+math.log10(max(.001,self.vlevel))/3))))
            line='▰'*val+'▱'*(16-val)
            hint='无明显声音，检查所选麦克风' if age>4 else '有输入' if age<.4 else '等待说话'
            if self.testing:hint='仅试音，不执行操作'
            self.signal.setText(line+'   '+hint)
            self.signal.setStyleSheet('font-size:12px;color:'+('#ffc984' if age>4 else '#71f1c8'))
        lesson=self.engine.lessons.status()
        self.skillBtn.setText('示范中' if lesson else '技能')
        if lesson:
            self.signal.setText(self.signal.fontMetrics().elidedText(lesson,Qt.ElideMiddle,367));self.signal.setStyleSheet('font-size:12px;color:#ffcb81')
        elif not on:self.signal.setText('点左上角的圆球开启麦克风')
        self.live=on
        if self.modeUI=='settings':
            loading=self.speaker.choice.startswith('zm_') and not getattr(self.speaker.cpu,'ready',False)
            hint='正在加载本机音色…' if loading else '实时合成，指令和对话使用同一音色'
            if self.outputLabel.text():hint=self.outputLabel.text()
            self.voiceHint.setText(hint)
        state=self.listenState if on else '麦克风已关'
        if self.modeUI=='bar' and time.monotonic()<getattr(self,'statusEnd',0):state=self.shortStatus
        if self.current:
            state=self.message.text()[:18]
            if getattr(self.current,'stage',None):state=f'{self.current.stage}/{self.current.total} · '+state.split(' · ')[0]
        if lesson:state=lesson
        if self.modeUI=='settings':state='哆沐  ·  '+state
        if time.monotonic()>getattr(self,'townNext',0):
            import townservice
            self.townNext=time.monotonic()+1
            self.townOn=townservice.running()
        if getattr(self,'townOn',False) and self.modeUI=='bar' and not self.current and not on and time.monotonic()>=getattr(self,'statusEnd',0):
            state='小镇经营中'
        if self.chatDSH and not self.current and not self.testing and not on:state='DSH · '+state
        self.statusLine.setText(self.statusLine.fontMetrics().elidedText(state,Qt.ElideRight,max(56,self.statusLine.width()-1)))
        self.statusLine.setToolTip(state)
        rows=self.engine._pool.summary() if self.engine._pool else []
        busy=sum(st in ('运行中','排队中') for _,st in rows)
        if busy and not self.current and self.modeUI=='bar' and time.monotonic()>=getattr(self,'statusEnd',0):
            self.statusLine.setText('后台 '+str(busy)+' 项'+(' · 听' if on else ''))
        if rows and getattr(self,'bg_watch',None) and not self.current and not self.answer:
            key=self.bg_watch
            if (key=='*' or any(n==key for n,_ in rows)) and getattr(self,'bg_rows',None)!=rows:
                self.bg_rows=rows
                _,msg=self.engine.background_command(('list','','') if key=='*' else ('view',key,''))
                self.noteText('后台任务',msg)
        self.quickStop.setVisible(bool(self.current or on or lesson or self.speaker.busy or busy or getattr(self,'townOn',False)))
        hint='哆沐 · '+('麦克风已开启' if on else '麦克风已关')+(' · DSH → 本机' if self.chatDSH else '')
        if self.lastTray!=hint:
            self.lastTray=hint;self.tray.setToolTip(hint);self.tray.setIcon(glass.logo(on))
            self.badge.setIcon(glass.logo(on))
            self.statusLine.setStyleSheet('font-size:11px;color:'+('#82f8ca' if on else '#d5e1f5'))
            self.shell.update()
        if self.folded and on and self.isVisible():self.shell.update()
    def health(self):
        th.Thread(target=lambda:self.bus.event.emit(('health',brain.ready())),daemon=True).start()
    def clearMarks(self):
        self.markerTimer.stop()
        for w in self.overlays:w.close();w.deleteLater()
        self.overlays=[]
    def noteText(self,a,b):
        if self.modeUI=='settings' and not self.trayOnly and (self.testing or a.startswith(('试音','没有识别','录入','没听清','声音','麦克风不可用','已开启个人','找不到所选'))):
            self.view('console')
        self.statusEnd=time.monotonic()+3.5
        self.shortStatus=(b if a.startswith(('完成','未完成')) else a).split('\n')[0][:32]
        self.detailScroll.verticalScrollBar().setValue(0)
        self.message.setText(a[:90]);self.detail.setText(b[:850] if len(b)>320 else b);self.detail.setVisible(bool(b))
        QTimer.singleShot(0,self.fit)
    def openText(self):
        self.updateStatus();self.view('console');self.raise_();self.activateWindow()
        try:d.gui.SetForegroundWindow(int(self.winId()))
        except Exception:pass
        self.edit.setFocus();self.edit.selectAll()
    def submit(self):
        s=self.edit.text().strip()
        if s:self.edit.clear();self.start(s)
    def start(self,s,source='text'):
        if source=='text' and self.modeUI=='settings':self.view('console')
        self.updateStatus()
        if source!='voice':self.heardText.hide()
        if stop_phrase(s):self.abort(False);return
        self.bg_watch=None
        if re.search('宝石小镇|琢光镇|宝石工坊|后台经营',s):
            import gem,townservice
            try:town=gem.request(s)
            except Halt:town=None
            if town and town[0] in ('status','stop','lessons'):
                import towncoach
                msg=townservice.stop() if town[0]=='stop' else towncoach.summary() if town[0]=='lessons' else townservice.status()
                if not self.answer:self.expand();self.noteText('宝石小镇',msg)
                if source=='voice':self.say(msg)
                return
        request=background.request(s)
        if request:
            if self.answer:return
            op,key,_=request
            self.edit.clearFocus()
            if d.pid(d.gui.GetForegroundWindow())==os.getpid():d.focus(self.target)
            ok,msg=self.engine.background_command(request)
            self.noteText('后台任务' if ok else '未完成',msg)
            if op in ('view','list') or msg.startswith('已加入'):
                self.bg_watch='*' if op=='list' else key
                self.bg_rows=self.engine.pool.summary() if op!='start' else None
            if op in ('view','list') or not ok:self.expand()
            if source=='voice':self.say(msg[:130])
            return
        self.cancelQuestion();self.clearMarks()
        self.speaker.interrupt();self.outputLabel.clear()
        self.traceLabels=[];self.trail.hide()
        h=self.target
        self.edit.clearFocus()
        if d.pid(d.gui.GetForegroundWindow())==os.getpid():d.focus(h)
        self.current=self.engine.start(s,h,source)
        self.current.audio_generation=self.speaker.gen
    def cancelQuestion(self):
        self.voice_ok=None
        if self.answer:
            self.answer[1].set();self.answer=None
        self.approval.hide()
    def approve(self):
        if not self.answer:return
        self.voice_ok=None
        j,event,decision=self.answer
        self.answer=None;self.approval.hide();self.clearMarks()
        if d.pid(d.gui.GetForegroundWindow())==os.getpid():d.focus(j.hwnd)
        decision.append(True);event.set()
    def abort(self,mute=True):
        self.bg_watch=None
        if mute:
            import townservice
            townservice.stop()
            self.engine.emergency()
        self.engine.lessons.cancel()
        self.speaker.interrupt();self.outputLabel.clear()
        self.engine.stop();self.current=None;self.cancelQuestion();self.clearMarks()
        if self.engine.job:self.engine.job.cleared=True
        self.traceLabels=[];self.trail.hide()
        self.engine.saved=None
        if mute:self.mute()
        self.noteText('已停止','麦克风已关闭' if mute else '等待下一条指令')
    def hotkey(self,op):
        if op=='stop':self.engine.lessons.cancel();self.speaker.interrupt();self.engine.emergency()
        self.bus.event.emit(('key',op))
    def independent(self,val):
        import shellroute,overview
        s=flows.correct(val)
        import browserwindow
        req=browserwindow.request(s)
        if req and req[0]=='recent' or background.request(s):return True
        if norm(s) in ('开始网页游戏训练','查看游戏探索','游戏学习记录','查看游戏经验','网页游戏训练'):return True
        if s in ('宝石小镇状态','查看宝石小镇状态','停止宝石小镇','宝石小镇经验','观看宝石小镇'):return True
        if shellroute.request(s) or overview.request(s):return True
        name=apps.app_request(norm(s))
        return name in ('微信','dsh') or name in flows.LAUNCH or name in flows.ALIASES or apps.mic_question(norm(s))
    def setWake(self,on):
        self.requireName=on
        if self.mic:self.mic.requireName=on
        self.settings.setValue('wake',on)
    def guarded(self):
        return self.requireName or bool(self.mic and self.mic.profile.enabled)
    def voiceChunk(self,j,text,final):
        self.bus.event.emit(('tts_piece',j,text,final))
    def voice(self,k,value,token):
        if self.mic and token!=self.mic.epoch:return
        if k=='sustain':
            if self.speaker.playing and (getattr(self,'echoGuard',False) or (self.duplex_trial and self.testing)):
                self.speaker.duck(True)
            return
        if self.duplex_trial and self.testing:
            if k=='speech':
                self.trial_overlap=bool(self.speaker.playing)
                if self.trial_overlap:self.speaker.duck(True)
            if k=='heard' and self.speaker.similar(value):k='echo'
        if k=='speech' and not self.testing:
            if getattr(self.engine,'_review_job',None):
                import schoolidle
                schoolidle.cancel(self.engine)
            active=self.engine.job
            resumable=active and (getattr(active,'gaming',False) or getattr(active,'visual_agent',False))
            if (self.guarded() or resumable) and active and active is self.current and self.voice_ok is None and not active.cancel.is_set():
                active.voice_hold=True
                self.voice_paused=active
            self.echoGuard=self.speaker.playing or time.monotonic()-self.speaker.last<.95
            self.mixed_at_start=self.echoGuard and not self.guarded() and duplex31.competing(self.speaker)
            # Only attenuate conversational speech. Physical desktop actions still stop immediately.
            if self.speaker.playing and (self.current is None or getattr(self.current,'chat',False) or resumable) and self.voice_ok is None:
                self.speaker.duck(True)
                k='overlap'
            elif resumable and getattr(self,'voice_paused',None) is active:
                k='overlap'
            elif not self.guarded():
                self.speaker.interrupt()
                if self.voice_ok is None:self.engine.stop()
        if k=='partial' and not self.testing and (self.guarded() or self.echoGuard):
            # Interim text can only stop, never authorize actions.
            called,tail=identity.addressed(value,self.nickname)
            urgent=stop_phrase(accent.repair(tail))
            independent=self.echoGuard and not self.guarded() and (called or not (getattr(self,'mixed_at_start',False) or duplex31.competing(self.speaker))) and len(talk.words(tail))>=3 and not self.speaker.similar(value)
            if urgent or independent or (called and self.requireName and not self.mic.profile.enabled and not self.echoGuard):
                self.speaker.interrupt()
                if independent and self.voice_ok is None:self.engine.stop()
                if urgent:
                    self.engine.stop()
                    self.bus.event.emit(('audio',token,'urgent',None))
        if k=='heard' and not self.testing and self.echoGuard and not stop_phrase(value) and self.speaker.similar(value):k='echo'
        if k=='heard' and not self.testing and self.echoGuard and not stop_phrase(accent.repair(value)):
            # A single syllable over the speaker is not a desktop request or approval.
            if len(talk.words(value))<=1 and not identity.addressed(value,self.nickname)[0]:k='echo'
        if k=='heard' and not self.testing and self.echoGuard and not self.guarded() and (getattr(self,'mixed_at_start',False) or duplex31.competing(self.speaker)):
            called,tail=identity.addressed(value,self.nickname)
            if not called and not stop_phrase(accent.repair(tail)) and norm(tail) not in ('关闭语音','关闭麦克风','结束聆听','停止聆听'):
                if duplex31.interrupted_stop(tail):
                    self.speaker.interrupt();self.engine.stop();k='urgent';value=None
                else:k='overlap_noise'
        if k in ('gap','heard','unrecognized','echo','mic_error','overlap_noise','urgent'):
            paused=getattr(self,'voice_paused',None)
            if paused:
                if k=='heard':
                    called,tail=identity.addressed(value,self.nickname)
                    if called or not self.requireName or stop_phrase(accent.repair(tail)):paused.stop()
                elif k in ('gap','mic_error'):paused.stop()
                paused.voice_hold=False;self.voice_paused=None
            self.echoGuard=False;self.mixed_at_start=False
            self.speaker.duck(False)
        self.bus.event.emit(('audio',token,k,value))
    def filterVoice(self,on):
        self.settings.setValue('owner',on)
        if self.mic:self.mic.profile.enabled=on
    def forgetVoice(self):
        if not self.mic:return
        self.abort()
        try:self.mic.profile.forget()
        except OSError:self.noteText('无法移除声音特征','请检查目录权限');return
        self.owner.setChecked(False);self.owner.setEnabled(False);self.filterVoice(False)
        self.noteText('个人声音特征已移除','重新开启语音后可接受不同人的指令')
    def train(self):
        import myvoice
        if not self.mic:return
        self.abort();self.enrollment=[];self.mic.enrolling=True;self.testing=True
        self.testBtn.setText('结束');self.toggleMic()
    def promptSample(self,hint='请在安静环境自然朗读，句末停顿'):
        import myvoice
        i=len(self.enrollment);self.testTimer.start(20000)
        self.noteText('录入声音 · '+str(i+1)+'/4',hint+'\n「'+myvoice.PHRASES[i]+'」\n仅在本机加密保存特征，不保留录音。')
    def sample(self,vec,txt):
        import myvoice,difflib
        if self.enrollment is None:return
        target=myvoice.PHRASES[len(self.enrollment)]
        if vec is None or difflib.SequenceMatcher(None,norm(txt),norm(target)).ratio()<.52:
            self.promptSample('没听清，请靠近麦克风再读一遍');return
        if self.enrollment and min(myvoice.dist(vec,a) for a in self.enrollment)>1.65:
            self.promptSample('声音差异较大，请本人重新读一遍');return
        self.enrollment.append(vec)
        if len(self.enrollment)<4:self.promptSample();return
        samples=self.enrollment;self.mute()
        try:self.mic.profile.save(samples)
        except Exception:self.noteText('声音特征保存失败','检查本机目录权限');return
        self.owner.setEnabled(True);self.owner.setChecked(True);self.filterVoice(True)
        self.noteText('已开启个人声音筛选','点「语音」开始。声音相近时仍可能误判，不用于身份认证。')
    def startTrial(self):
        if self.testing:self.endTest();return
        if not self.mic:return self.noteText('语音还在准备','稍后再试')
        if self.current or self.voice_ok is not None:return self.noteText('任务进行中','请等任务结束再测试')
        self.mute();self.testing=True;self.duplex_trial=True
        self.transcript='';self.trial_overlap=False;self.trial_reject=0
        self.testBtn.setText('结束');self.toggleMic()
    def testMic(self):
        if self.testing:self.endTest();return
        if not self.mic:self.noteText('语音还在准备','请稍后再点试音');return
        self.abort();self.testing=True;self.transcript='';self.testBtn.setText('结束')
        self.toggleMic()
    def endTest(self):
        if not self.testing:return
        if self.enrollment is not None:
            self.mute();self.noteText('录入已停止','没有更新已保存的声音特征');return
        result=self.transcript
        if self.duplex_trial:
            good=norm(result).endswith('改成明天') and self.trial_overlap
            info=('播报时' if self.trial_overlap else '未重叠')+' · '+(result or '没有听到目标短句')+f' · 拦截 {self.trial_reject} 次'
            self.mute()
            self.noteText('插话通过 · 未执行' if good else '插话未通过 · 未执行',info)
            return
        self.mute()
        self.noteText('试音成功 · 未执行操作' if result else '没有识别到人声',result or '检查麦克风选择、静音和距离后重试')
    def toggleMic(self):
        if not self.mic:
            self.mic_pending=not self.mic_pending;self.noteText('正在准备语音…','');return
        if self.mic.enabled:self.mute();self.noteText('语音已关闭','可继续使用文字指令');return
        import voice
        dev=voice.input_id(self.device)
        if dev<0:
            self.mute();self.noteText('找不到所选麦克风','请重新选择设备，或重启助手刷新设备列表');return
        self.listenState='正在连接';self.lastSound=time.monotonic()-1
        self.heardText.hide();self.transcript=''
        self.mic.start(dev);self.noteText('正在开启语音…',self.device or '系统默认麦克风')
        self.micBtn.setStyleSheet('QPushButton{background:#185c55;border-color:#58d3ae}');self.micBtn.setText('聆听')
    def mute(self):
        paused=getattr(self,'voice_paused',None)
        if paused:
            paused.stop();paused.voice_hold=False;self.voice_paused=None
        self.speaker.interrupt();self.outputLabel.clear()
        self.testTimer.stop();self.testBtn.setText('试音');self.testing=False;self.duplex_trial=False;self.speaker.duck(False)
        self.signal.setText('点左上角的圆球开启麦克风');self.signal.setStyleSheet('font-size:12px;color:#a9bdcf')
        self.heardText.hide();self.mic_pending=False
        if self.mic:self.mic.stop();self.mic.enrolling=False
        self.enrollment=None
        self.micBtn.setText('语音');self.micBtn.setStyleSheet('');self.vlevel=0
    def status(self,j,a,b):
        if getattr(j,'requires_memory128',False) and not getattr(j,'training_started',False):
            j.training_started=True
            log('tank training session started')
        if getattr(j,'stage',None) and not a.startswith('长任务'):a=f'{j.stage}/{j.total} · '+a
        self.bus.event.emit(('status',j,a,b))
    def done(self,j,s,ok):self.bus.event.emit(('done',j,s,ok))
    def mark(self,j,x,t):self.bus.event.emit(('mark',j,x,t))
    def error(self,s):log('desktop '+s)
    def confirm(self,j,s,by_voice=False):
        e=th.Event();a=[]
        self.bus.event.emit(('ask',j,s,e,a,by_voice))
        end=time.monotonic()+20
        while not e.wait(.03):
            j.check(False)
            if time.monotonic()>end:raise Halt('确认超时，操作已取消')
        if not a:raise Cancelled()
        j.wait(.09)
    def dispatch(self,v):
        t=v[0]
        if t=='health':
            self.healthLabel.setText('● Basalt' if v[1] else '按需启动')
            self.healthLabel.setStyleSheet('font-size:11px;color:'+('#71f1c8' if v[1] else '#a9bdd5'));return
        if t=='key':
            op=v[1]
            if op.startswith('failed:'):
                self.hoterrors.append({'voice':'Ctrl+Alt+空格','type':'Ctrl+Alt+J','marks':'Ctrl+Alt+M','stop':'F8'}[op[7:]])
                self.foot.setText('已占用：'+', '.join(self.hoterrors)+'　·　双击 Esc 停止');log('key conflict '+op);return
            {'type':self.openText,'voice':self.toggleMic,'stop':self.abort,'marks':lambda:self.start('显示编号')}[op]();return
        if t=='prepared':
            self.mic=v[1];self.mic.requireName=self.requireName;self.mic.nickname=self.nickname;self.mic.duplex=self.speaker;th.Thread(target=self.mic.warm,daemon=True).start();self.devices.blockSignals(True)

            self.mic.denoise=self.noise.isChecked()
            self.owner.setEnabled(bool(self.mic.profile.vectors) or self.mic.profile.error)
            self.owner.setChecked(self.settings.value('owner',False,type=bool))
            if self.mic.profile.error:self.noteText('声音特征不可读','请重新录入或在设置中移除')
            self.devices.setItemText(0,'系统默认 · '+next((name for i,name in v[2] if i==v[4]),'录音设备'))
            if not self.settings.contains('device') and v[3]:self.device=v[3]
            for i,name in v[2]:self.devices.addItem(name,name)
            if self.device and self.devices.findData(self.device)<0:self.devices.addItem('不可用 · '+self.device,self.device)
            self.devices.setCurrentIndex(max(0,self.devices.findData(self.device)));self.devices.blockSignals(False)
            if self.mic_pending:self.mic_pending=False;self.toggleMic()
            return
        if t=='problem':self.noteText('语音不可用',v[1]);return
        if t=='output':
            if v[1]==self.speaker.gen:
                self.outputLabel.setText(v[2])
                if '失败' in v[2]:self.noteText('无法播放所选音色','请在设置中检查音色和扬声器')
            return
        if t=='audio':
            _,token,k,val=v
            if not self.mic or self.mic.epoch!=token:return
            if k=='gap':
                self.listenState='等待下一句';self.heardText.hide()
                if not self.answer:self.noteText('音频短暂中断，已丢弃残句','等半秒再说一遍')
                return
            if k=='urgent':
                if self.current and self.current.cancel.is_set():
                    self.abort(False)
                return
            if k=='overlap_noise':
                self.listenState='声音混杂'
                self.heardText.setText('未执行 · 请先说「'+self.nickname+'」再接指令')
                self.heardText.show();self.fit();self.updateStatus()
                return
            if k=='sample':self.sample(*val);return
            if self.duplex_trial and self.testing and k in ('unrecognized','echo'):
                self.trial_reject+=1;return
            if k=='unrecognized':
                self.listenState='聆听中';self.heardText.hide()
                if self.current or self.answer:return
                self.noteText('声音不匹配，未执行','请靠近麦克风或在设置中关闭「优先听我」');return
            if k=='echo':
                self.listenState='聆听中';self.heardText.hide();return
            if k=='volume':
                self.vlevel=max(val,self.vlevel*.81)
                if val>.017:self.lastSound=time.monotonic()
                return
            if k=='listening':
                self.listenState='试音中' if self.testing else '聆听中'
                if self.enrollment is not None:self.promptSample();return
                if self.duplex_trial and self.testing:
                    self.testTimer.start(15000)
                    self.noteText('播报时请说「改成明天」','仅检测插话，不执行命令。')
                    self.speaker.speak('我正在整理这一周的工作安排。第一项是核对表格，第二项是准备会议资料，第三项是整理昨天的讨论记录。',self.natural.isChecked())
                    return
                if self.testing:self.testTimer.start(9000)
                self.noteText('试音中 · 9 秒' if self.testing else '正在聆听','说句话，识别结果会显示在这里。试音不会执行。' if self.testing else ('先说「'+self.nickname+'」，再接指令。' if self.wake.isChecked() else '直接说话，停顿半秒后我会处理。'))
                return
            if k=='partial':
                self.listenState='正在听'
                self.heardText.setText('正在听  ·  '+self.heardText.fontMetrics().elidedText(val,Qt.ElideLeft,277));self.heardText.show();self.fit();return
            if k=='decoding':self.listenState='识别中';return
            if k=='heard':
                self.listenState='聆听中';self.transcript=val
                if self.testing:self.endTest();return
            if k=='overlap':
                self.listenState='正在听';self.updateStatus();self.voice_target=self.target
                return
            if k=='speech':
                self.listenState='检测到人声'
                if self.guarded() and not self.testing:
                    self.updateStatus();self.voice_target=self.target
                    return
                self.outputLabel.clear()
                if self.testing:return
                self.heardText.hide()
                self.updateStatus();self.voice_target=self.target
                if self.voice_ok is not None:return
                self.current=None;self.cancelQuestion();self.noteText('正在听…','说出新指令，或说“停一下”')

            if k=='mic_error':self.mute();self.noteText('麦克风不可用，请在设置中切换',val)
            if k=='heard':
                self.updateStatus()
                self.heardText.setText('听到  ·  '+self.heardText.fontMetrics().elidedText(val,Qt.ElideRight,285));self.heardText.setVisible(bool(val))
                called,val=identity.addressed(val,self.nickname)
                if not called and self.requireName and not stop_phrase(accent.repair(val)) and norm(val) not in ('关闭语音','关闭麦克风','结束聆听','停止聆听'):
                    if self.current or self.answer:
                        self.heardText.setText('背景人声已忽略 · 任务继续');return
                    self.noteText('未听到名字，已忽略','请先说「'+self.nickname+'」，再接指令');return
                corrected=accent.repair(val)
                if called and self.nickname==identity.DEFAULT:self.heardText.setText('听到  ·  哆沐，'+self.heardText.fontMetrics().elidedText(corrected,Qt.ElideRight,212))
                if corrected!=val:
                    self.heardText.setText('听到 '+val[:12]+' → '+corrected[:16]);val=corrected
                if stop_phrase(val):self.abort(False)
                elif norm(val) in ('关闭语音','关闭麦克风','结束聆听','停止聆听'):self.abort()
                elif self.target!=self.voice_target and not self.independent(val) and not (getattr(self.engine.job,'research',False) and self.engine.agent and self.target==self.engine.agent.browser.h and re.match(r'^(?:不对)?(?:改成|换成|改为|继续)',norm(val))) and not re.fullmatch(r'(?:不对|等一下|停止|停一下|算了)?(?:改成|换成|改为)(?:只)?打开(?:资源管理器|记事本|摘录文件夹|演示网页|浏览器)',norm(val)):
                    self.abort(False);self.noteText('前台窗口已切换','请重新说一次指令')
                elif norm(val) in ('确认这一步','确认这一步操作'):
                    if self.answer and self.voice_ok is self.current and self.current.hwnd==self.target:self.approve()
                    else:self.abort(False);self.noteText('没有可用语音确认的操作','请重新下达指令')
                elif val:
                    self.noteText('识别完成 · 正在处理',val[:86])
                    self.start(val,'voice')
                elif self.voice_ok is not None:self.abort(False)
                else:self.noteText('没有听清','请再说一遍')
            return
        j=v[1]
        if j!=self.current or j.cancel.is_set():return
        if t=='tts_piece':
            if self.audioReply.isChecked() and self.mic and self.mic.enabled and not self.testing and j.source=='voice':
                self.speaker.append(j,v[2],v[3],self.natural.isChecked())
            elif v[3]:self.speaker.end(j)
            if v[2]:
                j.preview=getattr(j,'preview','')+v[2]
                self.noteText('正在回答',j.preview)
            return
        if t=='status':
            if getattr(j,'planned',False) and j.actions:
                self.trail.setText(' → '.join(j.actions[-2:])[:42]);self.trail.show()
            if getattr(j,'research',False):
                action={'打开独立搜索窗口':'观察','已改口 · 沿用当前页面':'改口','阅读网页':'打开结果','浏览页面':'翻页','整理资料并核对来源':'核对来源','正在写入新摘录':'写入','正在保存并核对':'保存'}.get(v[2])
                if v[2].startswith('搜索 · '):action='搜索'
                if action and (not self.traceLabels or self.traceLabels[-1]!=action):self.traceLabels.append(action)
                if self.traceLabels:
                    self.trail.setText('  →  '.join(self.traceLabels[-5:]));self.trail.show()
            self.noteText(v[2],v[3])
        if t=='ask':
            self.view('console');self.answer=(j,v[3],v[4]);self.approval.show()
            self.voice_ok=j if v[5] else None
            self.noteText('需要你的确认',v[2]+('  可说「确认这一步」' if v[5] else '')+'  ·  20 秒后取消')
        if t=='mark':
            self.clearMarks()
            if v[2]:
                self.overlays=[Overlay(scr,v[2]) for scr in QGuiApplication.screens()]
                self.markerTimer.start(int(v[3]*1000))
        if t=='done':
            self.cancelQuestion()
            if not v[3]:self.clearMarks()
            if not v[3] or len(v[2])>40 or self.message.text().startswith(('读屏','描述')):self.expand()
            label='完成' if v[3] else '未完成'
            if v[3] and getattr(j,'refs',None):
                label+='  ·  '+str(len(j.refs))+' 个来源'
                self.expand()
            import dshrelay
            if getattr(j,'dsh_reset',False):self.lastDshId=''
            receipt=dshrelay.receipt(j) if v[3] else ''
            if getattr(j,'shared_turn',False) and v[3]:label='DSH · '+('看屏分析' if j.dsh_kind=='visual' else '共享会话')
            if receipt:
                self.lastDshId=j.dsh_session_id
                if j.source=='voice' and (getattr(j,'shared_turn',False) or getattr(j,'note',None)):
                    receipt='已同步 · '+j.dsh_session_id[8:16] if not getattr(j,'note',None) else '取自 DSH · '+j.dsh_session_id[8:16]
                else:self.expand()
            if getattr(j,'local_reply',False) and v[3]:
                label='本机 · 已保存' if getattr(j,'note',None) else '本机回答'
                receipt='只读参考 · '+j.dsh_session_id[8:16] if j.dsh_session_id else '未引用网页'
                if getattr(j,'context_warning',None):receipt+=' · '+j.context_warning
            self.noteText(label+'   ·   %.2f 秒'%(time.monotonic()-j.t0),v[2]+('\n\n'+receipt if receipt else ''))
            if j.source=='voice' and not getattr(j,'streamed',False) and getattr(j,'audio_generation',self.speaker.gen)==self.speaker.gen:
                self.say(talk.reply(j,v[2],v[3]))
            self.current=None
    def quit(self):
        self.perfTimer.stop();self.perf.close();self.metrics.hide()
        if self.folded:
            self.settings.setValue('dotY',self.dotY);self.settings.setValue('side',self.side)
        self.settings.setValue('edgeMode',self.folded and not self.trayOnly)
        self.engine.lessons.cancel();self.shutdown.set();self.mute();self.engine.close();self.cancelQuestion();self.clearMarks()
        self.speaker.close();self.tray.hide();d.bridge.close()
        if 'screenocr' in sys.modules:sys.modules['screenocr'].close()
        if self.engine.agent:self.engine.agent.close()
        QApplication.quit()
    def closeEvent(self,e):self.quit();e.accept()
def main():
    kernel=C.windll.kernel32;kernel.CreateMutexW.restype=C.c_void_p
    mutex=kernel.CreateMutexW(None,False,'Local\\LocalPilotDesktopV1')
    if kernel.GetLastError()==183:
        h=d.gui.FindWindow(None,identity.WINDOW)
        if h:d.gui.ShowWindow(h,9);d.focus(h)
        return
    app=QApplication(sys.argv);app.setQuitOnLastWindowClosed(False)
    p=Pilot();p.show()
    if p.settings.value('edgeMode',False,type=bool):p.view('dot')
    p.setWindowIcon(glass.logo())
    if '--tank-training' in sys.argv:
        def train_on_request():
            if p.current is None and p.remember:p.start('持续训练坦克大战')
        QTimer.singleShot(1800,train_on_request)
    log(f'started V{VERSION}');app.exec()
if __name__=='__main__':
    try:main()
    except Exception as exc:
        try:log('startup '+type(exc).__name__)
        finally:C.windll.user32.MessageBoxW(None,'启动失败，请检查本地运行环境。\n'+str(exc)[:180],identity.PRODUCT,16)

