"""Settings pages with pending edits isolated from saved preferences."""
from pathlib import Path
from PySide6.QtCore import Qt,QUrl,QTimer
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import *
from widgets import Choice,Switch,row,label,button
import vision
from onboarding import check_root
from model_library import LocalModels,Recommendations

def preferences(w,models):
    d=QDialog(w)
    d.setWindowTitle('模型管理' if models else '设置')
    d.resize(760,630 if models else 550)
    reopen=False
    if models and w.guide.step==0:w.guide.generation+=1
    outer=QVBoxLayout(d)
    outer.setContentsMargins(0,0,0,0)
    scroll=QScrollArea()
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setWidgetResizable(True)
    body=QWidget()
    scroll.setWidget(body)
    outer.addWidget(scroll)
    main=QVBoxLayout(body)
    footer=QVBoxLayout()
    footer.setContentsMargins(22,4,22,12)
    outer.addLayout(footer)
    main.setContentsMargins(26,24,26,22)
    main.setSpacing(16)
    row(main,label(d.windowTitle(),'pageTitle'),None,label('拾光   /   3.2','muted'))
    tabs=QTabWidget()
    main.addWidget(tabs,1)
    fields={}
    def page(title):
        panel=QWidget()
        tabs.addTab(panel,title)
        layout=QVBoxLayout(panel)
        layout.setContentsMargins(0,5,0,5)
        layout.setSpacing(14)
        return layout
    def field(layout,key,title,choices=None,select=None):
        if choices:
            edit=Choice()
            edit.addItems(choices)
            edit.setCurrentText(w.cfg[key])
        else:edit=QLineEdit(w.cfg[key])
        fields[key]=edit
        def browse():
            path=QFileDialog.getExistingDirectory(d,title) if select=='dir' else QFileDialog.getOpenFileName(d,title,'',select)[0]
            if path:edit.setText(path)
        h=QHBoxLayout()
        layout.addLayout(h)
        caption=label(title)
        caption.setFixedWidth(116)
        h.addWidget(caption)
        h.addWidget(edit,1)
        if select:h.addWidget(button('浏览',browse))
        return edit
    def summary(layout,title,desc):
        card=QFrame(objectName='card')
        stack=QVBoxLayout(card)
        stack.setContentsMargins(20,16,20,16)
        stack.addWidget(label(title,'title'))
        stack.addWidget(label(desc,'muted'))
        layout.addWidget(card)
    def data():
        cfg=w.cfg.copy()
        for key,x in fields.items():
            cfg[key]=x.currentText() if isinstance(x,QComboBox) else x.text().strip()
        if models:
            cfg['engine']='Ollama'
            cfg['autostart']=auto.isChecked()
        else:
            cfg['dark']=dark.isChecked()
            cfg['reduceMotion']=motion.isChecked()
        return cfg
    if models:
        server=page('Ollama')
        downloads=page('模型下载')
        selector=field(server,'model','视觉模型',[w.cfg['model']])
        selector.setEditable(False)
        selector.setInsertPolicy(QComboBox.NoInsert)
        auto=Switch('识别或搜索时自动启动本机 Ollama')
        auto.setChecked(w.cfg['autostart'])
        workers=field(server,'workers','批量请求上限',['自动','1','2','3','4'])
        workers.setToolTip('自动：至少 32 张待识别时用合成图测吞吐。手动上限仍受可用资源限制。')
        server.addWidget(auto)
        result={}
        def configure():
            cfg=data()
            def task():
                names,message=vision.setup_ollama(cfg,w.progress.emit,w.cancel)
                result['names']=names
                return message
            start(task,'正在检测本机 Ollama…')
        connect_button=button('一键配置',configure,'primary')
        connect_button.setToolTip('连接或启动 127.0.0.1:11434，检测视觉模型并用合成图测试当前或推荐模型')
        website=button('官方下载与安装',lambda:QDesktopServices.openUrl(QUrl('https://ollama.com/download/windows')))
        row(server,connect_button,website,None)
        server.addWidget(label('仅连接本机 127.0.0.1:11434。推荐 Qwen3-VL 4B 批量识图，设备由 Ollama 分配。','muted'))
        def recommend():
            model.setCurrentText(vision.DEFAULT)
            tabs.setCurrentIndex(1)
        library=LocalModels(server,selector,recommend)
        if w.guide.step==0:connect_button.setFocus()
        downloads.addWidget(label('选择下方常用模型，或输入完整名称。下载可能占用数 GB，确认后由本机 Ollama 下载。','muted'))
        model=Choice()
        model.setEditable(True)
        model.addItems(list(dict.fromkeys([vision.DEFAULT,w.cfg['model'],'qwen3-vl:8b'])))
        model.setInsertPolicy(QComboBox.NoInsert)
        model.setMinimumWidth(300)
        model.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        catalogue=Recommendations(downloads,library,model,button('完整官方目录 ↗',
            lambda:QDesktopServices.openUrl(QUrl('https://ollama.com/search?c=vision'))))
        def download():
            name=model.currentText().strip()
            if w.busy:return
            if library.is_installed(name):
                feedback.setText('该模型已安装，请在本机列表中选择。')
                return
            try:vision.validate_name(name)
            except ValueError as exc:
                feedback.setText(str(exc))
                return
            box=QMessageBox(QMessageBox.Question,'确认下载',f'通过本机 Ollama 下载 {name}？下载可能占用数 GB 空间。',parent=d)
            yes=box.addButton('确认下载',QMessageBox.AcceptRole)
            box.setDefaultButton(box.addButton('取消',QMessageBox.RejectRole))
            box.exec()
            if box.clickedButton() is yes:
                def task():
                    message=vision.pull(name,w.progress.emit,w.cancel)
                    if not w.cancel.is_set():result['downloaded']=name
                    return message
                start(task,'正在准备下载…')
        pull_button=button('开始下载',download,'primary')
        row(downloads,model,pull_button)
        def installed_state(*_):
            installed=library.is_installed(model.currentText().strip())
            pull_button.setEnabled(library.online and not installed)
            pull_button.setText('已安装' if installed else '开始下载' if library.online else '请先连接')
        model.currentTextChanged.connect(installed_state)
        library.inventoryChanged.connect(installed_state)
        installed_state()
        network=label(vision.network_hint(),'muted')
        downloads.addWidget(network)
        def proxy_launch():
            if w.busy:return
            proxy,ok=QInputDialog.getText(d,'仅本次启动使用代理',
                '仅当本机 Ollama 未运行时，给新启动的服务传入 HTTPS_PROXY。\n不会更改系统设置或重启已有服务。请输入可信地址（协议、主机和端口，不含密码）。')
            if not ok or not proxy.strip():return
            def task():
                vision.connect(temporary_proxy=proxy.strip())
                result['connected']=True
                return '已连接本机 Ollama。已有服务会沿用原配置，未被重启。'
            start(task,'正在连接本机 Ollama…')
        launch=button('服务未启动？使用临时代理启动',proxy_launch,'link')
        def update_network():
            network.setText(vision.network_hint())
            launch.setVisible(not library.online)
        library.inventoryChanged.connect(update_network)
        row(downloads,launch,None)
        update_network()
        def test():
            if w.busy:return
            cfg=data()
            cfg['_cancel']=w.cancel
            start(lambda:vision.test_model(cfg['model'],cfg),'正在识别测试图…')
        feedback=label('测试使用合成图，不会读取图库。','muted')
        feedback.setTextInteractionFlags(Qt.TextSelectableByMouse)
        footer.addWidget(feedback)
        testing=button('测试识别',test)
        testing.setEnabled(not w.busy)
        def cancel_setup():
            w.cancel.set()
            abort.setEnabled(False)
            feedback.setText('正在取消，请等待当前请求结束…')
        abort=button('取消操作',cancel_setup)
        abort.hide()
        def start(task,message):
            if w.busy:return
            result.clear()
            result['active']=True
            tabs.setEnabled(False)
            save.setEnabled(False)
            testing.setEnabled(False)
            abort.setEnabled(True)
            abort.show()
            feedback.setText(message)
            w.run(task)
            w.pause.hide()
        def progress(message):
            if result.get('active') and not w.cancel.is_set():feedback.setText(message)
        def finished(message):
            testing.setEnabled(True)
            if not result.pop('active',False):return
            tabs.setEnabled(True)
            save.setEnabled(True)
            abort.hide()
            if w.cancel.is_set():
                if tabs.currentIndex()==1:pull_button.setText('重新下载')
                feedback.setText('已取消。可再次点击按钮重试。')
                return
            names=result.get('names')
            if names is not None or 'downloaded' in result or result.get('connected'):library.refresh()
            if names:
                library.valid=set(names)
                selector.clear()
                selector.addItems(names)
                selector.setCurrentIndex(0)
            if 'downloaded' in result:
                library.valid.add(result['downloaded'])
                selector.addItem(result['downloaded'])
                selector.setCurrentText(result['downloaded'])
                tabs.setCurrentIndex(0)
            elif tabs.currentIndex()==1 and not result.get('connected'):
                pull_button.setText('重新下载')
            feedback.setText(message)
        w.progress.connect(progress)
        w.done.connect(finished)
    else:
        look=page('外观')
        storage=page('存储')
        summary(look,'图库外观','浅色使用白色画布，深色降低背景亮度。两种外观使用相同的紫色选中标记。')
        dark=Switch('启用深色模式')
        dark.setChecked(w.cfg['dark'])
        look.addWidget(dark)
        motion=Switch('减少动态效果')
        motion.setChecked(bool(w.cfg.get('reduceMotion')))
        look.addWidget(motion)
        summary(look,'浏览快捷键','Ctrl + 1–4  切换布局     ·     Ctrl + 滚轮  缩放照片     ·     空格  快速预览\nCtrl + I  画面描述与标签     ·     Ctrl + K  快捷操作     ·     Ctrl + J  任务中心')
        def restart():
            nonlocal reopen
            reopen=True
            d.reject()
        row(look,button('重新打开快速上手',restart),None)
        look.addStretch()
        root=field(storage,'root','归档目录',select='dir')
        if w.guide.step==1:
            tabs.setCurrentIndex(1)
            root.setFocus()
            root.setPlaceholderText('点击浏览选择可写文件夹，本次仅保存路径')
            root.setStyleSheet('border:2px solid #9078ff;')
        storage.addWidget(label('预览确认后按「来源 / 标签 / 照片」归档。多级相册取末级标签，默认移动原图，确认前可改为复制。','muted'))
        summary(storage,'图库与缩略图',str(w.home))
        row(storage,button('打开数据目录',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(w.home)))),None)
        storage.addWidget(label('如果照片移到了新目录，选择原目录与新目录进行重连。只更新内容指纹一致的失联记录，不移动或复制照片。'))
        row(storage,button('重连失联照片',lambda:(d.reject(),w.relink())),None)
        storage.addStretch()
    def accept():
        if models and not selector.currentText().strip():
            feedback.setText('请先选择本机视觉模型后再保存')
            selector.setFocus()
            return
        if models:
            name=selector.currentText()
            if name not in library.valid and name+':latest' not in library.valid and name not in (result.get('names') or []) and name!=result.get('downloaded'):
                feedback.setText('请先刷新本机列表或一键配置，确认模型可用。')
                return
        elif root.text().strip()!=w.cfg['root'] or w.guide.step==1 and tabs.currentIndex()==1:
            try:check_root(root.text().strip())
            except ValueError as exc:
                tabs.setCurrentIndex(1)
                QMessageBox.warning(d,'归档目录',str(exc))
                root.setFocus()
                return
        d.accept()
    save=button('保存设置',accept,'primary')
    row(footer,*([testing,abort] if models else []),None,button('关闭',d.reject),save)
    if models:tabs.currentChanged.connect(lambda i:(testing.setVisible(i!=1),save.setVisible(i!=1)))
    def fit():
        area=w.screen().availableGeometry().adjusted(8,8,-8,-8)
        frame=d.frameGeometry()
        d.resize(min(760,area.width()-max(12,frame.width()-d.width())),
                 min(630 if models else 550,area.height()-max(46,frame.height()-d.height())))
        frame=d.frameGeometry()
        frame.moveCenter(w.frameGeometry().center())
        d.move(max(area.left(),min(frame.x(),area.right()-frame.width()+1)),
               max(area.top(),min(frame.y(),area.bottom()-frame.height()+1)))
        if d.focusWidget():scroll.ensureWidgetVisible(d.focusWidget())
    fit()
    QTimer.singleShot(0,d,fit)
    if d.exec():
        w.cfg.update(data())
        w.save()
        w.status.setText('已保存   ·   '+w.cfg['engine'])
        if models and w.guide.step==0:w.guide.advance()
        elif not models and w.guide.step==1 and w.cfg['root']:w.guide.advance()
    elif reopen:w.guide.begin(manual=True)
    elif models and w.guide.step==0:w.guide.note.setText('打开「模型管理」选择本机视觉模型，或跳过这一步。')
    if models:
        if result.get('active'):w.cancel.set()
        w.progress.disconnect(progress)
        w.done.disconnect(finished)
    d.deleteLater()
