"""Inline guidance anchored to the real gallery controls."""
from pathlib import Path
import threading,tempfile
from PySide6.QtCore import Signal,Qt
from PySide6.QtWidgets import QFrame,QHBoxLayout,QSizePolicy,QApplication
from widgets import button,label
import vision

def check_root(path):
    if not path or not Path(path).is_absolute() or not Path(path).is_dir():
        raise ValueError('请选择已存在的归档文件夹。')
    try:
        with tempfile.TemporaryFile(dir=path):pass
    except OSError as exc:
        raise ValueError('目录不可写，请选择其他文件夹。') from exc

def offline_help():
    if vision.ollama_executable():return '已安装 Ollama，请从开始菜单打开，或点击「一键配置」启动。'
    return '未连接 Ollama。点击「官方下载与安装」获取 Windows 安装程序，安装后打开 Ollama，再点「刷新」。'

class Guide(QFrame):
    detected=Signal(int,object,str)
    def __init__(self,w,layout):
        super().__init__(objectName='card')
        self.w=w
        self.targets=[w.manageModels,w.openSettings,w.photoImport]
        self.step=-1
        self.manual=False
        self.generation=0
        line=QHBoxLayout(self)
        line.setContentsMargins(12,7,10,7)
        self.count=label('','strong')
        self.note=label('')
        self.note.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.skip=button('跳过',self.advance,'link')
        line.addWidget(self.count)
        line.addWidget(self.note,1)
        line.addWidget(self.skip)
        line.addWidget(button('稍后',self.dismiss,'link'))
        layout.insertWidget(1,self)
        self.hide()
        self.detected.connect(self.ready)

    def highlight(self,index,text=''):
        if self.step>=0:self.targets[self.step].setStyleSheet(self.previous)
        self.step=index
        if index<0:
            self.hide()
            return
        if index<2 and self.w.side.isHidden():self.w.sidebar()
        target=self.targets[index]
        self.previous=target.styleSheet()
        target.setStyleSheet('QPushButton {border:2px solid #9078ff; border-radius:8px;}')
        self.count.setText(f'快速上手  {index+1}/3')
        self.note.setText(text)
        self.show()
        if not QApplication.activeModalWidget():target.setFocus(Qt.OtherFocusReason)

    def begin(self,manual=False):
        self.manual=manual
        self.generation+=1
        serial=self.generation
        self.highlight(0,'正在检测本机 Ollama 和视觉模型…')
        def probe():
            try:rows,message=vision.inventory(),''
            except vision.Offline:rows,message=[],offline_help()
            except Exception:rows,message=[],'检测失败，请打开「模型管理」重新检测。'
            try:self.detected.emit(serial,rows,message)
            except RuntimeError:pass
        threading.Thread(target=probe,daemon=True).start()

    def ready(self,serial,rows,message):
        if serial!=self.generation or self.step!=0:return
        w=self.w
        chosen=vision.select_local(rows,w.cfg['model'])
        if not chosen:
            self.note.setText('打开「模型管理」。'+(message or '未找到可用视觉模型，请检查本机列表或按需下载 '+vision.DEFAULT+'。'))
            return
        if self.manual:
            self.note.setText('打开「模型管理」查看本机视觉模型，保存或跳过后进入归档设置。')
            return
        w.cfg['model']=chosen
        w.save()
        tip='已选 '+chosen+'。'
        if not any(r['name']==vision.DEFAULT and r['vision'] for r in rows):
            tip+='可在「模型管理」下载推荐的 4B 模型。'
        self.advance(tip)

    def advance(self,tip=''):
        self.generation+=1
        if self.step==0:
            needs_directory=self.manual
            if not needs_directory:
                try:check_root(self.w.cfg['root'])
                except (OSError,ValueError):needs_directory=True
            if needs_directory:
                self.highlight(1,tip+'打开「设置」选择归档目录，保存时不会移动照片。')
                return
        if self.step in (0,1) and (self.manual or not self.w.lib.rows('select 1 from photos limit 1')):
            self.before_import=self.w.lib.rows('select coalesce(max(id),0) n from photos')[0]['n']
            self.highlight(2,tip+'点击「导入」选择照片或文件夹，默认保留原图。')
        else:self.dismiss()

    def dismiss(self):
        self.generation+=1
        self.highlight(-1)
        self.w.status.setText('可在「设置 → 外观」重新打开快速上手。')
