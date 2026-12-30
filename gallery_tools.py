"""Compose the gallery toolbar from built-in actions, independent of the photo store."""
from dataclasses import dataclass
from typing import Callable
from pathlib import Path
from PySide6.QtCore import QUrl,Qt,QPoint
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame,QHBoxLayout,QMenu,QApplication,QLabel,QSizePolicy
from gallery_view import Overview
from widgets import button,label,tool

@dataclass(frozen=True)
class Tool:
    title: str
    invoke: Callable
    min_width: int=0

def find_similar(window):
    from similar_ui import start
    start(window)

TOOLS=(
    Tool('重复照片',lambda w:w.nav.setCurrentRow(6),650),
    Tool('相似照片',find_similar),
)

VIEW_NAMES=('网格','原比例','瀑布流','信息卡片')
VIEW_ICONS=('tiles','grid','masonry','cards')

def mount_header(self,right):
    header=QFrame(objectName='header')
    bar=QHBoxLayout(header)
    bar.setContentsMargins(0,10,0,9)
    bar.setSpacing(6)
    bar.addWidget(tool('切换侧栏   Ctrl+\\\\','side',self.sidebar))
    self.backButton=tool('上一视图   Alt+左','back',lambda:self.navigate(-1))
    self.nextButton=tool('下一视图   Alt+右','forward',lambda:self.navigate(1))
    bar.addWidget(self.backButton)
    bar.addWidget(self.nextButton)
    bar.addSpacing(6)
    self.segments=QFrame(objectName='segments')
    views=QHBoxLayout(self.segments)
    views.setContentsMargins(3,3,3,3)
    views.setSpacing(2)
    self.viewButtons=[]
    for i,(title,glyph) in enumerate(zip(VIEW_NAMES,VIEW_ICONS)):
        b=tool(title+'   Ctrl+'+str(i+1),glyph,lambda i=i:self.mode(i),kind='segment')
        b.setFixedSize(34,27)
        b.setCheckable(True)
        self.viewButtons.append(b)
        views.addWidget(b)
    bar.addWidget(self.segments)
    bar.addSpacing(8)
    bar.addStretch(1)
    self.search.setMinimumWidth(96)
    self.search.setMaximumWidth(456)
    self.search.setToolTip('输入关键词即时筛选，按 Enter 使用自然语言搜索')
    bar.addWidget(self.search,7)
    self.aiSearch=button('AI 搜索',self.ask,'link')
    self.aiSearch.setProperty('symbol','star')
    self.aiSearch.setToolTip('用自然语言检索已记录的描述、标签和拍摄信息，也可按 Enter')
    bar.addWidget(self.aiSearch)
    bar.addSpacing(6)
    self.detailTool=tool('照片信息   Ctrl+I','info',self.inspect)
    self.detailTool.setCheckable(True)
    bar.addWidget(self.detailTool)
    self.photoImport=button('导入',lambda:None,'primary')
    self.photoImport.setProperty('symbol','add')
    self.photoImport.setToolTip('选择照片或文件夹导入图库，默认保留原图位置')
    bar.addWidget(self.photoImport)
    imports=QMenu(self.photoImport)
    imports.addAction('导入照片…   Ctrl+O',lambda:self.choose('照片文件'))
    imports.addAction('导入文件夹…   Ctrl+Shift+O',lambda:self.choose('整个文件夹'))
    self.photoImport.setMenu(imports)
    more=tool('更多操作','more',lambda:None)
    menu=QMenu(more)
    menu.addAction('只读接入旧版图库…',lambda:self.choose('只读接入旧版 photos.db'))
    menu.addSeparator()
    for action in TOOLS:menu.addAction(action.title,lambda checked=False,t=action:t.invoke(self))
    menu.addAction('任务中心',self.task_center)
    menu.addAction('整理记录',self.history)
    menu.addAction('仅识别照片',self.only)
    menu.addSeparator()
    def summary():
        self.cfg['hideOverview']=not self.cfg.get('hideOverview',True)
        self.compactColors()
        self.save()
    self.summaryButton=menu.addAction('收起概览',summary)
    self.themeButton=menu.addAction('切换明暗',self.toggle)
    menu.addAction('快捷操作   Ctrl+K',self.command)
    menu.addAction('设置…',self.settings)
    more.setMenu(menu)
    bar.addWidget(more)
    right.addWidget(header)
    self.overview=Overview()

