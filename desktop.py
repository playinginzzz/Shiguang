import os, sys, json, threading, traceback, time, tempfile
from pathlib import Path
from PySide6.QtCore import Qt, Signal, QSize, QLockFile, QTimer, QUrl
from PySide6.QtGui import QIcon, QPixmap, QDesktopServices, QImageReader, QShortcut
from PySide6.QtWidgets import *
from library import Library
from photo_metadata import IMAGE_EXTS
import vision
from controls import update_icons

from workspace import Workspace
from studio import Studio
from widgets import button, label, row
from appearance import theme

class Window(Workspace,Studio,QMainWindow):
    done=Signal(str)
    advanced=Signal(int,int)
    progress=Signal(str)
    changed=Signal()
    query=Signal(tuple)
    def __init__(self,home):
        super().__init__()
        self.home=home
        fresh=not (home/'library.db').exists() and not (home/'preferences.json').exists()
        self.lib=Library(home)
        self.file=home/'preferences.json'
        self.cfg=dict(model=vision.DEFAULT,root='',dark=False,auto=False,workers='自动',welcome=fresh,autostart=True)
        if self.file.exists():self.cfg.update(json.loads(self.file.read_text('utf8')))
        vision.migrate_settings(self.cfg)
        self.reviewJob=None
        self.activeJob=None
        self.taskPanel=None
        self.lastProgress=(0,0)
        self.currentStep=''
        self.taskStarted=0
        self.pauseStart=None
        self.lastMove=None
        if not self.cfg.get('warmTheme'):
            self.cfg.update(warmTheme=True,dark=False)
        self.busy=False
        self.cancel=threading.Event()
        self.paused=threading.Event()
        self.filter=None
        self.searching=False
        self.composing=False
        self.searchOrigin=None
        self.searchError=''
        self.searchTimer=QTimer(self)
        self.searchTimer.setSingleShot(True)
        self.searchTimer.timeout.connect(self.render_search)
        self.importIds=()
        self.importResult=None
        self.setWindowTitle('拾光   ·   Shiguang 3.2')
        self.resize(1420,900)
        self.setMinimumSize(980,700)
        self.setAcceptDrops(True)
        self.studio()
        self.advanced.connect(self.showProgress)
        self.progress.connect(self.status.setText)
        self.progress.connect(self.status.setToolTip)
        self.done.connect(self.finish)
        self.changed.connect(self.refresh)
        self.query.connect(self.applyquery)
        self.scale()
        self.save()
        self.refresh()
        self.update_jobs()
        if self.lib.pending_jobs():self.status.setText('发现未完成任务，点击「继续任务」核对后恢复')
        else:self.status.setText('双击查看详情    ·    空格预览    ·    Ctrl + K 快速操作')

    def save(self):
        t=self.file.with_suffix('.tmp')
        t.write_text(json.dumps(self.cfg,ensure_ascii=False),'utf8')
        t.replace(self.file)
        QApplication.instance().setStyleSheet(theme(self.cfg['dark']))
        update_icons(self)
        if hasattr(self,'modelButton'):
            self.modelButton.setText(self.cfg['model'])

    def toggle(self):
        self.cfg['dark']=not self.cfg['dark']
        self.save()

    def keyword(self):
        from photo_search import is_request
        if self.searching:
            self.cancel.set()
            self.aiSearch.setEnabled(False)
        self.filter=None
        self.filterSource=''
        self.searchError=''
        q=self.search.text().strip()
        if q and self.searchOrigin is None:
            self.searchOrigin=(self.nav.key,self.grid.offset(),set(self.ids()))
        self.composing=is_request(q)
        self.searchTimer.stop()
        if not self.busy:self.status.clear()
        if len(self.searchScope)>500 and q and not self.composing:
            self.searchTimer.start(100)
        else:self.render_search()

    def ask(self):
        if self.searching:
            self.cancel.set()
            self.search.clear()
            self.status.setText('正在取消搜索…')
            return
        q=self.search.text().strip()
        if not q:
            self.search.setFocus()
            return
        if self.busy:
            self.status.setText('当前任务结束后即可使用 AI 搜索')
            return
        cfg=dict(self.cfg,_cancel=self.cancel)
        def task():
            result,source=vision.query_photos(cfg,q)
            if not self.cancel.is_set():self.query.emit((q,*result,source))
            return '搜索已取消' if self.cancel.is_set() else source+' · 已完成搜索'
        self.searchTimer.stop()
        self.searching=True
        self.searchError=''
        self.composing=True
        self.filter=None
        self.aiSearch.setText('取消搜索')
        self.aiSearch.setAccessibleName('取消搜索')
        self.aiSearch.setToolTip('停止本次搜索并恢复当前视图')
        self.run(task)
        self.pause.hide()
        self.stop.hide()
        self.status.setText('正在解析搜索条件…')
        self.render_search()

    def applyquery(self,x):
        if self.search.text().strip()==x[0] and not (self.searching and self.cancel.is_set()):
            self.filter=x[1:7]
            self.filterSource=x[7] if len(x)>7 else 'AI 搜索'
            self.composing=False
            self.render_search()

    def run(self,func):
        if self.busy:
            self.status.setText('已有任务运行中')
            return
        self.busy=True
        self.taskStarted=time.monotonic()
        self.pauseStart=None
        self.lastProgress=(0,0)
        self.currentStep=''
        self.importSort.setEnabled(False)
        self.cancel.clear()
        self.paused.clear()
        self.pause.setText('暂停')
        self.pause.show()
        self.stop.show()
        self.status.setText('正在处理…')
        def work():
            try:
                msg=func() or '任务完成'
            except InterruptedError as e:
                msg=str(e) or '已取消'
            except Exception as e:
                msg=str(e)
                traceback.print_exc()
            self.done.emit(str(msg))
        threading.Thread(target=work).start()

    def showProgress(self,n,total):
        self.lastProgress=n,total
        self.meter.setRange(0,max(1,total))
        self.meter.setValue(n)
        self.meter.show()

    def pausejob(self):
        if self.paused.is_set():
            if self.pauseStart is not None:self.taskStarted+=time.monotonic()-self.pauseStart
            self.pauseStart=None
            self.paused.clear()
        else:
            self.pauseStart=time.monotonic()
            self.paused.set()
        self.pause.setText('继续' if self.paused.is_set() else '暂停')

    def finish(self,msg):
        if self.searching:
            self.searching=False
            self.aiSearch.setEnabled(True)
            self.aiSearch.setText('AI 搜索')
            self.aiSearch.setAccessibleName('AI 搜索')
            self.aiSearch.setToolTip('按 Enter 用自然语言检索描述、标签和拍摄信息')
            if self.cancel.is_set():msg='搜索已取消'
            elif self.filter is None:
                self.searchError='解析失败 · '+msg
                msg=self.searchError
            else:msg=f'{self.filterSource} · 找到 {len(self.grid.rows)} 张'
        self.busy=False
        self.activeJob=None
        self.currentStep=''
        self.pauseStart=None
        self.importSort.setEnabled(True)
        if self.importResult is not None:
            self.importIds=self.importResult
            self.importResult=None
            self.importText.setText(f'本次新增 {len(self.importIds)} 张可分类照片，是否现在整理？')
            self.importNotice.show()
        self.pause.hide()
        self.stop.hide()
        self.meter.hide()
        if self.guide.step==2 and self.lib.rows('select 1 from photos where id>? limit 1',self.guide.before_import):self.guide.dismiss()
        self.status.setText(msg)
        self.status.setToolTip(msg)
        self.update_jobs()
        self.refresh()
        if self.taskPanel and self.taskPanel.isVisible():self.taskPanel.refresh()
        groups=getattr(self,'similarResults',None)
        self.similarResults=None
        if groups:
            from similar_ui import results
            results(self,groups)
        if self.reviewJob and not self.cancel.is_set() and not getattr(self,'queue',[]):
            job,self.reviewJob=self.reviewJob,None
            if self.taskPanel:self.taskPanel.hide()
            self.approve(job)
        if self.cancel.is_set():self.reviewJob=None
        if getattr(self,'queue',[]):
            if self.cancel.is_set():
                self.queue.clear()
            else:
                self.run(self.queue.pop(0))

    def closeEvent(self,event):
        if self.busy:
            self.cancel.set()
            self.status.setText('正在停止，请等待当前步骤结束后再关闭')
            event.ignore()
            return
        self.cfg["navScroll"]=self.nav.verticalScrollBar().value()
        self.save()

    def approve(self,job=None,ids=None):
        if self.busy:return
        from review import review
        review(self,job,ids)

    def batch(self,items,func,what):
        errors=[]
        n=0
        last=0
        for i,x in enumerate(items,1):
            while self.paused.is_set() and not self.cancel.wait(.15):pass
            if self.cancel.is_set():break
            name=''
            if isinstance(x,Path):name=x.name
            if isinstance(x,dict) and x.get('pid'):name=Path(self.lib.photo(x['pid'])['path']).name
            self.currentStep=name
            self.advanced.emit(i-1,len(items))
            eta=''
            if i>2 and self.taskStarted:
                from task_center import duration
                remaining=(time.monotonic()-self.taskStarted)*(len(items)-i+1)/(i-1)
                eta=' · 预计还需 '+duration(remaining)
            self.progress.emit(f'{what}    已处理 {i-1} / {len(items)}   {(i-1)/len(items):.0%}{eta}   {name}')
            try:func(x)
            except vision.Offline:raise
            except InterruptedError:
                if self.cancel.is_set():break
                raise
            except Exception as e:
                errors.append(str(e))
            n=i
            self.advanced.emit(i,len(items))
            if time.monotonic()-last>2:
                self.changed.emit()
                last=time.monotonic()
        return ('已停止 · ' if self.cancel.is_set() else '')+f'{what} {n} 项，失败 {len(errors)}  '+(errors[-1] if errors else '')

    def choose(self,kind=None):
        if kind is None:
            kind,ok=QInputDialog.getItem(self,'添加照片','选择来源',['照片文件','整个文件夹','只读接入旧版 photos.db'],0,False)
            if not ok:return
        if kind=='照片文件':
            self.add(QFileDialog.getOpenFileNames(self,'添加照片','','图片 (*.jpg *.jpeg *.png *.webp *.bmp *.gif)')[0])
        elif kind=='整个文件夹':
            p=QFileDialog.getExistingDirectory(self,'添加文件夹')
            if p:self.add([p])
        else:
            p=QFileDialog.getOpenFileName(self,'旧版照片库','','SQLite (photos.db)')[0]
            if p:self.run(lambda:self.batch(list(self.lib.legacy(Path(p))),lambda pair:self.lib.add(*pair),'接入旧版'))

    def dragEnterEvent(self,event):
        if event.mimeData().hasUrls():event.acceptProposedAction()

    def dropEvent(self,event):
        self.add([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])

    def destination(self):
        if not Path(self.cfg['root']).is_dir() or not self.cfg['root']:
            p=QFileDialog.getExistingDirectory(self,'选择整理根目录')
            if not p:return False
            self.cfg['root']=p
            self.save()
        return True

    def add(self,paths):
        if not paths or self.busy:return
        dlg=QDialog(self)
        dlg.setWindowTitle('导入照片')
        layout=QVBoxLayout(dlg)
        layout.setContentsMargins(24,20,24,20)
        layout.setSpacing(14)
        layout.addWidget(label('导入后如何处理？','title'))
        manual=QRadioButton('仅添加到图库，导入后提醒我分类')
        autoButton=QRadioButton('添加并立即智能分类')
        layout.addWidget(manual)
        layout.addWidget(autoButton)
        (autoButton if self.cfg['auto'] else manual).setChecked(True)
        info='整理后会弹出分类预览。可选择复制或移动，确认前不会改动文件。'
        details=label(info,'muted')
        details.setVisible(autoButton.isChecked())
        autoButton.toggled.connect(details.setVisible)
        layout.addWidget(details)
        layout.addWidget(label('添加到图库会保留原图位置。记住上次选择，仅处理本次新增照片。','muted'))
        row(layout,None,button('取消',dlg.reject),button('开始导入',dlg.accept,'primary'))
        dlg.setMinimumWidth(460)
        accepted=dlg.exec()
        auto=autoButton.isChecked()
        dlg.deleteLater()
        if not accepted:return
        self.dismiss_import()
        self.cfg['auto']=auto
        self.save()
        def task():
            files=[]
            for p in map(Path,paths):
                for f in (p.rglob('*') if p.is_dir() else [p]):
                    if self.cancel.is_set():return '已停止'
                    if f.suffix.lower() in IMAGE_EXTS and f.is_file():files.append(f)
            ids=[]
            def index(f):
                i=self.lib.add(f)
                if i:ids.append(i)
            msg=self.batch(files,index,'扫描')+f'，新增 {len(ids)} 张'
            if ids and not self.cancel.is_set():
                eligible=self.import_candidates(ids)
                if eligible:
                    if auto:msg+='  '+self.identify(eligible)
                    else:self.importResult=tuple(eligible)
                if len(eligible)<len(ids):msg+=f' · 已跳过 {len(ids)-len(eligible)} 张重复或不可整理照片'
            return msg
        self.run(task)

    def import_candidates(self,ids):
        eligible=set()
        for start in range(0,len(ids),500):
            chunk=ids[start:start+500]
            marks=','.join('?' for _ in chunk)
            rows=self.lib.rows(f"""select p.id from photos p left join edits e on e.pid=p.id
                where p.id in ({marks}) and p.locked=0 and coalesce(e.trash,0)=0
                and coalesce(e.album,'')='' and p.cat='' and p.state in ('未识别','已识别','已撤销','异常')
                and not exists(select 1 from items where pid=p.id and status='等待')""",*chunk)
            eligible.update(r['id'] for r in rows)
        return [i for i in ids if i in eligible]

    def dismiss_import(self):
        self.importIds=()
        self.importNotice.hide()

    def sort_import(self):
        if self.busy:return
        ids=self.import_candidates(self.importIds)
        if not ids:
            self.dismiss_import()
            self.status.setText('本次导入已没有待分类的照片')
            return
        if self.organize(ids):self.dismiss_import()

    def only(self,ids=None,force=False):
        ids=ids or self.ids() or [r['id'] for r in self.grid.rows if not r['descr'] and not r['locked'] and not r['trash'] and r['state']!='重复']
        if not force:
            from catalog_details import identified
            unseen={r['id'] for r in self.grid.rows if not (identified(r) or r['locked'] or r['trash'] or r['state']=='重复')}
            ids=[i for i in ids if i in unseen]
        if not ids:
            self.status.setText('已跳过已识别项。需要重做时请右键选择「重新识别」')
            return
        if len(ids)>1 and QMessageBox.question(self,'重新识别' if force else '仅识别',f'更新 {len(ids)} 张照片的 AI 描述、标签和待确认建议。保留已确认的分类、手动标签和原图位置。继续？')!=QMessageBox.Yes:return
        self.run(lambda:self.identify(ids,True,force))

    def identify(self,ids,only=False,force=False):
        job=self.lib.enqueue('识别',[(i,'') for i in ids],dict(self.cfg,only=only,force=force))
        return self.execute_job(job)

    def organize(self,ids=None):
        if self.busy:return
        if ids is None:ids=self.ids() or [r['id'] for r in self.grid.rows if r['state'] in ('未识别','已识别','异常','已撤销')]
        if ids and set(ids)<=self.pendingView:
            self.approve(ids=set(ids))
            return
        if not ids:
            if not self.proposals.isHidden():
                self.approve(ids=self.pendingView)
                return
            self.status.setText('当前视图没有待整理照片。选中照片可复用已有识别结果。')
            return
        self.run(lambda:self.identify(ids))
        return True

    def favorite(self):
        if not self.grid.selected:return
        value=int(not all(self.grid.rows[i]['fav'] for i in self.grid.selected))
        self.edit('fav',lambda _:value,'已加入收藏' if value else '已取消收藏')

    def create(self):
        name,ok=QInputDialog.getText(self,'新建分类','用 / 分隔层级，如 风景/海边')
        if ok:
            try:self.lib.addcat(name)
            except ValueError as e:self.status.setText(str(e))
            self.refresh()

    def assign(self):
        if self.nav.currentRow()==8:return
        if any(self.grid.rows[i]['protected'] for i in self.grid.selected):
            self.status.setText('选择中含已锁定的分类。请先解除锁定或取消选中。')
            return
        ids=self.ids()
        if not ids or not self.destination():return
        cats=self.lib.cats()
        first=self.lib.photo(ids[0])
        sug=next((r['album'] for r in self.grid.rows if r['id']==ids[0]),'') or first['suggest'] or first['cat']
        c,ok=QInputDialog.getItem(self,'确认分类','选择或输入完整路径，可用 / 分层',[sug]+cats,0,True)
        if not ok or not c:return
        root=self.cfg['root']
        tag=c.rsplit('/',1)[-1]
        kind,ok=QInputDialog.getItem(self,'整理方式',f'将 {len(ids)} 张照片归入 {root}/各自来源/{tag}/',['复制 · 保留原图','移动 · 剪切原图'],1,False)
        if not ok:return
        kind=kind.split()[0]
        source=Path(first['path'])
        target=Path(root)/first['source']/tag/source.name
        effect='原图将离开当前位置。' if kind=='移动' else '保留原图。'
        info=f'确认{kind} {len(ids)} 张？{effect}\n首张原图：{source}\n预计目标：{target}\n同名同内容跳过，原图保留。不同内容自动改名。'
        if QMessageBox.question(self,'确认'+kind,info,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        try:self.lib.addcat(c)
        except ValueError as e:
            self.status.setText(str(e))
            return
        self.schedule_move([(i,c) for i in ids],kind)

    def viewer(self):
        self.focusphoto(True)

    def settings(self,models=False):
        from preferences import preferences
        preferences(self,models)

    def relink(self):
        if self.busy or self.lib.pending_jobs():
            QMessageBox.information(self,'重连照片','请先结束或取消未完成的任务')
            return
        missing=[r for r in self.lib.rows('select id,path,h from photos where locked=0 and id not in (select pid from edits where trash=2)') if not Path(r['path']).exists()]
        if not missing:
            self.status.setText('没有失联的原图')
            return
        folders=sorted({str(Path(r['path']).parent) for r in missing})
        src,ok=QInputDialog.getItem(self,'选择原目录','选择失联文件夹，或输入它的上级路径',folders,0,True)
        if not ok or not Path(src).is_absolute():return
        dest=QFileDialog.getExistingDirectory(self,'选择对应的新目录')
        if not dest:return
        self.run(lambda:self.lib.relink(Path(src),Path(dest)))

def main():
    a=QApplication(sys.argv)
    a.setStyle('Fusion')
    if sys.argv[1:]==['--test-ollama']:
        vision.test_model(vision.DEFAULT)
        return 0
    if '--self-test' in sys.argv:
        with tempfile.TemporaryDirectory() as folder:
            local=Path(folder)/'local'
            roaming=Path(folder)/'roaming'
            result=startup(a,local,roaming,True)
            if (local/'Shiguang'/'Library'/'app.lock').exists():
                raise RuntimeError('自检退出后图库锁未释放')
            return result
    root=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).parent
    if (root/'portable.flag').is_file():
        return startup(a,root/'userdata',root/'userdata',sys.argv[1:]==['--portable-test'] and os.environ.get('QT_QPA_PLATFORM')=='offscreen')
    return startup(a,Path(os.environ['LOCALAPPDATA']),Path(os.environ['APPDATA']))

