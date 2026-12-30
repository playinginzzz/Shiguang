
from pathlib import Path
from gallery_view import cards,paint_card,tiles,paint_tile
from functools import lru_cache
from PySide6.QtCore import Qt, QPoint, QRect, QRectF, Signal, QMimeData, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPixmap, QPen, QLinearGradient, QDrag, QPainterPath
from PySide6.QtWidgets import QAbstractScrollArea, QApplication, QFrame, QTreeWidget, QPushButton

MIME='application/x-shiguang-selection'

def layout(ratios,width,target,columns):
    gap=6
    boxes=[]
    if columns:
        n=max(1,round(width/target))
        heights=[0]*n
        for ratio in ratios:
            j=heights.index(min(heights))
            x=round(j*(width+gap)/n)
            w=round((j+1)*(width+gap)/n)-gap-x
            h=max(1,round(w/ratio))
            boxes.append(QRect(x,heights[j],w,h))
            heights[j]+=h+gap
    else:
        y=0
        line=[]
        for i,r in enumerate(ratios):
            line.append(r)
            span=width-gap*(len(line)-1)
            if sum(line)*target*.69<span and i+1<len(ratios):continue
            h=span/sum(line)
            if i+1==len(ratios):h=min(h,target*.8)
            x=0
            for j,a in enumerate(line):
                end=round(sum(line[:j+1])*h)+j*gap
                boxes.append(QRect(x,y,max(1,end-x),max(1,round(h))))
                x=end+gap
            y+=round(h)+gap
            line=[]
    return boxes

@lru_cache(maxsize=96)
def pix(path):
    return QPixmap(str(path))

