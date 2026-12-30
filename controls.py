
"""Studio actions, scalable line icons and keyboard-first command palette."""
from functools import lru_cache
from PySide6.QtCore import Qt, QSize, QEvent
from PySide6.QtGui import QPainter, QIcon, QPixmap, QShortcut
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QDialog, QLineEdit, QListWidget, QListWidgetItem,
    QLabel, QVBoxLayout, QHBoxLayout, QPushButton)

PATHS={
    'close':'M6 6l12 12M6 18L18 6',
    'lock':'M6 10h12q2 0 2 2v8H4v-8q0-2 2-2M8 10V7a4 4 0 1 1 8 0v3M12 14v2',
    'tiles':'M4 3h5q1 0 1 1v5q0 1-1 1H4q-1 0-1-1V4q0-1 1-1 M15 3h5q1 0 1 1v5q0 1-1 1h-5q-1 0-1-1V4q0-1 1-1 M4 14h5q1 0 1 1v5q0 1-1 1H4q-1 0-1-1v-5q0-1 1-1 M15 14h5q1 0 1 1v5q0 1-1 1h-5q-1 0-1-1v-5q0-1 1-1',
    'cards':'M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2 M3 14h18 M7 17.5h7',
    'add':'M12 4v16M4 12h16',
    'minus':'M5 12h14',
    'info':'M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9 M11 11h1v6 M10 17h4 M12 7v.6',
    'filter':'M3 6h18M6 12h12M9 18h6',
    'more':'M5 12a.9 .9 0 1 0 0 .1 M12 12a.9 .9 0 1 0 0 .1 M19 12a.9 .9 0 1 0 0 .1',
    'side':'M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2 M9 4v16',
    'back':'M15 5l-7 7 7 7',
    'forward':'M9 5l7 7-7 7',
    'list':'M9 6h12M9 12h12M9 18h12M3 6l1.3 1.3L6.5 4M3 12l1.3 1.3L6.5 10M3 18l1.3 1.3L6.5 16',
    'tag':'M4 4h9l8 8-9 9-8-8z M8 8h.3',
    'share':'M8 10H5v10h14V10h-3 M12 14V3 M8 7l4-4 4 4',
    'sun':'M16 12a4 4 0 1 1-4-4 4 4 0 0 1 4 4M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1.5 1.5 M17.5 17.5L19 19 M5 19l1.5-1.5 M17.5 6.5L19 5',
    'expand':'M4 10V4h6 M14 4h6v6 M20 14v6h-6 M10 20H4v-6',
    'strip':'M3 6h18v12H3zM9 6v12M15 6v12',
    'wide':'M2 5h20v14H2Z',
    'tall':'M5 2h14v20H5Z',
    'square':'M4 4h16v16H4Z',
    'gallery':'M3 4h18v16H3z M3 16l5-6 5 6 3-3 5 5 M16 8h1',
    'heart':'M12 21 4 13C-3 5 7 0 12 7 17 0 27 5 20 13Z',
    'clock':'M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9 M12 7v5l4 2',
    'tray':'M3 14l3-10h12l3 10v6H3z M3 14h5l2 3h4l2-3h5',
    'check':'M3 4h18v16H3z M7 12l3 3 7-7',
    'star':'M10 4q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9 M19 2v6 M16 5h6',
    'copy':'M9 8h12v13H9z M15 5V3H3v13h3',
    'tree':'M9 3h6v5H9z M12 8v4 M5 16v-4h14v4 M2 16h6v5H2z M16 16h6v5h-6z',
    'bin':'M3 6h18 M9 6V3h6v3 M5 6l1 15h12l1-15 M10 10v7 M14 10v7',
    'folder':'M2 19V5h8l2 3h10v11z',
    'cube':'M12 2l9 5v10l-9 5-9-5V7z M3 7l9 5 9-5 M12 12v10',
    'sliders':'M4 6h4m4 0h8 M4 12h10m4 0h2 M4 18h4m4 0h8 M8 4h4v4H8z M14 10h4v4h-4z M8 16h4v4H8z',
    'panel':'M3 4h18v16H3z M14 4v16',
    'moon':'M20 15A9 9 0 0 1 9 3 9 9 0 1 0 20 15Z',
    'focus':'M3 9V4h6 M15 4h6v5 M3 15v5h6 M15 20h6v-5 M9 9h6v6H9z',
    'find':'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6',
    'masonry':'M3 3h7v11H3z M14 3h7v6h-7z M14 13h7v8h-7z M3 18h7v3H3z',
    'grid':'M3 4h11v6H3z M18 4h3v6h-3z M3 14h5v6H3z M12 14h9v6h-9z',
    'mark':'M12 2L22 12 12 22 2 12Z M12 7L17 12 12 17 7 12Z',
}
NAV=['gallery','heart','clock','tray','check','star','copy','tree','bin']

