"""Gallery widgets. Only display data and emit user actions."""
from datetime import date
from controls import icon
from pathlib import Path
from PySide6.QtCore import Qt,QRect
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget,QHBoxLayout,QVBoxLayout,QFrame,QLabel

class Overview(QLabel):
    """Single-line gallery summary. Leaves vertical space for the photos."""
    def __init__(self):
        super().__init__(objectName='muted')
        self.setWordWrap(False)
        self.setMinimumWidth(0)
        from PySide6.QtWidgets import QSizePolicy
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.full=''

    def update_counts(self,rows,tags):
        months=sorted({r['taken'][:7] for r in rows if not r['trash'] and len(r['taken'])>=7})
        span=' – '.join(dict.fromkeys((months[0],months[-1]))) if months else ''
        self.full=f"{span}    ·    {len(months)} 个月    ·    {len(tags)} 个标签" if span else ''
        self.setToolTip(self.full)
        self.elide()

    def elide(self):
        self.setText(self.fontMetrics().elidedText(self.full,Qt.ElideRight,max(0,self.width())))
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.elide()


def tiles(count,width,target):
    gap=5
    columns=max(1,round((width+gap)/(target+gap)))
    stride=(width+gap)/columns
    return [QRect(round(i%columns*stride),round(i//columns*stride),
                  round((i%columns+1)*stride)-round(i%columns*stride)-gap,round(stride)-gap)
            for i in range(count)]

def paint_tile(p,box,image):
    if image.isNull():
        p.fillRect(box,QColor(137,132,160,36))
        p.drawText(box,Qt.AlignCenter,'预览不可用')
        return
    span=min(image.width(),image.height())
    source=QRect(0,0,span,span)
    source.moveCenter(image.rect().center())
    p.drawPixmap(box,image,source)

def cards(count,width,target):
    gap=15
    columns=max(1,round((width+gap)/(target+gap)))
    stride=(width+gap)/columns
    height=round((stride-gap)*.74)+79
    return [QRect(round(i%columns*stride),i//columns*(height+gap),
                  round((i%columns+1)*stride)-round(i%columns*stride)-gap,height)
            for i in range(count)]

def paint_card(p,b,r,image,dark):
    p.fillRect(b,QColor('#28283a' if dark else '#ffffff'))
    photo=b.adjusted(0,0,0,-79)
    if image.isNull():
        p.fillRect(photo,QColor('#444459' if dark else '#efedf6'))
        p.drawText(photo,Qt.AlignCenter,'暂无预览')
    else:
        scale=max(photo.width()/image.width(),photo.height()/image.height())
        source=QRect(0,0,round(photo.width()/scale),round(photo.height()/scale))
        source.moveCenter(image.rect().center())
        p.drawPixmap(photo,image,source)
    path=Path(r['path'])
    w,h=map(int,r['size'].split('×'))
    shape='横向' if w>h else '纵向' if h>w else '方形'
    font=p.font()
    category=r.get('album') or r.get('cat') or '、'.join(r.get('legacy',())) or r.get('suggest') or '未分类'
    stage={'待确认':'待确认','新分类':'待确认','已整理':'已移动' if r.get('moved') else '已整理','已复制':'已复制','重复':'重复 · 原图保留',
           '未识别':'未识别','已识别':'已识别','异常':'识别异常'}.get(r.get('state'))
    if stage:category=stage+(' · '+category if category!='未分类' else '')
    for y,title,size,ink in [(56,path.name,13,'#efecff' if dark else '#292741'),
            (35,f"{r.get('taken','')} · {shape} · {path.suffix[1:].upper()}",12,'#aaa6c1' if dark else '#817e96'),
            (14,'◆  '+category,11,'#b9acff' if dark else '#7262d8')]:
        font.setPixelSize(size)
        font.setBold(y==56)
        p.setFont(font)
        p.setPen(QColor(ink))
        p.drawText(b.left()+12,b.bottom()-y,p.fontMetrics().elidedText(title,Qt.ElideRight,b.width()-24))
