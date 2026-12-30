"""Review a batch of suggestions. No files are written while the dialog is open."""
import json
from html import escape
from pathlib import Path
from PySide6.QtCore import Qt,QSize,QRect,QRectF,QPointF
from PySide6.QtGui import QColor,QPainter,QPainterPath,QPen,QShortcut
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QListWidget,QListWidgetItem,
    QListView,QComboBox,QMessageBox,QFileDialog,QCheckBox,QInputDialog,QStyledItemDelegate,
    QFrame,QSizePolicy,QStyle,QLabel)
from legacy_rules import CATEGORIES,normalize_labels
from library import category
from widgets import Choice,Switch,button,label,row,tool
from canvas import pix

PAGE=60

def suggestions(lib,job=None):
    sql="""select p.*,e.caption,coalesce(e.album,'') album,coalesce(d.reason,'') reason,
        d.points,a.weights,a.legacy,a.basis from photos p
        left join decisions d on d.pid=p.id
        left join recognition a on a.pid=p.id and a.h=p.h
        left join proposals owner on owner.pid=p.id
        left join edits e on e.pid=p.id where coalesce(e.trash,0)=0 and p.locked=0
        and coalesce(e.protected,0)=0 and p.state in ('待确认','新分类') and p.suggest<>''"""
    if job is not None:
        sql+=" and (owner.job=? or owner.job is null) and p.id in (select pid from items where job=? and status='完成')"
    rows=lib.rows(sql+' order by p.id',*(() if job is None else (job,job)))
    for r in rows:
        try:weights=normalize_labels(json.loads(r['weights'] or '{}'))
        except ValueError:weights={}
        values=sorted(weights.values(),reverse=True)
        gap=values[0]-values[1] if len(values)>1 else 100
        r['risk']=bool(r['album'] or r['cat'] or (r['points'] or 0)<60 or gap<10 or '需人工判断' in r['reason'])
        r['score']='模型权重 '+str(round(weights[r['suggest']])) if r['suggest'] in weights else ''
    return rows

class Thumbnail(QStyledItemDelegate):
    def __init__(self,dialog):
        super().__init__(dialog.photos)
        self.dialog=dialog

    def paint(self,p,opt,index):
        d=self.dialog
        pid=index.data(Qt.UserRole)
        r=d.rows[pid]
        selected=pid in d.selected
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        box=opt.rect.adjusted(5,5,-5,-5)
        frame=box.adjusted(0,0,0,-28)
        image=pix(d.w.lib.cache/(r['h']+'.jpg'))
        clip=QPainterPath()
        clip.addRoundedRect(QRectF(frame),9,9)
        p.save()
        p.setClipPath(clip)
        p.fillRect(frame,QColor(127,127,154,33))
        if not image.isNull():
            ratio=max(frame.width()/image.width(),frame.height()/image.height())
            source=QRect(0,0,round(frame.width()/ratio),round(frame.height()/ratio))
            source.moveCenter(image.rect().center())
            p.drawPixmap(frame,image,source)
        else:p.drawText(frame,Qt.AlignCenter,'缩略图不可用')
        p.restore()
        if selected or opt.state & QStyle.State_MouseOver:
            p.setPen(QPen(QColor('#7762ed' if selected else '#aea3f8'),2))
            p.setBrush(Qt.NoBrush)
            p.drawPath(clip)
        center=QPointF(frame.right()-15,frame.top()+15)
        p.setPen(QPen(QColor('#ffffff'),1.5))
        p.setBrush(QColor('#7254e9') if selected else QColor(5,5,15,90))
        p.drawEllipse(center,9,9)
        if selected:
            p.setPen(QPen(QColor('white'),2,Qt.SolidLine,Qt.RoundCap))
            p.drawLine(center+QPointF(-4,0),center+QPointF(-1,3))
            p.drawLine(center+QPointF(-1,3),center+QPointF(4,-3))
        font=opt.font
        font.setPixelSize(12)
        p.setFont(font)
        if r['risk'] or r['score']:
            caption='需复核' if r['risk'] else r['score']
            badge=QRect(frame.left()+6,frame.bottom()-25,p.fontMetrics().horizontalAdvance(caption)+14,20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(145,74,9,221) if r['risk'] else QColor(12,14,23,163))
            p.drawRoundedRect(badge,6,6)
            p.setPen(QColor('white'))
            p.drawText(badge,Qt.AlignCenter,caption)
        p.setPen(opt.palette.text().color())
        text='→ '+d.overrides[pid] if pid in d.overrides else Path(r['path']).name
        p.drawText(box,Qt.AlignHCenter|Qt.AlignBottom,p.fontMetrics().elidedText(text,Qt.ElideMiddle,box.width()-5))
        p.restore()

