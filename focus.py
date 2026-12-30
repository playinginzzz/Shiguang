
"""Zoomable focus view. Decode only the current photo, never preload originals."""
from pathlib import Path
from PySide6.QtCore import Qt,QPointF,QRectF,QSize
from PySide6.QtGui import QPainter,QImageReader,QShortcut,QColor,QIcon
from PySide6.QtWidgets import QWidget,QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QListWidget,QListWidgetItem,QListView
from canvas import pix
from PySide6.QtWidgets import QLineEdit,QFrame,QScrollArea,QApplication
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl

class Zoom(QWidget):
    def __init__(self,caption):
        super().__init__()
        self.caption=caption
        self.drag=None
        self.image=None
        self.factor=1
        self.shift=QPointF()
        self.setMinimumSize(120,100)

    def showfile(self,file):
        reader=QImageReader(str(file))
        reader.setAutoTransform(True)
        source=reader.size()
        self.reduced=source.width()*source.height()>32000000
        if self.reduced:
            reader.setScaledSize(source.scaled(QSize(5600,5600),Qt.KeepAspectRatio))
        self.image=reader.read()
        self.fit()

    def fit(self):
        self.factor=1
        self.shift=QPointF()
        self.update()

    def scale(self):
        return min(self.width()/max(1,self.image.width()), self.height()/max(1,self.image.height()),1)

    def adjust(self,factor,at=None):
        at=at if at is not None else QPointF(self.rect().center())
        point=at-QPointF(self.rect().center())
        target=max(1,min(max(12,1/self.scale()),factor))
        self.shift=point+(self.shift-point)*(target/self.factor)
        self.factor=target
        self.update()

    def native(self):
        self.adjust(1/self.scale())

    def paintEvent(self,e):
        p=QPainter(self)
        p.fillRect(self.rect(),self.palette().window().color())
        if self.image is None or self.image.isNull():
            p.setPen(self.palette().windowText().color())
            p.drawText(self.rect(),Qt.AlignCenter,'原图不可用')
            self.caption.setText('')
            return
        s=self.scale()*self.factor
        w,h=self.image.width()*s,self.image.height()*s
        dx,dy=max(0,(w-self.width())/2),max(0,(h-self.height())/2)
        self.shift=QPointF(max(-dx,min(dx,self.shift.x())),max(-dy,min(dy,self.shift.y())))
        box=QRectF((self.width()-w)/2,(self.height()-h)/2,w,h).translated(self.shift)
        p.setRenderHint(QPainter.SmoothPixmapTransform,True)
        p.drawImage(box,self.image)
        self.caption.setText(('缩略预览  ' if self.reduced else '')+f'{s:.0%}')
        p.end()

    def wheelEvent(self,e):
        self.adjust(self.factor*1.2**(e.angleDelta().y()/120),e.position())
        e.accept()

    def mouseDoubleClickEvent(self,e):
        if self.factor>1:self.fit()
        else:self.adjust(max(2,1/self.scale()),e.position())

    def mousePressEvent(self,e):
        self.drag=e.position()
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self,e):
        if self.drag is not None:
            self.shift+=e.position()-self.drag
            self.drag=e.position()
            self.update()

    def mouseReleaseEvent(self,e):
        self.drag=None
        self.unsetCursor()


from controls import icon
from widgets import label,button,tool
from details_ui import InfoPanel,save_edits

