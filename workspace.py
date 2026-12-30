"""User-facing recovery, movement log and album management."""
import json,time
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QMessageBox,QInputDialog,
    QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,QMenu,QLineEdit)
from widgets import Switch,button,label,row

class Workspace:
    def update_jobs(self):
        n=sum(j['n'] for j in self.lib.pending_jobs())
        self.resumeButton.setVisible(bool(n))
        self.resumeButton.setText(f'继续任务  ·  {n} 张')

    def task_center(self):
        if self.taskPanel is None:
            from task_center import TaskCenter
            self.taskPanel=TaskCenter(self)
        self.taskPanel.open_jobs()

    def execute_job(self,job):
        self.activeJob=job
        self.taskStarted=time.monotonic()
        self.lastProgress=(0,0)
        self.currentStep=''
        try:
            result=self.lib.run_job(job,self.batch,self.progress.emit,review_first=True,cancel=self.cancel,ui=self)
        except Exception as exc:
            self.lib.sql('insert or replace into job_errors values(?,?)',job,str(exc))
            raise

        record=self.lib.rows('select kind,settings from jobs where id=?',job)[0]
        if record['kind']=='识别' and not json.loads(record['settings']).get('only'):
            self.reviewJob=job
        return result

    def schedule_move(self,pairs,kind='复制'):
        if kind not in ('复制','移动'):raise ValueError('未知整理方式')
        self.save()
        job=self.lib.enqueue(kind,pairs,self.cfg)
        self.lastMove=job
        task=lambda:self.execute_job(job)
        if self.busy:
            self.queue=getattr(self,'queue',[])+[task]
            self.status.setText('已加入队列，将在当前任务结束后'+kind)
        else:self.run(task)

    def undo_move(self):
        if self.busy or not self.lastMove:return
        targets=self.lib.rows("select * from log where batch=? and status='完成' order by id desc",self.lastMove)
        if not targets:return
        copying=self.lib.rows("select id from jobs where id=? and kind='复制'",self.lastMove)
        text=f'将 {len(targets)} 个副本移至系统回收站，保留原图。' if copying else f'将 {len(targets)} 张照片恢复到原位置。'
        if QMessageBox.question(self,'撤销本次整理',text+'遇到冲突会跳过。继续？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            self.run(lambda:self.batch(targets,self.lib.undo,'撤销'))

    def resume_jobs(self):
        self.task_center()

    def continue_job(self,job,retry=False):
        if self.busy:return False
        r=self.lib.job_summary(job)[0]
        record=self.lib.rows('select settings from jobs where id=?',job)[0]
        cfg=json.loads(record['settings'])
        count=r['failed'] if retry else r['waiting']
        if not count:return False
        action='仅重试失败项' if retry else '继续任务'
        box=QMessageBox(self)
        box.setWindowTitle(action)
        box.setTextFormat(Qt.PlainText)
        box.setText(f"批次 #{job}  ·  {r['name']}  ·  {count} 张")
        choose=None
        if r['kind']=='识别':
            text='仅更新识别结果。' if cfg.get('only') else '识别完成后会弹出整理确认。'
            text+='已完成的项目不会重新执行。'
            from PySide6.QtWidgets import QCheckBox
            keys=('engine','model','autostart')
            if cfg.get('engine')!='Ollama':
                import vision
                vision.migrate_settings(cfg)
                text+=' 本次剩余项将通过本机 Ollama 识别，模型为 '+cfg['model']+'。'
            if any(cfg.get(k)!=self.cfg.get(k) for k in keys):
                choose=Switch('改用当前模型设置（仅本次剩余项）')
                box.setCheckBox(choose)
            box.setInformativeText('任务原模型  '+str(r['detail'] or '未指定')+'\n'+text)
        else:
            box.setInformativeText(f"将{r['kind']}到 {cfg.get('root','')}。已完成的项目不会重新执行。")
        start=box.addButton(action,QMessageBox.AcceptRole)
        box.setDefaultButton(box.addButton('取消',QMessageBox.RejectRole))
        box.exec()
        if box.clickedButton()!=start:return False
        if retry:
            try:self.lib.retry_failures(job)
            except ValueError as exc:
                QMessageBox.information(self,'重试任务',str(exc))
                return False
        if choose and choose.isChecked():
            cfg.update({k:self.cfg.get(k) for k in keys})
            self.lib.sql('update jobs set settings=? where id=?',json.dumps(cfg),job)
        if r['kind'] in ('复制','移动'):self.lastMove=job
        self.run(lambda:self.execute_job(job))
        return True

    def history(self):
        if self.busy:
            self.status.setText('请在当前任务结束后查看记录')
            return
        ops=self.lib.rows("select l.*,coalesce(j.kind,'移动') kind from log l left join jobs j on l.batch=j.id order by l.id desc")
        errors=self.lib.rows("""select j.stamp,t.job batch,t.status,p.path src,t.error dst
            from items t join photos p on p.id=t.pid join jobs j on t.job=j.id
            where t.status in ('失败','待核对') order by t.job desc""")
        d=QDialog(self)
        d.setWindowTitle('整理记录')
        d.resize(940,550)
        v=QVBoxLayout(d)
        v.setContentsMargins(20,20,20,20)
        stats=label(f'{len(ops)} 条整理记录   ·   {len(errors)} 项需要检查','muted')
        stats.setWordWrap(False)
        row(v,label('整理记录','title'),None,stats)
        search=QLineEdit(placeholderText='筛选批次、文件名、状态或路径')
        v.addWidget(search)
        table=QTableWidget(0,5)
        table.setHorizontalHeaderLabels(['批次','时间','状态','原位置','目标位置 / 错误'])
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.verticalHeader().hide()
        table.setShowGrid(False)
        table.setWordWrap(False)
        table.setTextElideMode(Qt.ElideMiddle)
        table.setColumnWidth(0,62)
        table.setColumnWidth(1,165)
        table.setColumnWidth(2,135)
        for i in (3,4):table.horizontalHeader().setSectionResizeMode(i,QHeaderView.Stretch)
        v.addWidget(table)
        hint=label('撤销移动会恢复原位置，撤销复制会将副本移入系统回收站。','muted')
        hint.setTextInteractionFlags(Qt.TextSelectableByMouse)
        hint.setMinimumHeight(44)
        v.addWidget(hint)
        entries=errors+ops
        filtered=[]
        batches={o['batch'] for o in ops if o['status']=='完成'}
        single=button('撤销单张',lambda:d.done(1))
        group=button('撤销整批',lambda:d.done(2),'primary')
        def selected():
            i=table.currentRow()
            r=filtered[i] if 0<=i<len(filtered) else {}
            if r:
                hint.setText(r['src']+'\n→ '+r['dst'])
            else:hint.setText('选择记录可查看完整路径，撤销不会覆盖已有文件。')
            single.setEnabled(r.get('status')=='完成')
            group.setEnabled(bool(r.get('batch') and r['batch'] in batches))
        def fill(s):
            table.setRowCount(0)
            filtered[:]=[o for o in entries if not s or s.lower() in
                ('#'+str(o['batch'])+' '+o['stamp']+' '+o['status']+' '+o['src']+' '+o['dst']).lower()]
            table.setRowCount(len(filtered))
            for i,o in enumerate(filtered):
                for j,key in enumerate(('batch','stamp','status','src','dst')):
                    t=str(o[key] or '—')
                    if j==2 and o.get("kind")=="复制":t="复制 · "+t
                    cell=QTableWidgetItem(Path(t).name if j==3 or (j==4 and 'id' in o) else t)
                    cell.setToolTip(t)
                    table.setItem(i,j,cell)
            if filtered:table.selectRow(0)
            selected()
        table.currentCellChanged.connect(lambda *_:selected())
        table.itemSelectionChanged.connect(selected)
        search.textChanged.connect(fill)
        fill('')
        row(v,button('关闭',d.reject),button('重新核对路径',lambda:d.done(3)),None,single,group)
        result=d.exec()
        if result==3:
            self.run(self.lib.recheck)
            return
        if not result or table.currentRow()<0:return
        op=filtered[table.currentRow()]
        targets=[op] if result==1 else [o for o in ops if o['batch']==op['batch'] and o['status']=='完成']
        if not targets:return
        if result==2 and any(j['id']==op['batch'] for j in self.lib.pending_jobs()):
            QMessageBox.information(self,'任务尚未结束','请先在「继续任务」中取消该批剩余任务，或等待处理完成。')
            return
        prompt=(op['dst'] if op.get('kind')=='复制' else op['src']) if result==1 else f"批次 #{op['batch']} 中的全部 {len(targets)} 张照片（含筛选外的照片）"
        warning='副本将移入系统回收站，原图保留。' if targets[0].get('kind')=='复制' else '将恢复到原位置，不覆盖现有文件。'
        if QMessageBox.question(self,'确认恢复',prompt+'\n'+warning+'继续？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            self.run(lambda:self.batch(targets,self.lib.undo,'撤销'))

    def album_menu(self,pos):
        node=self.tree.itemAt(pos)
        if not node:return
        old=node.data(0,Qt.UserRole)
        if not old:return
        menu=QMenu(self)
        pins=self.cfg.setdefault('pinnedAlbums',[])
        pin=menu.addAction('取消置顶' if old in pins else '同级置顶')
        rename=menu.addAction('重命名或移动分类…')
        merge=menu.addAction('合并到已有分类…')
        merge.setEnabled(len(self.paths)>1)
        menu.addSeparator()
        up=menu.addAction('上移')
        down=menu.addAction('下移')
        action=menu.exec(self.tree.viewport().mapToGlobal(pos))
        if not action:return
        if self.busy:
            self.status.setText('请等当前任务完成再管理分类')
            return
        if action==pin:
            if old in pins:pins.remove(old)
            else:pins.append(old)
        elif action in (up,down):
            group=[c for c in self.paths if c.rpartition('/')[0]==old.rpartition('/')[0]]
            j=group.index(old)+(1 if action==down else -1)
            if not 0<=j<len(group):return
            a,b=self.paths.index(old),self.paths.index(group[j])
            order=self.paths.copy()
            order[a],order[b]=order[b],order[a]
            self.cfg['albumOrder']=order
        else:
            if action==merge:
                options=[x for x in self.paths if x!=old and not x.startswith(old+'/')]
                if not options:
                    self.status.setText('没有可合并的其他分类')
                    return
                new,ok=QInputDialog.getItem(self,'合并分类','目标分类',options,0,False)
            else:new,ok=QInputDialog.getText(self,'调整分类','输入完整路径，用 / 分层',text=old)
            if not ok or not new or new==old:return
            if QMessageBox.question(self,'调整分类',old+' → '+new+'\n子分类一起调整，同名分类会合并。仅更新图库和快捷键，不移动磁盘文件。此操作无法撤销。',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
            try:mapping=self.lib.rename_tree(old,new)
            except ValueError as e:
                QMessageBox.warning(self,'无法调整分类',str(e))
                return
            self.cfg['pinnedAlbums']=list(dict.fromkeys(mapping.get(x,x) for x in pins))
            self.active=mapping.get(self.active,self.active)
            self.cfg['keys']={k:mapping.get(x,x) for k,x in self.cfg['keys'].items()}
            self.cfg['albumOrder']=list(dict.fromkeys(mapping.get(x,x) for x in self.paths))
            self.undoStack.clear()
            self.toast.hide()
        self.save()
        self.paths=None
        self.refresh()