class Review(QDialog):
    def __init__(self,w,rows):
        super().__init__(w)
        self.w=w
        self.rows={r['id']:r for r in rows}
        self.selected=set()
        self.overrides={}
        self.grouped={}
        for r in rows:self.grouped.setdefault(r['suggest'],[]).append(r['id'])
        self.targets={k:k for k in self.grouped}
        self.page=0
        self.name=''
        self.visible_ids=[]
        self.setWindowTitle('确认整理结果')
        self.setObjectName('review')
        self.resize(min(1080,w.width()-18),min(728,w.height()-26))
        box=QVBoxLayout(self)
        box.setSpacing(10)
        box.setContentsMargins(22,19,22,18)
        risk=sum(r['risk'] for r in rows)
        self.check=Switch(f'只看需复核的 {risk} 张')
        self.check.setEnabled(bool(risk))
        self.check.setToolTip('模型权重不是概率。低于 60、前两类相差不足 10、已有归类或依据存在冲突时建议复核。开启后取消勾选隐藏的照片。')
        row(box,label('确认整理结果','pageTitle'),label(f'   {len(rows)} 张照片   ·   {len(self.grouped)} 类','muted'),None,self.check)
        layout=QHBoxLayout()
        layout.setSpacing(14)
        box.addLayout(layout,1)
        self.groups=QListWidget(objectName='reviewGroups')
        self.groups.setFixedWidth(184)
        self.groups.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.groups.setAccessibleName('建议分类')
        layout.addWidget(self.groups)
        body=QVBoxLayout()
        layout.addLayout(body,1)
        self.target=Choice()
        self.target.setEditable(True)
        self.target.setInsertPolicy(QComboBox.NoInsert)
        self.target.setMinimumWidth(126)
        self.target.setMaximumWidth(210)
        self.target.addItems(list(dict.fromkeys([*self.grouped,*CATEGORIES,*w.paths])))
        self.target.setAccessibleName('本组归入分类')
        self.target.setToolTip('修改整组的默认分类，单独改过的照片保留各自的选择')
        self.pick=button('全选此组',self.toggle_group,'link')
        self.change=button('改选中项…',self.reassign,'accent')
        self.change.setToolTip('单独修改当前组中已勾选照片的分类')
        row(body,label('本组归入','strong'),self.target,None,self.pick,self.change)
        self.photos=QListWidget(objectName='reviewPhotos')
        self.photos.setAccessibleName('待确认照片，空格勾选，回车预览')
        self.photos.setSelectionMode(QListView.NoSelection)
        self.photos.setViewMode(QListView.IconMode)
        self.photos.setMovement(QListView.Static)
        self.photos.setResizeMode(QListView.Adjust)
        self.photos.setGridSize(QSize(162,144))
        self.photos.setUniformItemSizes(True)
        self.photos.setItemDelegate(Thumbnail(self))
        self.photos.setMouseTracking(True)
        self.photos.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body.addWidget(self.photos,1)
        self.detail=label('','muted')
        self.detail.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.detail.setMinimumHeight(34)
        self.detail.setMaximumHeight(42)
        self.previous=tool('上一页','back',lambda:self.turn(-1),w.cfg['dark'])
        self.next=tool('下一页','forward',lambda:self.turn(1),w.cfg['dark'])
        self.pageInfo=label('','muted')
        self.peek=button('查看大图',self.preview,'link')
        row(body,self.detail,self.peek,self.previous,self.pageInfo,self.next)
        footer=QFrame(objectName='reviewFooter')
        strip=QHBoxLayout(footer)
        strip.setContentsMargins(13,10,13,10)
        strip.setSpacing(16)
        self.mode=Choice()
        self.mode.addItems(['复制 · 保留原图','移动 · 剪切原图'])
        self.mode.setCurrentIndex(1)
        self.mode.setAccessibleName('文件整理方式')
        strip.addWidget(self.mode)
        hints=QVBoxLayout()
        self.original=label('','strong')
        self.where=label('','strong')
        self.relativePath=label('','muted')
        self.hint=label('','muted')
        for hint in (self.relativePath,self.original,self.where,self.hint):
            hint.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
            hint.setWordWrap(False)
            hints.addWidget(hint)
        strip.addLayout(hints,1)
        self.root=w.cfg.get('root','')
        strip.addWidget(button('选择目录…',self.folder))
        box.addWidget(footer)
        self.submit=button('',self.accept,'primary')
        self.selectedText=label('','muted')
        self.selectedText.setWordWrap(False)
        row(box,button('全部选择',lambda:self.mark(True),'link'),button('全部取消',lambda:self.mark(False),'link'),
            self.selectedText,None,button('稍后处理',self.reject),self.submit)
        self.photos.itemClicked.connect(self.toggle_one)
        self.photos.itemEntered.connect(self.highlight)
        self.photos.currentItemChanged.connect(self.highlight)
        self.photos.itemActivated.connect(lambda item:self.preview())
        self.groups.currentRowChanged.connect(self.open_group)
        self.target.currentTextChanged.connect(self.rename_group)
        self.mode.currentIndexChanged.connect(self.sync)
        self.check.toggled.connect(self.populate)
        self.photos.setContextMenuPolicy(Qt.CustomContextMenu)
        self.photos.customContextMenuRequested.connect(self.preview_at)
        QShortcut('Space',self.photos,context=Qt.WidgetShortcut,activated=lambda:self.toggle_one(self.photos.currentItem()))
        QShortcut('Ctrl+A',self.photos,context=Qt.WidgetShortcut,activated=lambda:self.mark(True))
        self.populate()

    def populate(self):
        if self.check.isChecked():
            self.selected.intersection_update(i for i,r in self.rows.items() if r['risk'])
        self.groups.blockSignals(True)
        self.groups.clear()
        self.filtered={k:[i for i in ids if not self.check.isChecked() or self.rows[i]['risk']] for k,ids in self.grouped.items()}
        self.names=[k for k in self.grouped if self.filtered[k]]
        self.groups.addItems(self.names)
        self.groups.blockSignals(False)
        self.groups.setCurrentRow(self.names.index(self.name) if self.name in self.names else 0)

    def open_group(self,index):
        if index<0:return
        self.name=self.names[index]
        self.target.blockSignals(True)
        self.target.setCurrentText(self.targets[self.name])
        self.target.blockSignals(False)
        self.visible_ids=self.filtered[self.name]
        self.page=0
        self.render_page()

    def turn(self,step):
        self.page=max(0,min(self.page+step,(len(self.visible_ids)-1)//PAGE))
        self.render_page()

    def render_page(self):
        self.photos.clear()
        self.photos.scrollToTop()
        for pid in self.visible_ids[self.page*PAGE:(self.page+1)*PAGE]:
            r=self.rows[pid]
            item=QListWidgetItem(Path(r['path']).name)
            item.setSizeHint(self.photos.gridSize())
            item.setData(Qt.UserRole,pid)
            item.setToolTip('<qt>'+escape(r['path']+'\n'+(r['caption'] or r['descr'])+'\n'+r['tags']+'\n'+r['reason']).replace('\n','<br>')+'</qt>')
            self.photos.addItem(item)
        pages=(len(self.visible_ids)+PAGE-1)//PAGE
        for w in (self.previous,self.next,self.pageInfo):w.setVisible(pages>1)
        self.previous.setEnabled(self.page>0)
        self.next.setEnabled(self.page+1<pages)
        self.pageInfo.setText(f'{self.page+1} / {pages}')
        self.photos.setCurrentRow(0)
        self.sync()

    def rename_group(self,value):
        if self.name:self.targets[self.name]=value.strip()
        self.sync()

    def destination(self,pid):
        return self.overrides.get(pid,self.targets[self.rows[pid]['suggest']])

    def toggle_one(self,item):
        if item is None:return
        pid=item.data(Qt.UserRole)
        if pid in self.selected:self.selected.remove(pid)
        else:self.selected.add(pid)
        self.photos.setCurrentItem(item)
        self.sync()

    def mark(self,on):
        if not on:self.selected.clear()
        else:
            for ids in self.filtered.values():self.selected.update(ids)
        self.sync()

    def toggle_group(self):
        ids=self.visible_ids
        if self.selected.issuperset(ids):self.selected.difference_update(ids)
        else:self.selected.update(ids)
        self.sync()

    def reassign(self):
        ids=self.selected.intersection(self.visible_ids)
        if not ids:return
        options=list(dict.fromkeys([self.targets[self.name],*self.w.paths,*CATEGORIES,*self.names]))
        value,ok=QInputDialog.getItem(self,'修改选中照片','为本组勾选的 '+str(len(ids))+' 张照片指定分类',options,0,True)
        if not ok:return
        try:target=category(value.strip())
        except ValueError as e:
            QMessageBox.warning(self,'分类名称无效',str(e))
            return
        for pid in ids:
            if target==self.targets[self.name]:self.overrides.pop(pid,None)
            else:self.overrides[pid]=target
        self.sync()

    def sync(self):
        if not self.name:return
        ids=self.visible_ids
        self.pick.setText('取消此组' if self.selected.issuperset(ids) else '全选此组')
        self.change.setEnabled(not self.selected.isdisjoint(ids))
        n=len(self.selected)
        for j,name in enumerate(self.names):
            group=self.filtered[name]
            count=len(self.selected.intersection(group))
            title=self.groups.fontMetrics().elidedText(name,Qt.ElideMiddle,96)
            self.groups.item(j).setText(f'{title}    {count} / {len(group)}')
            self.groups.item(j).setToolTip(name)
        self.submit.setEnabled(n>0)
        verb='移动' if self.mode.currentIndex() else '复制'
        self.submit.setText(f'确认{verb} {n} 张')
        hidden=sum(not self.rows[pid]['risk'] for pid in self.selected) if self.check.isChecked() else 0
        self.selectedText.setText(f'已选 {n} 张'+(f'，其中 {hidden} 张已隐藏' if hidden else '')+'   ·   未勾选的保留原位')
        message=('移动会移走原图。同名同内容跳过，原图保留。冲突自动改名。' if self.mode.currentIndex()
                 else '复制保留原图。同名同内容跳过。冲突自动改名。')
        self.hint.setText(message)
        self.hint.setToolTip(message)
        self.highlight(self.photos.currentItem())
        self.photos.viewport().update()

    def highlight(self,item,*_):
        if not item or not self.name:return
        pid=item.data(Qt.UserRole)
        r=self.rows[pid]
        self.hover=pid
        description=r['caption'] or r['descr'] or '暂无描述'
        text=Path(r['path']).name+'    ·    '+self.destination(pid)+'    '+r['score']
        width=max(180,self.detail.width())
        elide=self.detail.fontMetrics().elidedText
        self.detail.setText(elide(text,Qt.ElideMiddle,width)+'\n'+elide(description,Qt.ElideRight,width))
        self.detail.setToolTip('<qt>'+escape(text+'\n'+description+'\n'+r['reason']).replace('\n','<br>')+'</qt>')
        example=str(Path(self.root)/r['source']/self.destination(pid).rsplit('/',1)[-1]/Path(r['path']).name) if self.root else '请选择整理目录   ·   来源 / 标签 / 文件名'
        relative='归档到   '+r['source']+'  /  '+self.destination(pid).rsplit('/',1)[-1]
        self.relativePath.setText(self.relativePath.fontMetrics().elidedText(relative,Qt.ElideRight,max(240,self.relativePath.width())))
        self.relativePath.setToolTip(relative)
        self.original.setToolTip(r['path'])
        self.original.setText(elide('原图   '+r['path'],Qt.ElideMiddle,max(240,self.original.width())))
        self.where.setToolTip(example)
        example='预计目标   '+example
        self.where.setText(self.where.fontMetrics().elidedText(example,Qt.ElideMiddle,max(240,self.where.width())))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'photos'):
            self.highlight(self.photos.currentItem())

    def folder(self):
        path=QFileDialog.getExistingDirectory(self,'选择整理目录',self.root)
        if path:
            self.root=path
            self.sync()

    def preview_at(self,pos):
        item=self.photos.itemAt(pos)
        if item:
            self.photos.setCurrentItem(item)
            self.preview()

    def preview(self):
        if not self.photos.currentItem():return
        from focus import Zoom
        pid=self.photos.currentItem().data(Qt.UserRole)
        r=self.rows[pid]
        d=QDialog(self)
        d.setWindowTitle(Path(r['path']).name)
        d.resize(min(self.width()-45,1000),self.height()-48)
        v=QVBoxLayout(d)
        percent=label('','muted')
        image=Zoom(percent)
        v.addWidget(image,1)
        image.showfile(Path(r['path']))
        v.addWidget(label(r['caption'] or r['descr'] or '暂无描述'))
        v.addWidget(label(r['tags']+'    ·    '+r['reason'],'muted'))
        row(v,label('归入   '+self.destination(pid),'strong'),percent,None,button('返回',d.reject),
            button('取消选中' if pid in self.selected else '选中照片',d.accept,'primary'))
        if d.exec():self.toggle_one(self.photos.currentItem())
        d.deleteLater()

    def pairs(self):
        return [(i,category(self.destination(i))) for i in self.rows if i in self.selected]

    def accept(self):
        if not self.selected:return
        try:self.pairs()
        except ValueError as e:
            QMessageBox.warning(self,'分类名称无效',str(e))
            return
        if not self.root or not Path(self.root).is_dir():
            self.folder()
            return
        super().accept()


def review(w,job=None,ids=None):
    rows=suggestions(w.lib,job)
    if ids is not None:rows=[r for r in rows if r['id'] in ids]
    if not rows:
        w.status.setText('没有需要确认的分类建议')
        return
    d=Review(w,rows)
    if d.exec():
        pairs=d.pairs()
        w.cfg['root']=d.root
        for c in {c for _,c in pairs}:w.lib.addcat(c)
        w.schedule_move(pairs,'移动' if d.mode.currentIndex() else '复制')
    d.deleteLater()