class Focus(QDialog):
    def __init__(self,window,details=False):
        super().__init__(window,Qt.Dialog|Qt.FramelessWindowHint)
        self.setObjectName('focusview')
        self.window=window
        self.setWindowTitle('拾光 · 照片查看器')
        self.rows=window.grid.rows.copy()
        self.cache=window.grid.cache
        self.index=max(0,window.grid.currentRow())
        self.tagID=None
        self.scanning=None
        self.dark=window.cfg['dark']
        root=QVBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        root.setSpacing(0)
        bar=QFrame(objectName='viewerHeader')
        top=QHBoxLayout(bar)
        top.setContentsMargins(14,9,14,9)
        top.setSpacing(5)
        root.addWidget(bar)
        def action(title,symbol,fn):
            b=tool(title,symbol,fn,self.dark)
            b.setFocusPolicy(Qt.NoFocus)
            top.addWidget(b)
            return b
        action('返回图库   Esc','back',self.reject)
        self.title=label('','strong')
        self.title.setWordWrap(False)
        self.title.setMinimumWidth(0)
        top.addWidget(self.title,1)
        self.counter=label('','muted')
        self.counter.setWordWrap(False)
        top.addWidget(self.counter)
        top.addSpacing(14)
        percent=label('','muted')
        percent.setAlignment(Qt.AlignCenter)
        percent.setWordWrap(False)
        percent.setMinimumWidth(54)
        self.view=Zoom(percent)
        action('缩小   −','minus',lambda:self.view.adjust(self.view.factor/1.25))
        top.addWidget(percent)
        action('放大   +','add',lambda:self.view.adjust(self.view.factor*1.25))
        action('适应窗口   0','focus',self.view.fit)
        native=button('1:1',self.view.native,'tool')
        native.setToolTip('实际大小   1')
        top.addWidget(native)
        top.addSpacing(12)
        self.star=action('收藏   H','heart',self.favorite)
        self.star.setCheckable(True)
        self.film=action('切换胶片栏   F','strip',self.toggle_strip)
        self.film.setCheckable(True)
        self.film.setChecked(True)
        self.infoButton=action('照片信息   Ctrl+I','info',self.toggle_detail)
        self.infoButton.setCheckable(True)
        self.infoButton.setChecked(details)
        action('切换全屏   F11','expand',self.full_screen)
        center=QHBoxLayout()
        center.setSpacing(0)
        root.addLayout(center,1)
        center.addWidget(self.view,1)
        self.detail=InfoPanel(window,self.toggle_detail,viewer=True)
        self.tags=self.detail.input
        self.tags.editingFinished.connect(self.store)
        self.retry=self.detail.retry
        self.retry.clicked.connect(self.scan)
        self.feedback=self.detail.message
        self.fields=self.detail.fields
        center.addWidget(self.detail)
        self.detail.setVisible(details)
        self.strip=QListWidget(objectName='strip')
        self.strip.setViewMode(QListView.IconMode)
        self.strip.setFlow(QListView.LeftToRight)
        self.strip.setWrapping(False)
        self.strip.setMovement(QListView.Static)
        self.strip.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.strip.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.strip.setIconSize(QSize(100,64))
        self.strip.setFixedHeight(88)
        self.strip.setFocusPolicy(Qt.NoFocus)
        self.strip.itemClicked.connect(lambda it:self.display(it.data(Qt.UserRole)))
        root.addWidget(self.strip)
        self.base=window.centralWidget().rect().translated(window.centralWidget().mapToGlobal(window.centralWidget().rect().topLeft()))
        self.setGeometry(self.base)
        window.done.connect(self.scan_done)
        for key,fn in [('Left',lambda:self.display(self.index-1)),('Right',lambda:self.display(self.index+1)),
                       ('Space',self.reject),('F',self.toggle_strip),('0',self.view.fit),('1',self.view.native),
                       ('Ctrl+I',self.toggle_detail),('H',self.favorite),('F11',self.full_screen),
                       ('-',lambda:self.view.adjust(self.view.factor/1.25)),
                       ('=',lambda:self.view.adjust(self.view.factor*1.25)),
                       ('Ctrl+Z',self.undo)]:
            QShortcut(key,self,activated=lambda fn=fn:fn() if not self.tags.hasFocus() else None)
        self.display(self.index)

    def undo(self):
        self.window.undoedit()
        self.describe()
        self.say(self.window.status.text())

    def full_screen(self):
        if self.isFullScreen():
            self.showNormal()
            self.setGeometry(self.base)
        else:self.showFullScreen()

    def toggle_detail(self):
        self.detail.setVisible(self.detail.isHidden())
        self.infoButton.setChecked(not self.detail.isHidden())
        if not self.detail.isHidden():self.describe()
        self.view.setFocus()

    def say(self,text):
        self.feedback.setText(text)
        self.feedback.setVisible(bool(text))

    def store(self):
        if self.tagID is None or not self.tags.isModified():return
        value=' '.join(dict.fromkeys(self.tags.text().split()))
        self.tags.setModified(False)
        save_edits(self.window,self.tagID,manual=value)
        self.say('手动标签已保存')

    def done(self,result):
        self.store()
        super().done(result)

    def favorite(self):
        self.window.edit('fav',lambda v:1-v,'已更新收藏',[self.tagID])
        self.update_star()

    def update_star(self):
        starred=bool(self.window.lib.photo(self.tagID)['fav'])
        self.star.setChecked(starred)
        self.star.setIcon(icon('heart',self.dark,tint='#e54c70' if starred else None))
        self.star.setToolTip(('取消收藏' if starred else '加入收藏')+'   H')

    def scan(self):
        if self.window.busy:return
        self.store()
        self.scanning=self.tagID
        self.window.only([self.tagID],force=True)
        self.retry.setEnabled(False)
        self.say('正在重新读取原图…')

    def scan_done(self,msg):
        if self.scanning is None:return
        target=self.scanning
        self.scanning=None
        self.store()
        self.describe()
        if target==self.tagID:self.say(msg)

    def describe(self):
        self.detail.display([self.tagID])
        self.update_star()
        self.say('正在识别…' if self.scanning==self.tagID else '')

    def toggle_strip(self):
        self.strip.setVisible(self.strip.isHidden())
        self.film.setChecked(not self.strip.isHidden())
        self.filmstrip()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if getattr(self,'tagID',None):self.filmstrip()

    def filmstrip(self):
        self.title.setText(self.title.fontMetrics().elidedText(self.name,Qt.ElideMiddle,max(72,self.width()-606)))
        if self.strip.isHidden():return
        self.strip.clear()
        count=max(1,min(len(self.rows),(self.width()-24)//112))
        step=min(112,(self.width()-24)//count)
        margin=max(0,(self.width()-count*step)//2-3)
        self.strip.setStyleSheet(f'QListWidget#strip {{padding:3px {margin}px 1px;}}')
        self.strip.setGridSize(QSize(step,80))
        start=max(0,min(len(self.rows)-count,self.index-count//2))
        for j in range(start,start+count):
            it=QListWidgetItem(QIcon(pix(self.cache/(self.rows[j]['h']+'.jpg'))),'')
            it.setData(Qt.UserRole,j)
            it.setToolTip(Path(self.rows[j]['path']).name)
            self.strip.addItem(it)
        self.strip.setCurrentRow(self.index-start)

    def display(self,index):
        self.store()
        self.index=index%len(self.rows)
        self.tagID=self.rows[self.index]['id']
        self.describe()
        p=Path(self.window.lib.photo(self.tagID)['path'])
        self.name=p.name
        self.counter.setText(f'{self.index+1} / {len(self.rows)}')
        self.view.showfile(p)
        self.filmstrip()
