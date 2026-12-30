
from collections import Counter
import catalog_details as details
import colorsys
from browsing import Browsing
from pathlib import Path
from PIL import Image
from PySide6.QtCore import Qt, QEvent, QTimer, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QPixmap, QShortcut, QColor
from PySide6.QtWidgets import *
from canvas import Canvas, Tag
from sidebar import Navigation,WidthGrip,memberships,legacy_categories,orientation
from legacy_rules import CATEGORIES
from controls import Commands,icon
from focus import Focus

from widgets import Choice,button,label,row,tool
from gallery_tools import mount_header,photo_menu,FilterBar
from appearance import theme
from photo_search import matches

HUES=['#dd5258','#ec8b43','#e5c450','#58af74','#40bbbe','#4c8dff','#ac77da','#26262a','#fafafa','#93959c']

def palette(file):
    with Image.open(file) as im:
        im=im.convert('RGB')
        im.thumbnail((72,72))
        buckets=Counter()
        for r,g,b in im.getdata():
            h,s,v=colorsys.rgb_to_hsv(r/255,g/255,b/255)
            x=h*360
            k=7 if v<.16 else (8 if v>.82 else 9) if s<.18 else next((i for i,t in enumerate([16,44,73,163,196,258,333]) if x<t),0)
            buckets[k]+=1
        colors=im.quantize(5).convert('RGB').getcolors()
        swatches=['#%02x%02x%02x'%rgb for _,rgb in sorted(colors,reverse=True)]
        return buckets.most_common(1)[0][0],','.join(swatches)

