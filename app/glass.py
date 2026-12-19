"""Translucent Qt glass, clipped highlights and short-lived ripples. No screen capture."""
import math,time
from meniscus import Surface
from PySide6.QtCore import Qt,QRectF,QPointF,QPoint,QTimer,QEvent
from PySide6.QtGui import QPixmap,QIcon,QColor,QPainter,QBrush,QPen,QLinearGradient,QRadialGradient,QPainterPath,QRegion
from PySide6.QtWidgets import QWidget,QPushButton
CSS="""
QWidget {font:13px 'Microsoft YaHei UI';color:#f6f8ff;background:transparent}
QLabel {border:none}
QPushButton {background:rgba(255,255,255,28);border:1px solid rgba(255,255,255,29);border-radius:12px;padding:6px 10px}
QPushButton:hover {background:rgba(255,255,255,53)}
QPushButton:pressed {background:rgba(120,183,255,88)}
QPushButton#top {border:0;background:transparent;border-radius:14px;padding:0}
QPushButton#top:hover {background:rgba(255,255,255,35)}
QPushButton#stop {color:#ffdfde;border-color:rgba(255,155,161,45);background:rgba(254,112,135,35)}
QPushButton#stop:hover {background:rgba(254,112,135,85)}
QLineEdit,QComboBox {background:rgba(10,18,40,75);border:1px solid rgba(255,255,255,32);border-radius:12px;padding:7px 10px;selection-background-color:#5b76bb}
QLineEdit:focus {border-color:rgba(158,231,255,175)}
QComboBox QAbstractItemView {background:#31364c;color:white;selection-background-color:#416795}
QCheckBox {spacing:7px;padding:2px 0}
QCheckBox::indicator{width:28px;height:17px}
QMenu,QToolTip {background:#272c40;color:#f6f8ff;border:1px solid #505570;padding:5px}
QMenu::item{border-radius:7px;padding:7px 14px} QMenu::item:selected{background:#426394}
QMenu::separator{height:1px;background:#545871;margin:4px}
QScrollArea,QScrollArea>QWidget>QWidget{background:transparent;border:none}
QScrollBar:vertical{background:transparent;width:5px}
QScrollBar::handle:vertical{background:rgba(255,255,255,70);min-height:18px;border-radius:2px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}
QFrame#group{border:1px solid rgba(255,255,255,27);background:rgba(255,255,255,13);border-radius:16px}
"""
def blur(widget):
    # Windows ACCENT_BLURBEHIND tints the full HWND, including transparent corners.
    # Our translucent Qt backing store is the only backdrop in all four modes.
    return False
def orb(p,rect,t=0,active=False):
    p.save();p.setRenderHint(QPainter.Antialiasing);p.translate(rect.left(),rect.top());p.scale(rect.width()/40,rect.height()/40)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(12,18,45,160));p.drawEllipse(QRectF(.5,1,39,39))
    body=QPainterPath();body.addEllipse(QRectF(1,1,38,38));p.setClipPath(body)
    g=QLinearGradient(7,1,28,40)
    for f,c in [(0,'#cffaff'),(.25,'#5adeff'),(.55,'#5475ff'),(.8,'#a29aff'),(1,'#f8ddff')]:g.setColorAt(f,QColor(c))
    p.fillPath(body,g)
    for i,(x,y,c) in enumerate([(6,26,'#75fff3'),(30,8,'#be99ff'),(28,30,'#ffa9eb'),(19,19,'#283ed9')]):
        r=QRadialGradient(x+4*math.sin(t+i),y+5*math.cos(t-i),19)
        color=QColor(c);r.setColorAt(0,color);color.setAlpha(0);r.setColorAt(1,color);p.fillPath(body,r)
    p.setClipping(False);p.setPen(QPen(QColor(240,248,255,188),1));p.setBrush(Qt.NoBrush);p.drawEllipse(QRectF(1,1,38,38))
    p.setPen(QPen(QColor(255,255,255,227),2.4,Qt.SolidLine,Qt.RoundCap))
    for k,h in enumerate([4,10,16,9,5]):
        x=11+4.5*k;h=h*(1+.3*math.sin(4*t+k) if active else 1)
        p.drawLine(QPointF(x,20-h/2),QPointF(x,20+h/2))
    p.restore()
def logo(active=False):
    im=QPixmap(96,96);im.fill(Qt.transparent);p=QPainter(im);orb(p,QRectF(0,0,96,96))
    if active:
        p.setPen(QPen(QColor('#161c2b'),4));p.setBrush(QColor('#57ffb4'));p.drawEllipse(QPointF(75,75),17,17)
    p.end();return QIcon(im)

BASE_ALPHA=178
def _radius(mode,w,h):
    return min(27 if mode=='bar' else 24,(w-2)/2,(h-2)/2)
def _outline(w,h,r,inset=1.0):
    box=QRectF(inset,inset,w-inset*2,h-inset*2)
    path=QPainterPath();k=max(0,r-inset+1)
    path.addRoundedRect(box,k,k)
    return path
def _tint(x,y,r,rgb,alpha):
    g=QRadialGradient(x,y,r)
    g.setColorAt(0,QColor(*rgb,alpha));g.setColorAt(.5,QColor(*rgb,round(alpha*.38)))
    g.setColorAt(1,QColor(*rgb,0))
    return g
