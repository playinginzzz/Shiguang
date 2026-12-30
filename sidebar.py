"""Scrollable navigation and library-wide counts. No file operations."""
import json
from PySide6.QtCore import Qt,QSize,Signal,QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QStyledItemDelegate,QStyle,QTreeWidgetItem,QWidget,QAbstractItemView,QMenu
from canvas import DropTree
from controls import icon,NAV
from catalog_details import identified

VIEWS=['全部照片','我的收藏','最近导入','未分类','待确认','新分类建议','重复照片','智能分类','回收站 · 待删','横向照片','纵向照片','方形照片','未识别']
KEY=Qt.UserRole+1
COUNT=KEY+1
SYMBOL=KEY+2

def legacy_categories(row,allowed):
    # Read the legacy "filename [JSON categories]" note without changing the index.
    if not row['locked'] or row['album'] or row['cat']:return ()
    try:
        values=json.loads(row['note'][row['note'].rindex(' [')+1:])
    except (TypeError,ValueError):return ()
    if not isinstance(values,list):return ()
    return tuple(dict.fromkeys(v for v in values if isinstance(v,str) and v in allowed))

def orientation(r):
    w,h=map(int,r['size'].split('×'))
    return 9 if w>h else 10 if w<h else 11

def memberships(r,hashes):
    if r['trash']:
        yield 8
        return
    yield 0
    if r.get('recent'):yield 2
    yield orientation(r)
    if r['fav']:yield 1
    if not (identified(r) or r['locked']) and r['state']!='重复':yield 12
    if not r.get('protected'):
        if r['state'] in ('待确认','异常'):yield 4
        if r['state']=='新分类':yield 5
    if hashes[r['h']]>1 or r['state']=='重复':yield 6
    category=r['album'] or r['cat']
    if not category and not r.get('legacy'):yield 3
    for name in r.get('legacy',()):yield 'cat:'+name
    while category:
        yield 'cat:'+category
        category=category.rpartition('/')[0]
    if len(r['taken'])>=7:
        yield 'date:'+r['taken'][:7]
        yield 'date:'+r['taken'][:4]
    yield 'src:'+r['source']

class Entry(QStyledItemDelegate):
    def sizeHint(self,opt,index):
        return QSize(100,39 if index.data(KEY) is None else 33)

    def paint(self,p,opt,index):
        p.save()
        tree=self.parent()
        dark=tree.window().cfg['dark']
        active=index.data(KEY)==tree.key or tree.drop_target==index.data(Qt.UserRole) and bool(tree.drop_target)
        section=index.data(KEY) is None
        rect=opt.rect.adjusted(0,2,-4,-2)
        p.setRenderHint(p.RenderHint.Antialiasing)
        p.setPen(Qt.NoPen)
        if active or opt.state & QStyle.State_MouseOver:
            p.setBrush(QColor(('#393457' if dark else '#eae6ff') if active else ('#302f42' if dark else '#f7f6fc')))
            p.drawRoundedRect(rect,9,9)
        font=opt.font
        font.setPixelSize(13 if section else 14)
        font.setBold(section or active)
        p.setFont(font)
        ink=QColor('#b4a8ff' if dark else '#6353dc')
        normal=QColor('#dbd9ec' if dark else '#484858')
        muted=QColor('#aaa7ba' if dark else '#787887')
        p.setPen(ink if active else muted if section else normal)
        rect.adjust(8,0,-8,0)
        symbol=index.data(SYMBOL)
        if symbol:
            icon(symbol,dark,active).paint(p,rect.left(),rect.center().y()-8,16,16)
            rect.adjust(24,0,0,0)
        count=index.data(COUNT)
        if count:
            p.save()
            font.setPixelSize(12)
            font.setBold(active)
            p.setFont(font)
            width=max(29,p.fontMetrics().horizontalAdvance(str(count))+14)
            badge=rect.adjusted(rect.width()-width,6,0,-6)
            p.setPen(Qt.NoPen)
            p.setPen(ink if active else muted)
            p.drawText(badge,Qt.AlignCenter,str(count))
            p.restore()
            rect.adjust(0,0,-width-5,0)
        p.drawText(rect,Qt.AlignVCenter|Qt.AlignLeft,p.fontMetrics().elidedText(index.data(),Qt.ElideRight,max(0,rect.width())))
        p.restore()