class Canvas(QAbstractScrollArea):
    changed=Signal()
    opened=Signal()
    zoomRequested=Signal(int)
    favoriteRequested=Signal(int)
    def __init__(self,cache):
        super().__init__()
        self.cache=cache
        self.setFrameShape(QFrame.NoFrame)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.rows=[]
        self.boxes=[]
        self.headings=[]
        self.group=False
        self.prior=False
        self.bands={}
        self.selected=set()
        self.anchor=self.hover=-1
        self.target=234
        self.columns=False
        self.cards=False
        self.tiles=False
        self.rangeStart=None
        self.start=None
        self.box=None
        self.fade=QVariantAnimation(self)
        self.fade.setDuration(145)
        self.fade.setStartValue(0.)
        self.fade.setEndValue(1.)
        self.fade.valueChanged.connect(lambda _:self.viewport().update())

    def count(self):return len(self.rows)
    def currentRow(self):
        if self.anchor in self.selected:return self.anchor
        return min(self.selected,default=-1)

    def setCurrentRow(self,i):
        if 0<=i<len(self.rows):
            self.anchor=i
            self.select({i})
            b=self.boxes[i]
            v=self.verticalScrollBar()
            if i==0:v.setValue(0)
            elif b.top()<v.value():v.setValue(b.top())
            elif b.bottom()>v.value()+self.height()-80:v.setValue(b.bottom()-self.height()+80)

    def select(self,selection):
        self.selected=selection
        self.changed.emit()
        self.viewport().update()

    def load(self,rows):
        current=self.rows[self.anchor]['id'] if 0<=self.anchor<len(self.rows) else None
        keep={self.rows[i]['id'] for i in self.selected}
        unchanged=self.prior==self.group and len(rows)==len(self.rows) and all(a['size']==b['size'] and a.get('taken','')[:7]==b.get('taken','')[:7] for a,b in zip(self.rows,rows))
        self.prior=self.group
        self.rows=rows
        self.anchor=next((i for i,r in enumerate(rows) if r['id']==current),-1)
        self.hover=-1
        self.rangeStart=None
        self.start=self.box=None
        if not unchanged:self.arrange()
        self.select({i for i,r in enumerate(rows) if r['id'] in keep})

    def reflow(self):
        old=self.offset()
        anchor=self.currentRow()
        if anchor<0 or not old<=self.boxes[anchor].center().y()<old+self.viewport().height():
            anchor=next((i for i,b in enumerate(self.boxes) if b.top()>=old),-1)
        delta=self.boxes[anchor].top()-old if anchor>=0 else 0
        self.arrange()
        if anchor>=0:self.verticalScrollBar().setValue(max(0,self.boxes[anchor].top()-delta))

    def wheelEvent(self,event):
        if event.modifiers() & Qt.ControlModifier:
            amount=event.angleDelta().y() or event.pixelDelta().y()
            if amount:self.zoomRequested.emit(18 if amount>0 else -18)
            event.accept()
        else:super().wheelEvent(event)

    def arrange(self):
        ratios=[]
        for r in self.rows:
            w,h=map(int,r['size'].split('×'))
            ratios.append(w/h)
        self.boxes=[]
        self.headings=[]
        start=y=0
        while start<len(self.rows):
            date=self.rows[start].get('taken','')[:7]
            end=start+1
            if self.group:
                while end<len(self.rows) and self.rows[end].get('taken','')[:7]==date:end+=1
                title=f'{date[:4]}年{date[5:].lstrip("0")}月' if len(date)==7 else '日期未知'
                self.headings.append((y,title,end-start))
                y+=42
            else:end=len(self.rows)
            width=max(100,self.viewport().width()-16)
            if self.tiles:boxes=tiles(end-start,width,self.target)
            elif self.cards:boxes=cards(end-start,width,self.target)
            else:boxes=layout(ratios[start:end],width,self.target,self.columns)
            self.boxes.extend(b.translated(0,y) for b in boxes)
            y+=max(b.bottom() for b in boxes)+21
            start=end
        self.bands={}
        for i,b in enumerate(self.boxes):
            for band in range(b.top()//256,b.bottom()//256+1):
                self.bands.setdefault(band,[]).append(i)
        bar=self.verticalScrollBar()
        bar.setPageStep(self.viewport().height())
        bar.setRange(0,max(0,max((b.bottom() for b in self.boxes),default=0)+98-self.viewport().height()))
        bar.setSingleStep(42)
        self.viewport().update()

    def nearby(self,rect):
        indices=set()
        for band in range(rect.top()//256,rect.bottom()//256+1):
            indices.update(self.bands.get(band,()))
        return indices

    def resizeEvent(self,e):
        super().resizeEvent(e)
        self.reflow()

    def scrollContentsBy(self,*_):
        self.hover=-1
        self.viewport().update()

    def frost(self,p):
        # Downsample only the pixels underneath the capsule, then interpolate.
        if not hasattr(self,'dock'):return
        area=self.dock.geometry().translated(-8,self.offset()-6)
        if area.width()<20:return
        low=QPixmap(area.width()//16,4)
        low.fill(self.viewport().palette().window().color())
        sample=QPainter(low)
        sample.scale(low.width()/area.width(),low.height()/area.height())
        sample.translate(-area.topLeft())
        for i in self.nearby(area):
            b,r=self.boxes[i],self.rows[i]
            if b.intersects(area):
                sample.drawPixmap(b,pix(self.cache/(r['h']+'.jpg')))
        sample.end()
        p.save()
        clip=QPainterPath()
        clip.addRoundedRect(QRectF(area),23,23)
        p.setClipPath(clip)
        p.drawPixmap(area,low)
        p.restore()

    def offset(self):
        return self.verticalScrollBar().value()

    def paintEvent(self,event):
        p=QPainter(self.viewport())
        p.setRenderHints(QPainter.SmoothPixmapTransform|QPainter.Antialiasing)
        p.translate(8,6-self.offset())
        visible=event.rect().translated(-8,self.offset()-6)
        p.save()
        font=p.font()
        font.setPixelSize(17)
        font.setBold(True)
        p.setFont(font)
        p.setPen(self.palette().windowText().color())
        for y,title,n in self.headings:
            if visible.top()-40<=y<=visible.bottom():
                p.drawText(0,y+25,title)
                p.save()
                x=p.fontMetrics().horizontalAdvance(title)
                small=p.font()
                small.setPixelSize(12)
                small.setBold(False)
                p.setFont(small)
                p.setPen(QColor('#9595a2'))
                p.drawText(x+12,y+24,f'{n} 张')
                p.restore()
        p.restore()
        for i in self.nearby(visible.adjusted(-3,-3,3,3)):
            b=self.boxes[i]
            if not visible.intersects(b.adjusted(-3,-3,3,3)):continue
            r=self.rows[i]
            p.save()
            clip=QPainterPath()
            radius=6 if self.tiles else 10
            clip.addRoundedRect(QRectF(b),radius,radius)
            p.setClipPath(clip)
            image=pix(self.cache/(r['h']+'.jpg'))
            if self.tiles:paint_tile(p,b,image)
            elif self.cards:paint_card(p,b,r,image,self.palette().window().color().lightness()<128)
            else:p.drawPixmap(b,image)
            if self.cards and i==self.hover and i not in self.selected:
                p.save()
                p.setOpacity(self.fade.currentValue() or .05)
                p.setBrush(QColor(0,0,0,95))
                p.setPen(QPen(Qt.white,2))
                p.drawEllipse(QRect(b.right()-34,b.top()+9,25,25))
                p.restore()
            if r.get('fav') or i==self.hover:
                p.save()
                p.setPen(Qt.NoPen)
                p.setBrush(QColor('#ef4566') if r.get('fav') else QColor(20,19,29,138))
                badge=QRect(b.left()+9,b.top()+9,25,25)
                p.drawEllipse(badge)
                from controls import icon
                icon('heart',tint='#ffffff').paint(p,badge.adjusted(5,5,-5,-5))
                p.restore()
            if i==self.hover and not self.cards:
                p.save()
                p.setOpacity(self.fade.currentValue() or .05)
                gradient=QLinearGradient(0,b.bottom()-48,0,b.bottom())
                gradient.setColorAt(0,QColor(0,0,0,0))
                gradient.setColorAt(1,QColor(0,0,0,185))
                p.fillRect(b,gradient)
                p.setPen(Qt.white)
                p.drawText(b.adjusted(10,0,-8,-8),Qt.AlignBottom,p.fontMetrics().elidedText(Path(r['path']).name,Qt.ElideMiddle,b.width()-20))
                if i not in self.selected:
                    c=QRect(b.right()-34,b.top()+9,25,25)
                    p.setBrush(QColor(0,0,0,90))
                    p.setPen(QPen(Qt.white,2))
                    p.drawEllipse(c)
                p.restore()
            p.restore()
            if i in self.selected:
                p.save()
                p.setPen(QPen(QColor('#7560e4'),2))
                p.drawRoundedRect(b.adjusted(1,1,-1,-1),radius,radius)
                c=QRect(b.right()-34,b.top()+9,25,25)
                p.setBrush(QColor('#705ade'))
                p.setPen(QPen(Qt.white,2))
                p.drawEllipse(c)
                p.drawLine(c.left()+6,c.top()+12,c.left()+11,c.top()+17)
                p.drawLine(c.left()+11,c.top()+17,c.left()+19,c.top()+8)
                p.restore()
        self.frost(p)
        if self.box:
            p.setBrush(QColor(115,93,221,48))
            p.setPen(QColor('#7664e8'))
            p.drawRect(self.box)
        p.end()

    def point(self,e):
        return e.position().toPoint()+QPoint(-8,self.offset()-6)

    def hit(self,pt):
        return next((i for i in self.bands.get(pt.y()//256,()) if self.boxes[i].contains(pt)),-1)

    def mousePressEvent(self,e):
        if e.button()!=Qt.LeftButton:return
        self.start=self.point(e)
        self.rangeStart=None
        self.down=i=self.hit(self.start)
        if i>=0 and (self.hover==i or self.rows[i].get('fav')) and QRect(self.boxes[i].left()+9,self.boxes[i].top()+9,25,25).contains(self.start):
            self.start=None
            self.favoriteRequested.emit(i)
            return
        self.base=self.selected.copy() if e.modifiers()&Qt.ControlModifier else set()
        self.single=False
        if i<0:self.select(self.base)
        elif e.modifiers()&Qt.ShiftModifier and self.anchor>=0:
            self.select(set(range(min(i,self.anchor),max(i,self.anchor)+1)))
        else:
            self.anchor=i
            b=self.boxes[i]
            if e.modifiers()&Qt.ControlModifier or (self.start.x()>b.right()-36 and self.start.y()<b.top()+36):
                self.select(self.selected^{i})
            elif i in self.selected:self.single=True
            else:self.select({i})

    def mouseMoveEvent(self,e):
        pt=self.point(e)
        if self.start is not None and e.buttons()&Qt.LeftButton:
            if self.down<0:
                self.box=QRect(self.start,pt).normalized()
                self.select(self.base|{i for i in self.nearby(self.box) if self.boxes[i].intersects(self.box)})
            elif self.selected and (pt-self.start).manhattanLength()>QApplication.startDragDistance():
                self.start=None
                drag=QDrag(self)
                m=QMimeData()
                m.setData(MIME,b'1')
                drag.setMimeData(m)
                drag.setPixmap(pix(self.cache/(self.rows[min(self.selected)]['h']+'.jpg')).scaledToWidth(94))
                drag.exec(Qt.CopyAction)
            return
        i=self.hit(pt)
        if self.hover!=i:
            self.hover=i
            self.fade.stop()
            self.fade.start()
            self.viewport().update()

    def leaveEvent(self,e):
        self.hover=-1
        self.viewport().update()

    def mouseReleaseEvent(self,e):
        if self.start is not None and self.single:self.select({self.down})
        self.start=self.box=None
        self.viewport().update()

    def mouseDoubleClickEvent(self,e):
        self.start=None
        if e.button()==Qt.LeftButton and self.hit(self.point(e))>=0:self.opened.emit()

    def keyPressEvent(self,e):
        k=e.key()
        if k==Qt.Key_A and e.modifiers()&Qt.ControlModifier:self.select(set(range(self.count())))
        elif k in (Qt.Key_Left,Qt.Key_Right):
            target=max(0,min(self.count()-1,self.currentRow()+(1 if k==Qt.Key_Right else -1)))
            if e.modifiers() & Qt.ShiftModifier:
                if self.rangeStart is None:self.rangeStart=max(0,self.currentRow())
                self.setCurrentRow(target)
                self.select(set(range(min(target,self.rangeStart),max(target,self.rangeStart)+1)))
            else:
                self.rangeStart=None
                self.setCurrentRow(target)
        elif k in (Qt.Key_Return,Qt.Key_Enter) and self.currentRow()>=0:self.opened.emit()
        elif k in (Qt.Key_Home,Qt.Key_End):self.setCurrentRow(0 if k==Qt.Key_Home else self.count()-1)
        elif k in (Qt.Key_Up,Qt.Key_Down) and self.rows:
            current=self.currentRow()
            if current<0:self.setCurrentRow(0)
            else:
                b=self.boxes[current]
                down=k==Qt.Key_Down
                candidates=[i for i,r in enumerate(self.boxes) if (r.top()>b.bottom() if down else r.bottom()<b.top())]
                def distance(i):
                    r=self.boxes[i]
                    gap=r.top()-b.bottom() if down else b.top()-r.bottom()
                    return gap+abs(r.center().x()-b.center().x())
                if candidates:self.setCurrentRow(min(candidates,key=distance))
        elif k==Qt.Key_Escape:self.select(set())
        else:super().keyPressEvent(e)

class DropTree(QTreeWidget):
    dropped=Signal(str)
    def dragEnterEvent(self,e):
        if isinstance(e.source(),Canvas):e.acceptProposedAction()
        else:e.ignore()
    def dragMoveEvent(self,e):
        node=self.itemAt(e.position().toPoint())
        if node and node.data(0,Qt.UserRole) and isinstance(e.source(),Canvas):
            self.drop_target=node.data(0,Qt.UserRole)
            self.viewport().update()
            e.acceptProposedAction()
        else:
            self.drop_target=None
            self.viewport().update()
            e.ignore()
    def dragLeaveEvent(self,e):
        self.drop_target=None
        self.viewport().update()
        super().dragLeaveEvent(e)
    def dropEvent(self,e):
        self.drop_target=None
        self.viewport().update()
        node=self.itemAt(e.position().toPoint())
        if node and node.data(0,Qt.UserRole) and isinstance(e.source(),Canvas):
            e.acceptProposedAction()
            self.dropped.emit(node.data(0,Qt.UserRole))

class Tag(QPushButton):
    def dragEnterEvent(self,e):
        if isinstance(e.source(),Canvas):
            self.setDown(True)
            e.acceptProposedAction()
    def dragLeaveEvent(self,e):self.setDown(False)
    def dropEvent(self,e):
        self.setDown(False)
        if isinstance(e.source(),Canvas):
            e.acceptProposedAction()
            self.parentWidget().window().tag(self.text())