class Studio(Browsing):
    def studio(self):
        self.undoStack=[]
        self.hue=-1
        self.active=''
        self.cfg.setdefault('keys',{})
        self.views=[0]
        self.viewIndex=0
        self.positions={}
        self.viewMode=max(0,min(3,int(self.cfg.get('view',0))))
        main=QWidget()
        self.setCentralWidget(main)
        body=QHBoxLayout(main)
        body.setContentsMargins(0,0,0,0)
        body.setSpacing(0)
        self.side=QWidget(objectName='side')
        self.side.setFixedWidth(max(208,min(360,self.cfg.get("navWidth",228))))
        body.addWidget(self.side)
        self.grip=WidthGrip(self)
        body.addWidget(self.grip)
        left=QVBoxLayout(self.side)
        left.setContentsMargins(11,14,11,12)
        left.setSpacing(5)
        logo=QLabel(alignment=Qt.AlignCenter)
        logo.setPixmap(icon('mark',tint='#ffffff').pixmap(22,22))
        logo.setFixedSize(34,34)
        logo.setStyleSheet('background:#7263e3;border-radius:10px;')
        row(left,logo,label('拾光','brand'),None,tool('侧栏分区','sliders',lambda:self.nav.options(self.nav.viewport().rect().bottomLeft(),True)))
        left.addSpacing(4)
        self.tree=self.nav=Navigation(self)
        left.addWidget(self.nav,1)
        row(left,button('＋ 新建分类',self.create,'sidelink'),None,button('键位',self.bindkeys,'sidelink'))
        self.tagHeading=label('常用标签','muted')
        left.addWidget(self.tagHeading)
        self.cloud=QGridLayout()
        left.addLayout(self.cloud)
        left.addSpacing(3)
        self.resumeButton=button('继续任务',self.resume_jobs)
        self.resumeButton.hide()
        left.addWidget(self.resumeButton)
        self.tasksButton=button('任务中心',self.task_center,'sidelink')
        self.tasksButton.setToolTip('进度、失败重试和整理建议   Ctrl+J')
        self.manageModels=button('模型管理',lambda:self.settings(True),'sidelink')
        self.openSettings=button('设置',self.settings,'sidelink')
        row(left,self.manageModels,self.tasksButton)
        row(left,self.openSettings,button('整理记录',self.history,'sidelink'))
        right=QVBoxLayout()
        right.setSpacing(6)
        right.setContentsMargins(16,0,16,10)
        body.addLayout(right,1)
        self.search=QLineEdit(placeholderText='输入关键词，或按 Enter 搜索一句话')
        self.search.setObjectName('search')
        self.search.setMaximumWidth(660)
        self.searchIcon=self.search.addAction(icon('find'),QLineEdit.LeadingPosition)
        self.searchIcon.triggered.connect(self.command)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.keyword)
        self.search.returnPressed.connect(self.ask)
        self.dots=[]
        for i,c in enumerate(HUES):
            b=button('',lambda i=i:self.color(i))
            b.setFixedSize(16,16)
            b.setToolTip('红橙黄绿青蓝紫黑白灰'[i]+'色 · 再次点击取消')
            self.dots.append(b)
        self.hueMenu=QPushButton('色相')
        self.quick=None
        self.quickRules={
            '仅收藏':lambda r:bool(r['fav']),
            '已识别待确认':lambda r:r['state'] in ('待确认','新分类') and bool(r['suggest']) and not (r['locked'] or r['protected']),
            '已归档':lambda r:r['state'] in ('已整理','已复制'),
            '未分类':lambda r:not (r['album'] or r['cat'] or r['legacy']),
            '未识别':lambda r:not (details.identified(r) or r['locked']) and r['state']!='重复',
            '横向':lambda r:orientation(r)==9,
            '纵向':lambda r:orientation(r)==10,
            '方形':lambda r:orientation(r)==11}
        menu=QMenu(self.hueMenu)
        menu.addAction('清除筛选',lambda:self.filterBar.clear())
        menu.addSeparator()
        for name in self.quickRules:
            action=menu.addAction(name,lambda checked=False,n=name:self.setQuick(n))
            action.setCheckable(True)
            menu.aboutToShow.connect(lambda a=action,n=name:a.setChecked(self.quick==n))
        self.previewAction=menu.addAction('专注预览',lambda:self.focusphoto())
        self.favAction=menu.addAction('切换收藏',self.favorite)
        self.hueMenu.setMenu(menu)
        menu=menu.addMenu('按颜色筛选')
        menu.addAction('不限颜色',lambda:self.color(-1))
        for i,name in enumerate('红橙黄绿青蓝紫黑白灰'):
            menu.addAction(name+'色',lambda checked=False,i=i:self.color(i))
        self.colors()
        for dot in self.dots:dot.hide()
        self.hueMenu.setText('筛选')
        self.hueMenu.setProperty('symbol','filter')
        self.search.setFixedHeight(34)
        mount_header(self,right)
        from onboarding import Guide
        self.guide=Guide(self,right)
        self.title=label('','pageTitle')
        self.title.setWordWrap(False)
        self.title.setMinimumWidth(0)
        self.title.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Fixed)
        self.total=label('','subCount')
        self.proposals=button('待确认',lambda:self.approve(ids=self.pendingView),'accent')
        self.undoMove=button('撤销本次整理',self.undo_move,'accent')
        self.action=button('智能整理',self.organize,'primary')
        self.action.setToolTip('先分析标签和分类，再确认复制或移动。已有识别结果会自动复用。')
        self.toolbar=QHBoxLayout()
        self.toolbar.addSpacing(7)
        self.toolbar.addWidget(self.title)
        self.toolbar.addSpacing(8)
        self.toolbar.addWidget(self.total)
        self.toolbar.addSpacing(4)
        self.selectAllButton=button('全选',self.toggle_all,'accent')
        self.selectAllButton.setToolTip('选择当前列表中的全部照片，包括屏幕外的照片 · Ctrl+A')
        self.toolbar.addWidget(self.overview,4)
        self.toolbar.addStretch(1)
        self.toolbar.addWidget(self.selectAllButton)
        self.toolbar.addWidget(self.proposals)
        self.toolbar.addWidget(self.undoMove)
        right.addLayout(self.toolbar)
        self.filterBar=FilterBar(self)
        right.addWidget(self.filterBar)
        self.importNotice=QFrame(objectName='card')
        notice=QHBoxLayout(self.importNotice)
        notice.setContentsMargins(14,6,10,6)
        self.importText=label('')
        notice.addWidget(self.importText,1)
        self.importSort=button('分类本次导入',self.sort_import,'primary')
        notice.addWidget(self.importSort)
        self.importLater=button('稍后',self.dismiss_import)
        notice.addWidget(self.importLater)
        self.importNotice.hide()
        right.addWidget(self.importNotice)
        self.grid=Canvas(self.lib.cache)
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(lambda pt:photo_menu(self,pt))
        self.grid.tiles=self.viewMode==0
        self.grid.cards=self.viewMode==3
        self.grid.columns=self.viewMode==2
        self.viewButtons[self.viewMode].setChecked(True)
        self.grid.zoomRequested.connect(self.zoom_at)
        self.grid.favoriteRequested.connect(self.toggle_heart)
        self.grid.opened.connect(self.viewer)
        self.grid.changed.connect(self.selection)
        self.emptyPanel=QWidget()
        blank=QVBoxLayout(self.emptyPanel)
        blank.addStretch()
        mark=QLabel(alignment=Qt.AlignCenter)
        mark.setPixmap(icon('mark',False,True).pixmap(60,60))
        blank.addWidget(mark)
        self.empty=label('','title')
        self.empty.setAlignment(Qt.AlignCenter)
        blank.addWidget(self.empty)
        self.hint=label('','muted')
        self.hint.setAlignment(Qt.AlignCenter)
        blank.addWidget(self.hint)
        blank.addSpacing(10)
        self.emptyAdd=button('＋  添加照片',self.choose,'primary')
        row(blank,None,self.emptyAdd,None)
        blank.addStretch()
        right.addWidget(self.emptyPanel,1)
        right.addWidget(self.grid,1)
        self.status=label('','muted')
        self.status.setMaximumHeight(46)
        self.status.setMinimumWidth(50)
        self.pause=button('暂停',self.pausejob)
        self.stop=button('停止',self.cancel.set)
        self.pause.hide()
        self.stop.hide()
        self.modelButton=button('',lambda:self.settings(True))
        self.modelButton.setParent(self)
        self.modelButton.setMaximumWidth(218)
        self.action.setMinimumWidth(112)
        self.action.setIcon(icon('star',True))
        self.modelButton.setToolTip('打开模型管理，连接 Ollama')
        self.status.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        self.meter=QProgressBar()
        self.meter.setTextVisible(False)
        self.meter.hide()
        right.addWidget(self.meter)
        self.justAI=button('仅识别',self.only)
        self.justAI.setParent(self)
        self.justAI.setToolTip('仅处理未识别照片；右键可强制重新识别')
        self.modelButton.hide()
        self.justAI.hide()
        row(right,self.status,self.pause,self.stop,self.action)
        self.sort=Choice()
        self.sort.addItems(['最近拍摄','最早拍摄','文件名'])
        self.sort.currentIndexChanged.connect(self.refresh)
        self.zoom=QSlider(Qt.Horizontal)
        self.zoom.setRange(120,420)
        self.zoom.setValue(int(self.cfg.get("zoom",188)))
        self.zoom.setFixedWidth(102)
        self.zoom.valueChanged.connect(self.scale)
        self.dock=QFrame(self.grid,objectName='dock')
        self.dock.hide()
        self.dock.setFixedHeight(50)
        self.stack=QStackedLayout(self.dock)
        self.stack.setContentsMargins(9,5,9,5)
        self.zoomOut=tool('缩小照片   Ctrl+−','minus',lambda:self.zoom_at(-20))
        self.zoomIn=tool('放大照片   Ctrl++','add',lambda:self.zoom_at(20))
        self.count=label('')
        for items in [
            [],
            [self.count,button('归档',self.assign),button('打标',self.tag),button('导出',self.export),button('待删 / 恢复',self.trash)]]:
            panel=QWidget()
            panel.setStyleSheet('background:transparent')
            h=QHBoxLayout(panel)
            h.setContentsMargins(12,0,12,0)
            h.setSpacing(5)
            for w in items:h.addWidget(w)
            self.stack.addWidget(panel)
        self.focusTool=tool('快速查看   空格','focus',self.focusphoto)
        self.favoriteTool=tool('切换收藏   F','heart',self.favorite)
        self.sort.setMinimumWidth(110)
        self.sort.setToolTip('更改照片排序')
        for b in (self.sort,self.hueMenu,self.focusTool,self.favoriteTool,self.zoomOut,self.zoom,self.zoomIn):
            self.toolbar.addWidget(b)
        self.toast=QFrame(self.grid,objectName='toast')
        self.notice=label('')
        h=QHBoxLayout(self.toast)
        h.addWidget(self.notice)
        h.addWidget(button('撤销',self.undoedit))
        self.toast.hide()
        self.timer=QTimer(self,singleShot=True)
        self.timer.timeout.connect(self.toast.hide)
        self.grid.installEventFilter(self)
        from details_ui import InfoPanel
        self.panel=InfoPanel(self,self.inspect)
        self.input=self.panel.input
        self.movebutton=self.panel.movebutton
        body.addWidget(self.panel)
        self.panel.hide()
        self.nav.changed.connect(self.view_changed)
        self.backButton.setEnabled(False)
        self.nextButton.setEnabled(False)
        for i in range(4):self.shortcut(f'Ctrl+{i+1}',lambda i=i:self.mode(i))
        for seq,fn in [('Ctrl+O',lambda:self.choose('照片文件')),('Ctrl+Shift+O',lambda:self.choose('整个文件夹')),
                       ('Alt+Left',lambda:self.navigate(-1)),('Alt+Right',lambda:self.navigate(1)),
                       ('F',self.favorite),('Ctrl+=',lambda:self.zoom_at(20)),('Ctrl+-',lambda:self.zoom_at(-20))]:
            self.shortcut(seq,fn)
        for seq,fn in [('Ctrl+\\',self.sidebar),('Ctrl+K',self.command),('Ctrl+F',self.search.setFocus),('Ctrl+I',self.inspect),
                       ('Ctrl+J',self.task_center),('Ctrl+Z',self.undoedit),('Space',self.focusphoto),('X',self.trash),('Delete',self.recycle_selected),
                       ('Ctrl+A',lambda:self.grid.select(set(range(self.grid.count()))))]:
            self.shortcut(seq,fn)
        for i in '123456789':
            self.shortcut(i,lambda i=i:self.classify(self.cfg['keys'].get(i,'')))
        self.indexTimer=QTimer(self)
        self.indexTimer.timeout.connect(self.indexcolors)
        self.indexTimer.start(45)

    def shortcut(self,seq,fn):
        def trigger():
            if seq in ('Ctrl+K','Ctrl+F','Ctrl+I','Ctrl+\\') or not isinstance(QApplication.focusWidget(),QLineEdit):fn()
        shortcut=QShortcut(seq,self,activated=trigger)
        shortcut.setAutoRepeat(False)

    def focusphoto(self,details=False):
        if not self.grid.rows:return
        multi=len(self.grid.selected)>1
        dialog=Focus(self,details)
        dialog.exec()
        selected=dialog.rows[dialog.index]['id']
        for i,r in enumerate(self.grid.rows):
            if r['id']==selected:
                if not multi:self.grid.setCurrentRow(i)
                break
        dialog.deleteLater()
        self.refresh()
        self.grid.setFocus()

    def command(self):
        dialog=Commands(self)
        if dialog.exec() and dialog.action:
            dialog.action()
        dialog.deleteLater()

    def sidebar(self):
        self.side.setVisible(self.side.isHidden())
        self.grip.setVisible(not self.side.isHidden())

    def inspect(self):
        self.panel.setVisible(self.panel.isHidden())
        self.detailTool.setChecked(not self.panel.isHidden())
        self.selection()

    def eventFilter(self,obj,e):
        if obj is getattr(self,'grid',None) and e.type()==QEvent.Resize and hasattr(self,'dock'):
            for f in self.grid.findChildren(QLabel,"viewTransition"):f.hide()
            self.compactColors()
            self.position()
        return super().eventFilter(obj,e)

    def position(self):
        w=min(self.grid.width()-6,self.stack.sizeHint().width()+30)
        self.dock.setFixedWidth(max(1,w))
        self.dock.move((self.grid.width()-w)//2,self.grid.height()-69)
        self.dock.raise_()

    def ids(self):
        return [self.grid.rows[i]['id'] for i in sorted(self.grid.selected)]

    def colors(self):
        self.hueMenu.setText('筛选' if self.hue<0 else '红橙黄绿青蓝紫黑白灰'[self.hue]+'色')
        for j,b in enumerate(self.dots):
            border='2px solid #ca6742' if self.hue==j else '1px solid #808080'
            b.setStyleSheet(f'background:{HUES[j]};border-radius:8px;border:{border};padding:0')

    def setQuick(self,name):
        self.quick=None if self.quick==name else name
        self.refresh()

    def color(self,i):
        self.hue=i if i!=self.hue else -1
        self.colors()
        self.refresh()

    def indexcolors(self):
        if not self.pending:return
        for _ in range(min(4,len(self.pending))):
            h=self.pending.pop()
            try:k,sw=palette(self.lib.cache/(h+'.jpg'))
            except OSError:k,sw=-1,''
            self.lib.sql('insert or replace into colors values(?,?,?)',h,k,sw)
        if not self.pending or (self.hue>=0 and len(self.pending)%40<4):self.refresh()

    def toggle_all(self):
        n=self.grid.count()
        self.grid.select(set() if len(self.grid.selected)==n else set(range(n)))
        self.grid.setFocus()

    def selection(self):
        self.compactColors()
        ids=self.ids()
        self.movebutton.setEnabled(bool(ids) and self.nav.currentRow()!=8)
        n=self.grid.count()
        all_selected=bool(n and len(ids)==n)
        self.selectAllButton.setEnabled(bool(n))
        self.selectAllButton.setText('取消全选' if all_selected else '全选')
        self.selectAllButton.setToolTip('清空选择 · Esc' if all_selected else f'全选当前列表的 {n} 张照片，包括屏幕外的照片 · Ctrl+A')
        self.count.setText(f'{len(ids)} 张')
        self.stack.setCurrentIndex(int(len(ids)>1))
        self.dock.setVisible(len(ids)>1)
        self.position()
        if not self.panel.isHidden():self.panel.display(ids)

    def protect(self,ids):
        if self.busy:return
        rows=[details.get(self.lib,i) for i in ids]
        eligible=[r for r in rows if not (r['locked'] or r['trash']) and (r['album'] or r['cat'])]
        if not eligible:
            self.status.setText('请先将照片归入一个分类')
            return
        protect=not all(r['protected'] for r in eligible)
        self.edit('protected',lambda _:int(protect),'已锁定分类' if protect else '已解除分类锁定',[r['id'] for r in eligible])

    def openalbum(self,path):
        self.active=path
        self.nav.setCurrentRow(7)

    def bindkeys(self):
        d=QDialog(self)
        d.setWindowTitle('数字键 · 图库归类，不移动原图')
        f=QFormLayout(d)
        combos={}
        for i in '123456789':
            w=Choice()
            w.addItems(['']+self.paths)
            w.setCurrentText(self.cfg['keys'].get(i,''))
            combos[i]=w
            f.addRow(i,w)
        f.addRow(button('保存',d.accept))
        if d.exec():
            self.cfg['keys']={i:w.currentText() for i,w in combos.items()}
            self.save()
            self.paths=None
            self.refresh()

    def edit(self,key,fn,message,ids=None):
        ids=self.ids() if ids is None else ids
        if not ids:return
        old=[]
        with self.lib.lock,self.lib.db:
            self.lib.sql('begin')
            for i in ids:
                self.lib.sql('insert or ignore into edits(pid) values(?)',i)
                table,pk=('photos','id') if key in ('manual','fav') else ('edits','pid')
                prev=self.lib.rows(f'select {key} v from {table} where {pk}=?',i)[0]['v']
                sql=f'update {table} set {key}=? where {pk}=?'
                old.append((sql,prev,i))
                self.lib.sql(sql,fn(prev),i)
            if key=='trash':self.lib.sync_duplicates(ids)
        self.undoStack=(self.undoStack+[old])[-50:]
        self.refresh()
        self.notice.setText(message+f' · {len(ids)} 张')
        self.toast.adjustSize()
        self.toast.move(10,self.grid.height()-128)
        self.toast.show()
        self.toast.raise_()
        self.timer.start(3500)
        self.status.setText(message+' · Ctrl+Z 撤销')

    def undoedit(self):
        if self.busy:return
        if self.undoStack:
            details.restore(self.lib,self.undoStack[-1])
            self.undoStack.pop()
            self.refresh()
            self.toast.hide()
            self.status.setText('已撤销图库编辑')

    def classify(self,c):
        if not self.ids() or self.nav.currentRow()==8:return
        if not c or c not in self.paths:
            self.status.setText('请先在左侧「键位」绑定分类')
            return
        j=self.grid.currentRow()
        advance=len(self.ids())==1
        rows=[self.grid.rows[i] for i in self.grid.selected]
        if any(r['protected'] for r in rows):
            self.status.setText('选择中含已锁定的分类。解除锁定或取消选中后再归类。')
            return
        self.edit('album',lambda _:c,'已归入 '+c)
        if advance and self.grid.count():self.grid.setCurrentRow(min(self.grid.count()-1,j+int(bool(self.ids()))))

    def trash(self):
        if self.busy:return
        restore=self.nav.currentRow()==8
        j=self.grid.currentRow()
        advance=len(self.ids())==1
        self.edit('trash',lambda _:int(not restore),'已恢复' if restore else '已标记待删，原图保留')
        if advance and self.grid.count():self.grid.setCurrentRow(min(j,self.grid.count()-1))

    def tag(self,s=None):
        if s is None:s=QInputDialog.getText(self,'批量打标','用空格分隔多个标签')[0]
        if s.strip() and self.ids():
            self.edit('manual',lambda prev:' '.join(dict.fromkeys((prev+' '+s).split())),'已添加标签')
            self.input.clear()

    def remove_tags(self):
        if self.busy or not self.ids():return
        rows=[self.grid.rows[i] for i in sorted(self.grid.selected)]
        counts=Counter(t for r in rows for t in details.all_tags(r))
        if not counts:
            self.status.setText('选中的照片没有标签')
            return
        dlg=QDialog(self)
        dlg.setWindowTitle('删除标签')
        dlg.resize(390,410)
        layout=QVBoxLayout(dlg)
        layout.addWidget(label(f'仅从选中的 {len(rows)} 张照片移除勾选的标签。包含手动与 AI 标签，可按 Ctrl+Z 撤销。'))
        tags=QListWidget()
        layout.addWidget(tags)
        for t,n in counts.most_common():
            item=QListWidgetItem(f'{t}   ·   {n} 张',tags)
            item.setData(Qt.UserRole,t)
            item.setCheckState(Qt.Unchecked)
        row(layout,button('取消',dlg.reject),None,button('删除已勾选标签',dlg.accept,'primary'))
        if not dlg.exec():return
        removed={item.data(Qt.UserRole) for i in range(tags.count()) if (item:=tags.item(i)).checkState()==Qt.Checked}
        if not removed:return
        undo=details.remove(self.lib,[r['id'] for r in rows],removed)
        if undo:self.undoStack=(self.undoStack+[undo])[-50:]
        self.refresh()
        self.status.setText(f'已从 {len({a[-1] for a in undo})} 张照片移除标签 · Ctrl+Z 撤销')

    def recycle_selected(self):
        if self.busy or not self.ids():return
        from photo_files import recycle_original
        rows=[self.grid.rows[i] for i in sorted(self.grid.selected)]
        if any(r['locked'] for r in rows):
            QMessageBox.information(self,'无法删除','包含只读照片，请先取消选中这些照片。')
            return
        box=QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle('删除原图')
        box.setTextFormat(Qt.PlainText)
        box.setText(f'要将 {len(rows)} 张磁盘上的原图移至 Windows 系统回收站吗？')
        box.setInformativeText('这会移走原始文件。需要恢复时请到系统回收站还原，再重新导入。回收站不可用时将跳过。')
        box.setDetailedText('\n'.join(r['path'] for r in rows))
        confirm=box.addButton('移至系统回收站',QMessageBox.DestructiveRole)
        box.setDefaultButton(box.addButton('取消',QMessageBox.RejectRole))
        box.exec()
        if box.clickedButton()!=confirm:return
        ids=[r['id'] for r in rows]
        self.undoStack=[batch for batch in self.undoStack if not any(args[-1] in ids for args in batch)]
        self.run(lambda:self.batch(ids,lambda pid:recycle_original(self.lib,pid),'移入系统回收站'))

    def export(self):
        if self.busy or not self.ids():return
        from photo_files import export_photo
        dest=QFileDialog.getExistingDirectory(self,'复制选中照片到…（跳过同名文件）')
        if not dest:return
        def copy(i):
            export_photo(self.lib.photo(i),Path(dest).resolve(strict=True))
        ids=self.ids()
        self.run(lambda:self.batch(ids,copy,'导出'))

    def refresh(self):
        self.undoMove.setVisible(bool(not self.busy and self.lastMove and self.lib.rows("select id from log where batch=? and status='完成' limit 1",self.lastMove) and not any(j['id']==self.lastMove for j in self.lib.pending_jobs())))
        cats=self.lib.cats()
        order={name:i for i,name in enumerate(self.cfg.get('albumOrder',[]))}
        cats.sort(key=lambda c:order.get(c,len(order)))
        self.paths=cats
        rows=self.lib.rows(f"""select p.*, {details.FIELDS}, c.hue,c.swatches,
            case when p.state='已整理' then exists(select 1 from log l where l.pid=p.id
                and l.status='完成' and l.dst=p.path and l.src<>l.dst and not exists(select 1 from copies where op=l.id)) end moved
            from photos p {details.JOINS} left join colors c on c.h=p.h where coalesce(e.trash,0)<>2""")
        self.pending=list({r['h'] for r in rows if r['hue'] is None})
        hashes=Counter(r['h'] for r in rows if not r['trash'])
        recent={r['id'] for r in sorted((r for r in rows if not r['trash']),key=lambda r:r['id'],reverse=True)[:100]}
        for r in rows:
            r['recent']=r['id'] in recent
            r['legacy']=legacy_categories(r,CATEGORIES)
        counts=Counter(key for r in rows for key in memberships(r,hashes))
        self.nav.sync(counts,cats)
        k=self.nav.currentRow()
        self.action.setVisible(k!=8)
        tags=Counter(t for r in rows if not r['trash'] for t in details.all_tags(r))
        self.tagHeading.setVisible(bool(tags))
        self.overview.update_counts(rows,tags)
        self.compactColors()
        if tags!=getattr(self,'tags',None):
            self.tags=tags
            while self.cloud.count():
                old=self.cloud.takeAt(0).widget()
                old.hide()
                old.deleteLater()
            for j,(t,_) in enumerate(tags.most_common(4)):
                b=Tag(t)
                b.setAcceptDrops(True)
                b.setMaximumWidth(94)
                b.clicked.connect(lambda _,t=t:self.search.setText(t))
                self.cloud.addWidget(b,j//2,j%2)
            comp=QCompleter(list(tags),self.input)
            comp.setCaseSensitivity(Qt.CaseInsensitive)
            self.input.setCompleter(comp)
        s=self.sort.currentIndex()
        if k==2:rows.sort(key=lambda r:-r['id'])
        else:rows.sort(key=lambda r:r['taken'] if s!=2 else Path(r['path']).name,reverse=s==0)
        self.searchScope=[r for r in rows if self.nav.key in memberships(r,hashes)
                          and (self.hue<0 or self.hue==r['hue'])
                          and (not self.quick or self.quickRules[self.quick](r))]
        self.hasPhotos=bool(rows)
        self.render_search()

    def render_search(self):
        self.searchTimer.stop()
        s=self.sort.currentIndex()
        k=self.nav.currentRow()
        hold=self.composing or (self.searching and not self.cancel.is_set())
        query=self.filter or ('','9999',[] if hold else self.search.text().split())
        filtered=([r for r in self.searchScope if matches(r,query)]
                  if self.filter or query[2] else self.searchScope)
        self.filterBar.sync(len(filtered))
        self.pendingView={r['id'] for r in filtered if self.quickRules['已识别待确认'](r) and not r['trash']}
        self.proposals.setVisible(bool(self.pendingView) and not self.busy)
        self.proposals.setText(f'去确认 · {len(self.pendingView)}')
        self.proposals.setToolTip('仅查看当前列表中已识别的分类建议，确认后再归档')
        self.grid.group=not self.grid.cards and s!=2 and k!=2
        self.grid.load(filtered)
        if self.searchOrigin and not self.search.text():
            key,offset,selected=self.searchOrigin
            self.searchOrigin=None
            if key==self.nav.key:
                self.grid.select({i for i,r in enumerate(filtered) if r['id'] in selected})
                self.grid.verticalScrollBar().setValue(offset)
        n=len(filtered)
        self.grid.setVisible(bool(n))
        self.emptyPanel.setVisible(not n)
        self.emptyAdd.setVisible(not self.hasPhotos and k==0)
        self.empty.setText('回收站为空' if k==8 else '还没有符合条件的照片' if self.hasPhotos or k else '你的故事，从这里开始')
        self.hint.setText('标记待删的照片会显示在这里，原图保留在原位。' if k==8 else '切换视图或调整筛选条件' if self.hasPhotos or k else '拖入照片或文件夹，或点击下方按钮添加到图库。')
        if not n and (self.filter or self.search.text()) and self.hasPhotos:
            self.hint.setText('现有描述、标签和文件信息中未找到匹配。未识别或未记录的内容可能会漏掉。')
        self.action.setEnabled(bool(n))
        self.justAI.setEnabled(bool(n))
        name=self.active if k==7 else self.nav.nodes[self.nav.key].text(0)
        self.title.setToolTip(name)
        self.title.setText(self.title.fontMetrics().elidedText(name,Qt.ElideMiddle,self.title.maximumWidth()))
        self.total.setText(f'{n:,} 张')
        self.compactColors()
