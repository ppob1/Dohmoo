"""Compact settings controls on a translucent surface."""
from PySide6.QtCore import Qt,QSize,QRectF,QPointF,QVariantAnimation,QEasingCurve
from PySide6.QtGui import QPainter,QPen,QColor
from PySide6.QtWidgets import QCheckBox,QComboBox,QSizePolicy
class Toggle(QCheckBox):
    def __init__(self,text):
        super().__init__(text)
        self.setFixedHeight(30);self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.phase=0.
        self.motion=QVariantAnimation(self);self.motion.setDuration(155)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self.animate)
        self.toggled.connect(self.slide)
    def animate(self,value):
        self.phase=value;self.update()
    def slide(self,on):
        self.motion.stop()
        if not self.isVisible():self.animate(float(on));return
        self.motion.setStartValue(self.phase);self.motion.setEndValue(float(on));self.motion.start()
    def sizeHint(self):return QSize(self.fontMetrics().horizontalAdvance(self.text())+52,30)
    def minimumSizeHint(self):return self.sizeHint()
    def hitButton(self,pos):return self.rect().contains(pos)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():p.setOpacity(.5)
        p.setPen(QColor('#f5f8ff'));p.drawText(self.rect(),Qt.AlignLeft|Qt.AlignVCenter,self.text())
        p.setPen(Qt.NoPen);x=self.width()-38
        p.setBrush(QColor(255,255,255,54));p.drawRoundedRect(QRectF(x,4,38,22),11,11)
        p.setBrush(QColor(49,207,142,round(244*self.phase)));p.drawRoundedRect(QRectF(x,4,38,22),11,11)
        p.setBrush(QColor(0,0,0,43));p.drawEllipse(QPointF(x+11+16*self.phase,16),9.3,9.4)
        p.setBrush(QColor('#ffffff'));p.drawEllipse(QPointF(x+11+16*self.phase,15),9,9)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush);p.setPen(QPen(QColor('#afdeff'),1.2));p.drawRoundedRect(QRectF(x+1,5,36,20),10,10)
        p.end()
class Picker(QComboBox):
    def __init__(self):
        super().__init__();self.setFixedHeight(33);self.setCursor(Qt.PointingHandCursor)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(2,8,26,58 if not self.underMouse() else 90))
        p.setPen(QPen(QColor(220,236,255,35 if not self.hasFocus() else 160),1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5),11,11)
        p.setPen(QColor('#f1f6ff'))
        p.drawText(self.rect().adjusted(10,0,-24,0),Qt.AlignLeft|Qt.AlignVCenter,self.fontMetrics().elidedText(self.currentText(),Qt.ElideRight,self.width()-34))
        x=self.width()-15
        p.setPen(QPen(QColor('#dceaf8'),1.5,Qt.SolidLine,Qt.RoundCap))
        for y,dy in ((14,-3),(19,3)):
            for dx in (-3.3,3.3):p.drawLine(QPointF(x+dx,y),QPointF(x,y+dy))
        p.end()

