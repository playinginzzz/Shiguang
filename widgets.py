from PySide6.QtWidgets import QPushButton,QLabel,QHBoxLayout,QComboBox,QCheckBox
from PySide6.QtGui import QColor,QPainter,QPen
from PySide6.QtCore import Qt,QSize,QRectF,QPointF

def button(title,func,kind=''):
    b=QPushButton(title)
    symbol={'明暗':'moon','详情':'info','AI 搜索':'star','收藏':'heart','专注':'focus','任务中心':'list',
            '整理记录':'clock','模型管理':'cube','设置':'sliders','瀑布流':'masonry'}.get(title)
    if symbol:
        b.setProperty('symbol',symbol)
        b.setAccessibleName(title)
        b.setToolTip(title)
        if title in ('明暗','详情','收藏','专注','瀑布流'):
            b.setText('')
            b.setFixedWidth(36)
    b.setObjectName(kind)
    b.clicked.connect(lambda checked=False:func())
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoDefault(False)
    return b

def tool(title,symbol,fn,dark=False,kind='tool'):
    from controls import icon
    b=button('',fn,kind)
    b.setProperty('symbol',symbol)
    b.setIcon(icon(symbol,dark))
    b.setFixedSize(32,32)
    b.setToolTip(title)
    b.setAccessibleName(title)
    return b

def label(s,kind=''):
    w=QLabel(str(s))
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(True)
    w.setObjectName(kind)
    return w

def row(layout,*items):
    h=QHBoxLayout()
    h.setSpacing(6)
    for w in items:
        if w is None:h.addStretch()
        else:h.addWidget(w)
    layout.addLayout(h)


class Choice(QComboBox):
    """A visible disclosure indicator even with the Windows high-DPI stylesheet."""
    def paintEvent(self,event):
        super().paintEvent(event)
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(self.palette().buttonText().color(),1.45,Qt.SolidLine,Qt.RoundCap))
        c=QPointF(self.width()-14,self.height()/2-1)
        p.drawLine(c+QPointF(-3.4,-1),c+QPointF(0,2.2))
        p.drawLine(c+QPointF(0,2.2),c+QPointF(3.4,-1))
        p.end()


class Switch(QCheckBox):
    """Native checkbox semantics and keyboard handling, with an explicit thumb position."""
    def __init__(self,title):
        super().__init__(title)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(30)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text())+52,32)

    def hitButton(self,pos):
        return self.rect().contains(pos) and pos.x()<=self.sizeHint().width()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():p.setOpacity(.55)
        color=QColor('#7965e9') if self.isChecked() else QColor(141,141,156,145)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        track=QRectF(3,self.height()/2-10,34,20)
        p.drawRoundedRect(track,10,10)
        p.setBrush(QColor('white'))
        p.drawEllipse(QPointF(27 if self.isChecked() else 13,self.height()/2),8,8)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor('#9480ed'),1))
            p.drawRoundedRect(track.adjusted(-2,-2,2,2),12,12)
        p.setPen(self.palette().windowText().color())
        p.drawText(self.rect().adjusted(46,0,0,0),Qt.AlignLeft|Qt.AlignVCenter,self.text())
        p.end()