def _paint_glass(w,h,r,dpr):
    # The backing image has constant coverage inside the glass. SourceAtop
    # varies hue/luminance without stacking alpha from every highlight.
    pm=QPixmap(math.ceil(w*dpr),math.ceil(h*dpr));pm.setDevicePixelRatio(dpr);pm.fill(Qt.transparent)
    p=QPainter(pm)
    try:
        p.setRenderHint(QPainter.Antialiasing)
        shape=_outline(w,h,r)
        base=QLinearGradient(0,0,w*.31,h)
        for pos,color in ((0,(28,39,62)),(.36,(19,27,48)),(.8,(16,21,39)),(1,(22,29,46))):
            base.setColorAt(pos,QColor(*color,BASE_ALPHA))
        p.fillPath(shape,base)
        p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
        for x,y,rad,color,a in ((25,-16,162,(93,199,246),61),(w*.82,-34,173,(167,157,255),47),(w+15,h+14,140,(110,177,244),46)):
            p.fillRect(QRectF(0,0,w,h),_tint(x,y,rad,color,a))
        # A thin cap and an opposing inner shadow convey depth on light desktops.
        g=QLinearGradient(0,0,0,min(68,h))
        g.setColorAt(0,QColor(248,252,255,53));g.setColorAt(.17,QColor(245,251,255,8))
        g.setColorAt(.62,QColor(211,241,255,0));g.setColorAt(1,QColor(224,242,255,0))
        p.fillPath(shape,g)
        p.setBrush(Qt.NoBrush)
        for inset,width,shade in ((2.8,3.4,(5,10,25,44)),(4.5,2,(9,17,38,20))):
            p.setPen(QPen(QColor(*shade),width));p.drawPath(_outline(w,h,r,inset))
        # Silver bevel, stronger at opposing corners.
        rim=QLinearGradient(0,0,w,h)
        for f,a in ((0,230),(.17,136),(.38,45),(.55,60),(.76,119),(.86,54),(1,201)):
            rim.setColorAt(f,QColor(227,244,255,a))
        p.setPen(QPen(rim,2.2));p.drawPath(shape)
        line=QLinearGradient(0,0,0,h)
        for f,a in ((0,133),(.21,29),(.48,5),(.87,16),(1,81)):line.setColorAt(f,QColor(237,249,255,a))
        p.setPen(QPen(line,.75));p.drawPath(_outline(w,h,r,2.3))
    finally:p.end()
    return pm
class Shell(QWidget):
    def __init__(self,host):
        super().__init__();self.host=host
        self._plate=None;self._key=None
        self._fluid=None;self._drag=0;self._target=None;self._center=None;self._last=0
        self._clock=QTimer(self);self._clock.setTimerType(Qt.PreciseTimer)
        self._clock.setInterval(16);self._clock.timeout.connect(self._step)
        # Hover events propagate from buttons, text and scroll-area children.
        # Never grab, filter out, or redirect a mouse button / drag event.
        self.setAttribute(Qt.WA_Hover,True);self.setMouseTracking(True)
    def event(self,e):
        if e.type()==QEvent.HoverMove and not self.host.folded and self.isVisible():
            self._follow(e.position())
        return super().event(e)
    def hideEvent(self,e):
        self._clear();super().hideEvent(e)
    def _clear(self):
        self._clock.stop();self._fluid=None;self._drag=0;self._center=self._target=None
    def _follow(self,pos):
        if self._target is not None and (self._target-pos).manhattanLength()<1:return
        now=time.monotonic()
        self._last=now;self._target=QPointF(pos)
        if self._center is None:self._center=QPointF(pos)
        if not self._clock.isActive():self._clock.start()
    def tug(self,pos,delta):
        if self.host.folded:return
        self._drag=min(1,delta.manhattanLength()/18)
        self._target=None
        self._follow(QPointF(pos)-QPointF(delta)*.6)
    def _step(self):
        now=time.monotonic()
        if self.host.folded or not self.isVisible() or now-self._last>.84:
            self._clear();self.update();return
        if self._fluid is None or self._fluid.size!=(self.width(),self.height()):
            self._fluid=Surface(self.width(),self.height())
        self._center+=(self._target-self._center)*.36
        self._fluid.update(self._center.x(),self._center.y(),self._drag)
        self._drag*=.45
        self.update()
    def _liquid(self,p,path):
        if not self._fluid:return
        p.save()
        try:
            p.setClipPath(path);p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            pt=self._center
            fade=max(0.,1-min(1.,(time.monotonic()-self._last)/.83)**3)**2
            p.setOpacity(fade);p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QRectF(self.rect()),self._fluid.image)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(_tint(pt.x(),pt.y(),74,(230,252,255),196),2.55))
            p.drawPath(path)
        finally:p.restore()
    def paintEvent(self,e):
        p=QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            if self.host.folded:
                self._clear()
                orb(p,QRectF(self.rect()).adjusted(1,1,-1,-1),time.monotonic() if self.host.live else 0,self.host.live)
                if self.host.live:
                    p.setBrush(QColor('#66ffc8'));p.setPen(QPen(QColor('#162039'),1.5))
                    p.drawEllipse(QPointF(10 if self.host.side=='right' else self.width()-10,10),4,4)
                return
            w,h=self.width(),self.height();r=_radius(self.host.modeUI,w,h)
            key=w,h,r,self.devicePixelRatioF()
            if key!=self._key:
                self._plate=_paint_glass(*key);self._key=key
            p.drawPixmap(0,0,self._plate)
            if self._center is not None:self._liquid(p,_outline(w,h,r))
        finally:p.end()
def mask(window):
    # Docked-dot clipping is owned by Pilot.snap().
    if window.folded:return
    w,h=window.width(),window.height()
    path=_outline(w,h,_radius(window.modeUI,w,h),0.)
    window.setMask(QRegion(path.toFillPolygon().toPolygon()))
