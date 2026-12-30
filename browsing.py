"""Navigation and responsive gallery controls for the desktop window."""
from PySide6.QtCore import Qt,QPropertyAnimation,QEasingCurve
from PySide6.QtWidgets import QLabel,QGraphicsOpacityEffect
from controls import icon

class Browsing:
    def view_changed(self):
        key=self.nav.key
        old=self.views[self.viewIndex]
        if key!=old:
            self.positions[old]=self.grid.offset()
            self.views=self.views[:self.viewIndex+1]+[key]
            self.views=self.views[-60:]
            self.viewIndex=len(self.views)-1
        self.backButton.setEnabled(self.viewIndex>0)
        self.nextButton.setEnabled(self.viewIndex<len(self.views)-1)
        self.refresh()
        self.grid.verticalScrollBar().setValue(self.positions.get(key,0))

    def navigate(self,direction):
        i=self.viewIndex+direction
        while 0<=i<len(self.views):
            key=self.views[i]
            if key in self.nav.nodes and key!=self.nav.key:
                self.positions[self.nav.key]=self.grid.offset()
                self.viewIndex=i
                if str(key).startswith('cat:'):self.openalbum(key[4:])
                else:self.nav.setCurrentRow(key)
                return
            i+=direction

    def compactColors(self):
        width=self.centralWidget().width()-(self.side.width()+5 if not self.side.isHidden() else 0)-(self.panel.width() if not self.panel.isHidden() else 0)-32
        narrow=width<670
        self.search.setPlaceholderText('搜索…' if narrow else '关键词即时搜索 · 输入一句话按 Enter')
        home=width>=890 and self.nav.currentRow()==0 and not self.search.text() and not self.quick and self.hue<0
        hidden=self.cfg.get('hideOverview',True)
        self.summaryButton.setText('展开概览' if hidden else '收起概览')
        self.overview.setVisible(home and not hidden)
        self.title.setMaximumWidth(250 if width>950 else 150 if width>685 else 102)
        self.photoImport.setText('导入')
        self.backButton.setVisible(not narrow)
        self.nextButton.setVisible(not narrow)
        self.segments.setVisible(width>540)
        self.aiSearch.setVisible(width>465 or self.searching)
        self.focusTool.setVisible(not narrow and bool(self.grid.selected))
        self.favoriteTool.setVisible(not narrow and bool(self.grid.selected))
        for widget in (self.zoomOut,self.zoomIn):widget.setVisible(width>=940)
        self.zoom.setVisible(width>=755)
        self.total.setVisible(width>550)
        self.sort.setVisible(width>525)

    def mode(self,index=None):
        index=(self.viewMode+1)%4 if index is None else index
        for i,b in enumerate(self.viewButtons):
            b.setChecked(i==index)
            b.setIcon(icon(b.property('symbol'),self.cfg['dark'],i==index))
        if index==self.viewMode:return
        if self.grid.isVisible() and not self.cfg.get('reduceMotion'):
            frame=QLabel(self.grid)
            frame.setObjectName("viewTransition")
            frame.setPixmap(self.grid.viewport().grab())
            frame.setGeometry(self.grid.viewport().geometry())
            frame.setAttribute(Qt.WA_TransparentForMouseEvents)
            effect=QGraphicsOpacityEffect(frame)
            frame.setGraphicsEffect(effect)
            fade=QPropertyAnimation(effect,b'opacity',frame)
            fade.setDuration(155)
            fade.setStartValue(1.)
            fade.setEndValue(0.)
            fade.setEasingCurve(QEasingCurve.OutCubic)
            fade.finished.connect(frame.deleteLater)
            frame.show()
            self.dock.raise_()
            fade.start()
        self.viewMode=self.cfg['view']=index
        self.grid.tiles=index==0
        self.grid.columns=index==2
        self.grid.cards=index==3
        self.grid.group=not self.grid.cards and self.sort.currentIndex()!=2 and self.nav.currentRow()!=2
        self.grid.reflow()

    def zoom_at(self,change):
        self.zoom.setValue(self.zoom.value()+change)

    def scale(self):
        self.grid.target=self.cfg['zoom']=self.zoom.value()
        self.grid.reflow()

    def toggle_heart(self,i):
        if not 0<=i<self.grid.count():return
        self.edit('fav',lambda value:1-value,'已更新收藏',[self.grid.rows[i]['id']])