def startup(a,local,roaming,testing=False):
    base=local/'Shiguang'/'Library'
    fallback=roaming/'Shiguang'/'Library'
    if not (base/'library.db').exists() and (fallback/'library.db').exists():
        base=fallback
    try:
        base.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryFile(dir=base):pass
    except OSError as err:
        if testing:raise
        if base==fallback or (base/'library.db').exists():
            QMessageBox.critical(None,'无法写入照片库',str(err))
            return
        base=fallback
        try:
            base.mkdir(parents=True,exist_ok=True)
        except OSError as other:
            QMessageBox.critical(None,'无法创建照片库',str(other))
            return
    lock=QLockFile(str(base/'app.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        if testing:raise RuntimeError('自检无法获取图库锁')
        if lock.error()==QLockFile.LockError.LockFailedError:
            QMessageBox.information(None,'拾光','照片库已由另一个窗口打开')
        else:
            QMessageBox.critical(None,'无法锁定照片库',f'请检查目录写入权限：{base}')
        return 1
    try:
        w=Window(base)
    except Exception as err:
        lock.unlock()
        if testing:raise
        QMessageBox.critical(None,'拾光启动失败',str(base)+'\n'+str(err))
        return 1
    try:
        w.show()
        if w.cfg['welcome']:
            w.cfg['welcome']=False
            w.save()
            if not testing:w.guide.begin()
        if testing:
            second=QLockFile(str(base/'app.lock'))
            if second.tryLock(0):raise RuntimeError('重复加锁未被阻止')
            QTimer.singleShot(100,w.toggle)
            QTimer.singleShot(500,lambda:QApplication.activeModalWidget() and QApplication.activeModalWidget().reject())
            QTimer.singleShot(650,w.close)
        return a.exec()
    finally:
        w.lib.db.close()
        lock.unlock()

if __name__=='__main__':
    sys.exit(main())
