"""Visual search and grouping controls."""
from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import *
from widgets import Choice,row,label,button
import similarity
from pathlib import Path

def start(w):
    if w.busy:
        w.status.setText('请等当前任务结束后再查找相似照片')
        return
    d=QDialog(w)
    d.setWindowTitle('相似照片')
    v=QVBoxLayout(d)
    v.setContentsMargins(24,24,24,24)
    v.setSpacing(16)
    d.setMinimumWidth(570)
    ids=w.ids()
    ref=ids[0] if len(ids)==1 and w.nav.currentRow()!=8 else None
    v.addWidget(label('相似照片','pageTitle'))
    scope=Choice()
    if ref:scope.addItem('以图搜图   ·   '+Path(w.lib.photo(ref)['path']).name,ref)
    scope.addItem('在整个图库中分组',None)
    threshold=Choice()
    threshold.addItems(['宽松','均衡','严格'])
    threshold.setCurrentIndex(1)
    for title,ctrl in [('范围',scope),('相似程度',threshold)]:row(v,label(title),ctrl)
    v.addWidget(label('按配色与构图查找相似画面。首次索引可能耗时较长，进度会保存在本机。只展示结果，不会改动原图。','muted'))
    row(v,None,button('取消',d.reject),button('开始查找',d.accept,'primary'))
    action=d.exec()
    if not action:return
    pid=scope.currentData()
    cutoff=[.85,.94,.985][threshold.currentIndex()]
    def scan():
        def report(n,total):
            w.progress.emit(f'正在建立索引   {n} / {total}' if n<total else '正在计算相似度…')
            w.advanced.emit(n,total)
        groups,skipped=similarity.compare(w.lib,pid,cutoff,w.cancel,report)
        if w.cancel.is_set():return '已停止，已完成的索引会保留'
        w.similarResults=groups
        return f'找到 {len(groups)} 组相似照片 · 跳过 {skipped} 张'
    w.run(scan)
    w.pause.hide()

def results(w,groups):
    d=QDialog(w)
    d.setWindowTitle('相似照片')
    d.resize(914,620)
    v=QVBoxLayout(d)
    v.setContentsMargins(24,24,24,24)
    v.setSpacing(16)
    hint=label('相似度仅供对照，不代表文件相同。','muted')
    hint.setWordWrap(False)
    row(v,label('相似照片','pageTitle'),None,hint)
    split=QHBoxLayout()
    v.addLayout(split,1)
    left=QListWidget()
    left.setFixedWidth(166)
    left.setStyleSheet('QListWidget::item { padding: 10px 8px; border-radius: 8px; }')
    split.setSpacing(14)
    left.addItems([f'第 {i} 组     {len(g)} 张' for i,g in enumerate(groups,1)])
    right=QListWidget()
    right.setViewMode(QListView.IconMode)
    right.setResizeMode(QListView.Adjust)
    right.setMovement(QListView.Static)
    right.setSelectionMode(QAbstractItemView.ExtendedSelection)
    right.setGridSize(QSize(204,166))
    right.setStyleSheet('QListWidget::item { border-radius: 8px; padding: 4px; }')
    right.setIconSize(QSize(184,122))
    split.addWidget(left)
    split.addWidget(right,1)
    def show(j):
        if j<0:return
        right.clear()
        for k,(r,score) in enumerate(groups[j]):
            title='参考图' if not k else f'{score:.3f}'
            item=QListWidgetItem(QIcon(str(w.lib.cache/(r['h']+'.jpg'))),title+'   '+Path(r['path']).name[:14])
            item.setData(Qt.UserRole,r['id'])
            item.setToolTip(r['path'])
            right.addItem(item)
    left.currentRowChanged.connect(show)
    left.setCurrentRow(0)
    row(v,button('关闭',d.reject),None,button('全选此组',right.selectAll),button('在图库选中',d.accept,'primary'))
    if d.exec():
        ids={item.data(Qt.UserRole) for item in right.selectedItems()} or {r['id'] for r,_ in groups[left.currentRow()]}
        w.nav.setCurrentRow(0)
        w.filter=None
        w.quick=None
        w.search.clear()
        w.hue=-1
        w.colors()
        w.refresh()
        selected={i for i,r in enumerate(w.grid.rows) if r['id'] in ids}
        if selected:
            w.grid.setCurrentRow(min(selected))
            w.grid.select(selected)
    d.deleteLater()
