"""Read-only discovery. Model downloads require a separate confirmation."""
import threading
from PySide6.QtCore import Signal,Qt
from PySide6.QtWidgets import QTableWidget,QTableWidgetItem,QAbstractItemView,QHeaderView,QLineEdit
from widgets import label,button,row
from onboarding import offline_help
import vision

# Curated exact library tags. Local installation and capabilities come from Ollama.
RECOMMENDED=(vision.DEFAULT,'qwen3-vl:2b','qwen3-vl:8b','gemma3:4b','gemma3:12b',
             'llava:7b','minicpm-v:8b','llama3.2-vision:11b')

class Recommendations(QTableWidget):
    def __init__(self,layout,library,model,website):
        super().__init__(len(RECOMMENDED),3)
        self.library=library
        self.model=model
        self.search=QLineEdit(placeholderText='搜索常用视觉模型，如 qwen、4b')
        self.search.setClearButtonEnabled(True)
        row(layout,self.search,website)
        self.setHorizontalHeaderLabels(['本地视觉模型','来源','本机状态'])
        self.verticalHeader().hide()
        self.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        self.setColumnWidth(2,145)
        self.setMinimumHeight(145)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for i,name in enumerate(RECOMMENDED):
            for j,value in enumerate((name,'默认推荐' if name==vision.DEFAULT else '官方库','检测中')):
                self.setItem(i,j,QTableWidgetItem(value))
        self.cellClicked.connect(self.pick)
        self.cellActivated.connect(self.pick)
        self.search.textChanged.connect(self.filter)
        library.inventoryChanged.connect(self.sync)
        model.currentTextChanged.connect(self.mark)
        layout.addWidget(self,1)
        self.sync()

    def sync(self):
        for i,name in enumerate(RECOMMENDED):
            state='已安装' if self.library.is_installed(name) else '可下载'
            self.item(i,2).setText(state if self.library.online else '待连接 Ollama')
        self.filter()

    def filter(self):
        words=self.search.text().casefold().split()
        for i,name in enumerate(RECOMMENDED):
            text=' '.join([name,self.item(i,1).text(),self.item(i,2).text()])
            self.setRowHidden(i,not all(word in text for word in words))
        self.mark(self.model.currentText())

    def mark(self,name):
        self.clearSelection()
        if name in RECOMMENDED:
            index=RECOMMENDED.index(name)
            if not self.isRowHidden(index):self.selectRow(index)

    def pick(self,i,column):
        self.model.setCurrentText(RECOMMENDED[i])

class LocalModels(QTableWidget):
    loaded=Signal(int,object,str)
    inventoryChanged=Signal()
    def __init__(self,layout,selector,recommend):
        super().__init__(0,4)
        self.selector=selector
        self.preferred=selector.currentText()
        self.recommend=recommend
        self.valid=set()
        self.installed=set()
        self.online=False
        self.serial=0
        self.setHorizontalHeaderLabels(['本机模型','大小','量化','视觉能力'])
        self.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        self.verticalHeader().hide()
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setMinimumHeight(100)
        self.search=QLineEdit(placeholderText='搜索本机模型、量化或状态')
        self.search.textChanged.connect(self.filter)
        row(layout,self.search,button('刷新',self.refresh))
        layout.addWidget(self,1)
        self.hint=label('','muted')
        layout.addWidget(self.hint)
        self.cellClicked.connect(self.pick)
        self.cellActivated.connect(self.pick)
        self.loaded.connect(self.render)
        self.refresh()

    def is_installed(self,name):
        return name in self.installed or name+':latest' in self.installed

    def pick(self,i,column):
        name=self.item(i,0).text()
        if name in self.valid:self.selector.setCurrentText(name)
        elif name==vision.DEFAULT and self.item(i,3).text()=='未安装':self.recommend()
        else:self.hint.setText(self.item(i,3).toolTip() or '请选择支持视觉的本机模型。')

    def filter(self):
        query=self.search.text().strip().casefold()
        for i in range(self.rowCount()):
            self.setRowHidden(i,query not in ' '.join(self.item(i,j).text() for j in range(4)).casefold())

    def refresh(self):
        self.serial+=1
        serial=self.serial
        self.hint.setText('正在检查本机服务与模型能力…')
        def probe():
            try:items,error=vision.inventory(),''
            except vision.Offline:items,error=[],offline_help()
            except Exception as exc:items,error=[],'无法读取本机列表，请刷新重试。'+str(exc)
            try:self.loaded.emit(serial,items,error)
            except RuntimeError:pass
        threading.Thread(target=probe,daemon=True).start()

    def render(self,serial,items,error):
        if serial!=self.serial:return
        self.online=not error
        self.installed={x['name'] for x in items}
        self.valid={x['name'] for x in items if x['vision']}
        self.setRowCount(0)
        self.inventoryChanged.emit()
        if error:
            self.hint.setText(error)
            return
        preferred=vision.select_local(items,self.selector.currentText() or self.preferred)
        self.selector.clear()
        self.selector.addItems(sorted(self.valid))
        self.selector.setCurrentText(preferred)
        missing=not any(x['name']==vision.DEFAULT for x in items)
        if missing:items=items+[dict(name=vision.DEFAULT,missing=True,error='')]
        for i,x in enumerate(items):
            self.insertRow(i)
            state=('未安装' if x.get('missing') else '不可用' if x['error'] else
                   '已装 · 视觉' if x['vision'] else '已装 · 非视觉')
            size=f"{x['size']/1e9:.2f} GB" if x.get('size') else '—'
            for j,val in enumerate((x['name'],size,x.get('quant') or '—',state)):
                cell=QTableWidgetItem(val)
                cell.setToolTip(x['error'] or (val if not j else ''))
                self.setItem(i,j,cell)
        self.filter()
        self.hint.setText(f'已连接 · {len(self.valid)} 个视觉模型。'+
            ('推荐 '+vision.DEFAULT+' 尚未安装，可点击该行前往下载。' if missing else '点击视觉模型行选择，保存后生效。'))