def photo_menu(w,point):
    grid=w.grid
    index=grid.hit(point+QPoint(-8,grid.offset()-6))
    if index<0:return
    if index not in grid.selected:
        grid.anchor=index
        grid.select({index})
    ids=w.ids()
    paths=[grid.rows[i]['path'] for i in sorted(grid.selected)]
    trash=w.nav.currentRow()==8
    menu=QMenu(w)
    callbacks={}
    def add(title,fn,enabled=True,parent=menu):
        action=parent.addAction(title)
        action.setEnabled(enabled)
        callbacks[action]=fn
    def copy_paths():
        QApplication.clipboard().setText('\n'.join(paths))
        w.status.setText(f'已复制 {len(paths)} 个文件路径')
    def locate():
        folder=Path(paths[0]).parent
        if not folder.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            w.status.setText('无法打开原文件夹，请检查磁盘或重连目录')
    if len(ids)==1:
        add('查看详情',w.viewer)
        from details_ui import edit_details
        add('编辑描述和标签…',lambda:edit_details(w,w,ids[0]),not w.busy)
        add('打开所在文件夹',locate)
        if not trash:add('查找相似照片',lambda:find_similar(w),not w.busy)
    else:menu.addAction(f'已选 {len(ids)} 张照片').setEnabled(False)
    add('复制文件路径',copy_paths)
    menu.addSeparator()
    if not trash:
        starred=all(grid.rows[i]['fav'] for i in grid.selected)
        add('取消收藏' if starred else '加入收藏',w.favorite)
        add('添加标签…',w.tag)
        add('删除标签…',w.remove_tags,not w.busy)
        available=[grid.rows[i] for i in grid.selected if not grid.rows[i]['locked']
                   and (grid.rows[i]['album'] or grid.rows[i]['cat'])]
        if available:
            add('解除分类锁定' if all(r['protected'] for r in available) else '锁定分类',
                lambda:w.protect(ids),not w.busy)
        albums=menu.addMenu('归入分类 · 保留原图位置')
        for category in w.paths:
            add(category.replace('&','&&'),lambda c=category:w.classify(c),True,albums)
        if w.paths:albums.addSeparator()
        add('新建分类…',w.create,True,albums)
        add('重新识别…',lambda:w.only(ids,force=True),not w.busy)
        add('复制或移动到分类…',w.assign,not w.busy)
    add('导出副本…',w.export,not w.busy)
    menu.addSeparator()
    add('恢复到图库' if trash else '标记待删 · 保留原图',w.trash,not w.busy)
    add('删除原图 · 移至系统回收站…',w.recycle_selected,not w.busy)
    chosen=menu.exec(grid.viewport().mapToGlobal(point))
    menu.deleteLater()
    if chosen in callbacks:
        if ids!=w.ids():
            w.status.setText('选择已变化，请重新选择照片')
            return
        callbacks[chosen]()

class FilterBar(QFrame):
    def __init__(self,w):
        super().__init__()
        self.w=w
        layout=QHBoxLayout(self)
        layout.setContentsMargins(6,0,5,0)
        self.summary=QLabel()
        self.summary.setTextFormat(Qt.PlainText)
        self.summary.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        layout.addWidget(self.summary,1)
        layout.addWidget(button('清除筛选',self.clear,'accent'))
        self.hide()

    def clear(self):
        w=self.w
        w.filter=None
        w.hue=-1
        w.colors()
        w.quick=None
        w.search.clear()
        w.refresh()

    def sync(self,count=None):
        w=self.w
        parts=[]
        if w.filter:
            start,end,terms,exclude,either,fav=w.filter
            if start or end!='9999':parts.append((start or '不限')+' 至 '+(end if end!='9999' else '不限'))
            words=['（'+' 或 '.join(t)+'）' if isinstance(t,tuple) else t for t in terms]
            if words:parts.append((' 或 ' if either else ' + ').join(words))
            if exclude:parts.append('排除 '+'、'.join(exclude))
            if fav:parts.append('已收藏')
            parts.insert(0,getattr(w,'filterSource','') or 'AI 搜索')
        elif w.searching and not w.cancel.is_set():
            parts.append('AI 正在解析，暂时显示当前图库')
        elif w.searchError:parts.append(w.searchError+'，按 Enter 重试')
        elif w.composing:
            parts.append('按 Enter 或点击「AI 搜索」解析条件 · 当前视图已保留')
        elif w.search.text().strip():
            parts.append('关键词 · '+w.search.text().strip())
        if count is not None and (w.filter or w.search.text().strip() and not w.composing):
            parts.append(f'找到 {count} 张' if count else '没有匹配照片')
        if w.quick:parts.append(w.quick)
        if w.hue>=0:parts.append(w.hueMenu.text())
        self.setVisible(bool(parts))
        self.summary.setToolTip('   ·   '.join(parts))
        self.render_text()

    def render_text(self):
        self.summary.setText(self.summary.fontMetrics().elidedText(self.summary.toolTip(),Qt.ElideRight,max(10,self.summary.width())))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.render_text()