@lru_cache(maxsize=96)
def icon(name,dark=True,blue=False,tint=None):
    color=('#b4a3ff' if dark else '#6855dc') if blue else ('#e4e4ec' if dark else '#50515f')
    if tint:color=tint
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[name]}" fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    out=QPixmap(48,48)
    out.fill(Qt.transparent)
    p=QPainter(out)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    out.setDevicePixelRatio(2)
    return QIcon(out)

def update_icons(window):
    dark=window.cfg['dark']
    window.setWindowIcon(icon('mark',dark,True))
    window.nav.viewport().update()
    window.searchIcon.setIcon(icon('find',dark))
    for b in window.findChildren(QPushButton):
        if b.property('symbol'):
            b.setIcon(icon(b.property('symbol'),dark,b.isChecked(),tint='#ffffff' if b.objectName()=='primary' else None))

def score(query,text):
    """Prefer literal prefixes, then compact ordered subsequences."""
    q=''.join(query.lower().split())
    s=text.lower()
    if not q:return 0
    start=s.find(q)
    if start>=0:return start
    end=-1
    for char in q:
        end=s.find(char,end+1)
        if end<0:return None
    return 100+end

class Commands(QDialog):
    def __init__(self,w):
        super().__init__(w,Qt.Dialog|Qt.FramelessWindowHint)
        self.setObjectName('commands')
        self.setFixedSize(580,435)
        self.action=None
        self.items=[
            ('find','搜索图库','Ctrl+F',w.search.setFocus),
            ('gallery','添加照片或文件夹','',w.choose),
            ('panel','显示或隐藏导航栏','Ctrl+\\',w.sidebar),
            ('panel','照片详情','Ctrl+I',w.inspect),
            ('focus','专注预览','Space',w.focusphoto),
            ('grid','切换等高网格与瀑布流','',w.mode),
            ('moon','切换深浅主题','',w.toggle),
            ('cube','模型管理','',lambda:w.settings(True)),
            ('clock','整理记录','',w.history),
            ('clock','任务中心','Ctrl+J',w.task_center),
            ('tree','新建分类','',w.create),
            ('sliders','分类快捷键','',w.bindkeys),
            ('sliders','设置','',w.settings)]
        from sidebar import VIEWS
        self.items.extend((name,VIEWS[i],'视图',lambda i=i:w.nav.setCurrentRow(i))
                          for i,name in enumerate(NAV+['wide','tall','square','star']) if i!=7)
        can_assign=bool(w.grid.selected) and w.nav.currentRow()!=8
        for c in w.paths:
            self.items.append(('folder',c,'打开分类',lambda c=c:w.openalbum(c)))
            if can_assign:
                self.items.append(('tree','归入 '+c,'仅图库',lambda c=c:w.classify(c)))
        self.dark=w.cfg['dark']
        v=QVBoxLayout(self)
        v.setContentsMargins(16,16,16,14)
        self.field=QLineEdit(placeholderText='输入命令、分类路径或搜索词')
        self.field.addAction(icon('find',self.dark),QLineEdit.LeadingPosition)
        self.field.setClearButtonEnabled(True)
        self.list=QListWidget()
        self.list.setFocusPolicy(Qt.NoFocus)
        v.addWidget(self.field)
        v.addWidget(self.list)
        v.addWidget(QLabel('↑ ↓  选择      Enter  执行      Esc  关闭',objectName='muted'))
        self.field.installEventFilter(self)
        self.field.textChanged.connect(self.filter)
        self.field.returnPressed.connect(self.choose)
        self.list.itemClicked.connect(lambda _:self.choose())
        self.filter('')

    def filter(self,q):
        self.list.clear()
        ranked=[]
        for i,item in enumerate(self.items):
            n=score(q,item[1]+' '+item[2])
            if n is not None:ranked.append((n,i,item))
        self.matches=[item for _,_,item in sorted(ranked)]
        if q.strip():self.matches.append(('find','在图库中搜索「'+q+'」','',lambda:self.parent().search.setText(q)))
        for key,title,hint,_ in self.matches:
            entry=QListWidgetItem(icon(key,self.dark),title+('     ·     '+hint if hint else ''))
            entry.setSizeHint(QSize(510,36))
            self.list.addItem(entry)
        self.list.setCurrentRow(0)

    def eventFilter(self,obj,event):
        if obj is self.field and event.type()==QEvent.KeyPress and event.key() in (Qt.Key_Up,Qt.Key_Down):
            self.list.setCurrentRow((self.list.currentRow()+(1 if event.key()==Qt.Key_Down else -1))%self.list.count())
            return True
        return super().eventFilter(obj,event)

    def choose(self):
        if self.list.currentRow()>=0:
            self.action=self.matches[self.list.currentRow()][3]
            self.accept()