class Navigation(DropTree):
    changed=Signal()
    def __init__(self,w):
        super().__init__()
        self.owner=w
        self.drop_target=None
        self.key=0
        self.nodes={}
        self.signature=None
        self.closed=set(w.cfg.get('collapsed',['照片方向','拍摄时间','照片来源']))
        self.setHeaderHidden(True)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setExpandsOnDoubleClick(False)
        self.setIndentation(12)
        self.setMouseTracking(True)
        self.setItemDelegate(Entry(self))
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.options)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setAcceptDrops(True)
        self.dropped.connect(w.classify)
        self.itemClicked.connect(self.select_entry)
        self.itemCollapsed.connect(lambda n:self.remember(n,True))
        self.itemExpanded.connect(lambda n:self.remember(n,False))
        QTimer.singleShot(0,lambda:self.verticalScrollBar().setValue(w.cfg.get('navScroll',0)))

    def options(self,pos,sections=False):
        node=self.itemAt(pos)
        if not sections and node and node.data(0,Qt.UserRole):
            self.owner.album_menu(pos)
            return
        menu=QMenu(self)
        hidden=set(self.owner.cfg.get('hiddenSections',[]))
        items={}
        for i in range(1,self.topLevelItemCount()):
            group=self.topLevelItem(i)
            option=menu.addAction(group.text(0))
            option.setCheckable(True)
            option.setChecked(group.text(0) not in hidden)
            items[option]=group
        chosen=menu.exec(self.viewport().mapToGlobal(pos))
        if chosen not in items:return
        group=items[chosen]
        hidden.symmetric_difference_update([group.text(0)])
        self.owner.cfg['hiddenSections']=sorted(hidden)
        self.apply_visibility()
        if self.root_of(self.nodes[self.key]).isHidden():
            self.setCurrentRow(0)

    def root_of(self,node):
        while node.parent():node=node.parent()
        return node

    def apply_visibility(self):
        for i in range(1,self.topLevelItemCount()):
            group=self.topLevelItem(i)
            group.setHidden(group.text(0) in self.owner.cfg.get('hiddenSections',[]))

    def remember(self,node,closed):
        token=node.data(0,KEY) or node.text(0)
        (self.closed.add if closed else self.closed.discard)(token)
        self.owner.cfg['collapsed']=sorted(self.closed,key=str)

    def keyPressEvent(self,e):
        if e.key() in (Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space) and self.currentItem():
            self.select_entry(self.currentItem())
        else:super().keyPressEvent(e)

    def select_entry(self,node,*_):
        key=node.data(0,KEY)
        if key is None:
            node.setExpanded(not node.isExpanded())
        elif key==7:self.setCurrentRow(5)
        elif str(key).startswith('cat:'):self.owner.openalbum(key[4:])
        else:self.setCurrentRow(key)

    def currentRow(self):
        return self.key if isinstance(self.key,int) else 7 if self.key.startswith('cat:') else -1

    def setCurrentRow(self,k):
        if k==7:k='cat:'+self.owner.active if self.owner.active else 5
        self.key=k
        node=self.nodes.get(k)
        if node:
            self.root_of(node).setHidden(False)
            self.setCurrentItem(node)
            self.scrollToItem(node)
        self.changed.emit()

    def sync(self,counts,cats):
        w=self.owner
        if self.currentRow()==7:self.key='cat:'+w.active
        dates=sorted((k for k in counts if str(k).startswith('date:') and len(k)==12),reverse=True)
        sources=sorted(k for k in counts if str(k).startswith('src:'))
        pins=w.cfg.get('pinnedAlbums',[])
        legacy=sorted(key[4:] for key in counts if str(key).startswith('cat:') and key[4:] not in cats)
        signature=(cats,legacy,list(pins),dict(w.cfg['keys']),dates,sources)
        if signature!=self.signature:
            pos=self.verticalScrollBar().value()
            self.signature=signature
            self.blockSignals(True)
            self.clear()
            self.nodes={}
            w.albumNodes={}
            def entry(parent,title,key=None,symbol=None):
                n=QTreeWidgetItem(parent,[title])
                n.setToolTip(0,title)
                if key is not None:
                    self.nodes[key]=n
                    n.setData(0,KEY,key)
                if symbol:n.setData(0,SYMBOL,symbol)
                n.setExpanded((key if key is not None else title) not in self.closed)
                return n
            def section(name):return entry(self,name)
            def views(parent,items):
                for i in items:entry(parent,VIEWS[i],i,(NAV+['wide','tall','square','star'])[i])
            views(section('照片图库'),[0,1,2])
            views(section('照片方向'),[9,10,11])
            self.nodes[2].setToolTip(0,'按入库顺序显示最近 100 张照片')
            group=section('内容类别')
            for c in sorted(cats,key=lambda x:(x.count('/'),x not in pins)):
                parent,_,name=c.rpartition('/')
                shortcut=next((j for j,x in w.cfg['keys'].items() if x==c),'')
                n=entry(w.albumNodes.get(parent,group),('★ ' if c in pins else '')+name+('   '+shortcut if shortcut else ''),'cat:'+c,'folder')
                n.setData(0,Qt.UserRole,c)
                w.albumNodes[c]=n
            for name in legacy:
                n=entry(group,name,'cat:'+name,'folder')
                n.setToolTip(0,name+' · 只读类别')
            if not cats and not legacy:entry(group,'暂无分类')
            group=section('拍摄时间')
            for key in dates:
                year=key[:9]
                if year not in self.nodes:entry(group,year[5:]+' 年',year)
                entry(self.nodes[year],key[5:],key,'clock')
            group=section('照片来源')
            for key in sources:entry(group,key[4:] or '未知来源',key,'cube')
            views(section('智能管理'),[12,3,4,5,6,8])
            if self.key not in self.nodes:self.key=0
            self.setCurrentItem(self.nodes[self.key])
            self.apply_visibility()
            self.blockSignals(False)
            self.doItemsLayout()
            self.verticalScrollBar().setValue(pos)
        if self.key not in self.nodes:self.key=0
        for key,node in self.nodes.items():
            if node.data(0,COUNT)!=counts[key]:node.setData(0,COUNT,counts[key])
        self.viewport().update()

class WidthGrip(QWidget):
    def __init__(self,w):
        super().__init__()
        self.owner=w
        self.setFixedWidth(5)
        self.setCursor(Qt.SplitHCursor)
        self.setToolTip('拖动调整导航栏宽度')

    def mousePressEvent(self,e):
        self.origin=e.globalPosition().x()-self.owner.side.width()

    def mouseMoveEvent(self,e):
        if e.buttons() & Qt.LeftButton:
            width=max(208,min(360,int(e.globalPosition().x()-self.origin)))
            self.owner.side.setFixedWidth(width)
            self.owner.cfg['navWidth']=width
