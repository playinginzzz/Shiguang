"""The non-modal task centre is a view of the persisted queue, never a second worker."""
from pathlib import Path
import time
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFrame,QListWidget,QListWidgetItem,
    QProgressBar,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,QComboBox,QMessageBox)
from widgets import Choice,button,label,row


def duration(seconds):
    seconds=max(1,round(seconds))
    if seconds<60:return f'{seconds} 秒'
    if seconds<3600:return f'{seconds//60} 分 {seconds%60} 秒'
    return f'{seconds//3600} 小时 {seconds%3600//60} 分'


def state_of(w,r):
    if w.busy and r['id']==w.activeJob:
        return '正在停止' if w.cancel.is_set() else '已暂停' if w.paused.is_set() else '进行中'
    if r['waiting']:return '待继续'
    if r['conflict']:return '待核对'
    if r['failed']:return '有失败项'
    if r['pending']:return '待确认'
    if r['cancelled']:return '已停止'
    if r['skipped']:return '部分跳过' if r['completed'] else '已跳过'
    return '已完成'


class TaskCenter(QDialog):
    page_size=80
    def __init__(self,w):
        super().__init__(w)
        self.w=w
        self.setWindowTitle('任务中心')
        self.setObjectName('taskCenter')
        self.resize(984,632)
        self.setMinimumSize(820,530)
        self.job=None
        self.offset=0
        self.limit=60
        self.cache={}
        self.last=None
        frame=QVBoxLayout(self)
        frame.setContentsMargins(22,18,22,18)
        frame.setSpacing(14)
        self.filterJobs=Choice()
        self.filterJobs.addItems(['全部批次','未完成','需要处理'])
        self.filterJobs.currentIndexChanged.connect(lambda:self.refresh(True))
        row(frame,label('任务中心','pageTitle'),None,self.filterJobs,
            button('整理记录',lambda:self.leave(w.history)))
        body=QHBoxLayout()
        body.setSpacing(18)
        frame.addLayout(body,1)
        left=QVBoxLayout()
        body.addLayout(left)
        self.batches=QListWidget(objectName='batches')
        self.batches.setFixedWidth(220)
        self.batches.setSpacing(2)
        self.batches.currentItemChanged.connect(self.select)
        left.addWidget(self.batches,1)
        self.more=button('显示更早的任务',self.expand,'sidelink')
        left.addWidget(self.more)
        main=QVBoxLayout()
        main.setSpacing(10)
        body.addLayout(main,1)
        self.card=QFrame(objectName='taskSummary')
        v=QVBoxLayout(self.card)
        v.setContentsMargins(18,14,18,14)
        v.setSpacing(8)
        self.heading=label('','taskHeading')
        self.state=label('','accentText')
        self.state.setWordWrap(False)
        self.heading.setWordWrap(False)
        self.detail=label('','muted')
        self.detail.setMinimumWidth(0)
        self.detail.setWordWrap(False)
        self.meter=QProgressBar()
        self.meter.setTextVisible(False)
        self.stats=label('')
        self.message=label('','muted')
        self.message.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.message.setMaximumHeight(55)
        row(v,self.heading,None,self.state)
        v.addWidget(self.detail)
        v.addWidget(self.meter)
        v.addWidget(self.stats)
        v.addWidget(self.message)
        main.addWidget(self.card)
        self.filter=Choice()
        self.filter.addItems(['全部照片','失败','待核对','跳过','等待','完成','取消'])
        self.filter.currentIndexChanged.connect(self.change_filter)
        self.page=label('','muted')
        self.previous=button('‹',lambda:self.turn(-1))
        self.next=button('›',lambda:self.turn(1))
        row(main,self.filter,None,self.page,self.previous,self.next)
        self.table=QTableWidget(0,3)
        self.table.setHorizontalHeaderLabels(['照片','状态','分类或处理结果'])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch)
        self.table.setColumnWidth(1,92)
        self.table.itemSelectionChanged.connect(self.show_detail)
        main.addWidget(self.table,1)
        self.file=label('','muted')
        self.file.setMaximumHeight(46)
        self.file.setTextInteractionFlags(Qt.TextSelectableByMouse)
        main.addWidget(self.file)
        self.pause=button('暂停',self.pause_job,'accent')
        self.stop=button('停止并保留进度',w.cancel.set)
        self.resume=button('继续任务',lambda:self.resume_job(False),'primary')
        self.retry=button('仅重试失败项',lambda:self.resume_job(True),'accent')
        self.cancel=button('取消剩余',self.cancel_job)
        self.review=button('查看建议',lambda:self.leave(lambda:w.approve(self.job)),'primary')
        self.undo=button('撤销该批',self.undo_job,'accent')
        self.check=button('核对路径',lambda:self.leave(w.history),'accent')
        self.actions=[self.pause,self.stop,self.resume,self.retry,self.cancel,self.review,self.undo,self.check]
        row(frame,button('关闭',self.hide),None,*self.actions)
        self.timer=QTimer(self,interval=750)
        self.timer.timeout.connect(self.tick)

    def open_jobs(self):
        self.job=self.w.activeJob
        self.last=None
        self.offset=0
        self.filterJobs.setCurrentIndex(0)
        self.filter.setCurrentIndex(0)
        self.refresh(True)
        self.show()
        self.raise_()
        self.activateWindow()
        self.timer.start()

    def hideEvent(self,event):
        self.timer.stop()
        super().hideEvent(event)

    def tick(self):
        if self.w.busy or self.last!=self.w.activeJob:self.refresh()

    def leave(self,callback):
        self.hide()
        QTimer.singleShot(0,callback)

    def expand(self):
        self.limit+=60
        self.refresh(True)

    def select(self,item,_previous):
        if not item:return
        self.job=item.data(Qt.UserRole)
        self.offset=0
        self.filter.blockSignals(True)
        self.filter.setCurrentIndex(0)
        self.filter.blockSignals(False)
        self.render()

    def change_filter(self):
        self.offset=0
        self.render()

    def turn(self,direction):
        self.offset=max(0,self.offset+self.page_size*direction)
        self.render()

    def refresh(self,reset=False):
        self.last=self.w.activeJob
        rows=self.w.lib.job_summary(limit=self.limit)
        self.more.setVisible(len(rows)>=self.limit)
        if self.filterJobs.currentIndex()==1:rows=[r for r in rows if r['waiting']]
        if self.filterJobs.currentIndex()==2:rows=[r for r in rows if r['pending'] or r['failed'] or r['conflict']]
        self.cache={r['id']:r for r in rows}
        if self.job not in self.cache:
            self.job=next(iter(self.cache),None)
            self.offset=0
        self.batches.blockSignals(True)
        scroll=self.batches.verticalScrollBar()
        y=scroll.value()
        self.batches.clear()
        for r in rows:
            text=f"{r['name']}   ·   {r['total']} 张\n{r['stamp'][5:16]}   {state_of(self.w,r)}"
            item=QListWidgetItem(text,self.batches)
            item.setData(Qt.UserRole,r['id'])
            item.setToolTip(f"批次 #{r['id']}   {r['stamp']}")
            if self.job==r['id']:self.batches.setCurrentItem(item)
        if not reset:scroll.setValue(y)
        self.batches.blockSignals(False)
        self.render()

    def render(self):
        r=self.cache.get(self.job)
        for b in self.actions:b.hide()
        self.filter.setEnabled(bool(r))
        self.previous.setEnabled(False)
        self.next.setEnabled(False)
        if not r:
            self.heading.setText('暂无匹配的任务')
            self.detail.setText('仅识别、智能整理和文件归档都会记录在这里。')
            self.meter.hide()
            for l in (self.file,self.state,self.stats,self.page,self.message):l.clear()
            self.table.setRowCount(0)
            return
        w=self.w
        live=w.busy and w.activeJob==self.job
        self.heading.setText(f"{r['name']}   ·   #{self.job}")
        self.state.setText(f"{state_of(w,r)}    {r['done']} / {r['total']}    {r['done']/r['total']:.0%}")
        extra=''
        if live:
            elapsed=(w.pauseStart or time.monotonic())-w.taskStarted
            n,total=w.lastProgress
            if r['kind']!='识别' and n>=2 and total>n:extra='    ·    预计还需 '+duration(elapsed*(total-n)/n)
        detail=f"{r['stamp']}    ·    {r['detail'] or '已保存设置'}"
        self.detail.setToolTip(detail)
        self.detail.setText(self.detail.fontMetrics().elidedText(detail,Qt.ElideMiddle,max(220,self.width()-340)))
        self.meter.setRange(0,r['total'])
        self.meter.setValue(r['done'])
        self.meter.show()
        self.stats.setText('   ·   '.join(f"{s} {r[k]}" for k,s in [
            ('completed','完成'),('reused','其中复用'),('skipped','跳过'),('failed','失败'),
            ('pending','待确认'),('conflict','待核对'),('cancelled','取消')] if r[k] or k in ('completed','skipped','failed')))
        msg=(w.currentStep or '正在准备任务…')+extra if live else r['error'] or (
            '查看失败原因，修复后可单独重试。' if r['failed'] else '文件操作需核对，请打开整理记录。' if r['conflict'] else
            '确认整理建议后才会复制或移动文件。' if r['pending'] else '可继续剩余项目，已完成的照片将跳过。' if r['waiting'] else '')
        self.message.setText(msg)
        self.message.setToolTip(msg)
        self.message.setVisible(bool(msg))
        if live:
            self.pause.setText('继续' if w.paused.is_set() else '暂停')
            self.pause.setVisible(not w.cancel.is_set())
            self.stop.setVisible(not w.cancel.is_set())
        elif not w.busy:
            self.resume.setVisible(bool(r['waiting']))
            self.cancel.setVisible(bool(r['waiting']))
            self.retry.setVisible(bool(r['failed'] and not r['waiting']))
            self.check.setVisible(bool(r['conflict']))
            self.review.setVisible(bool(r['pending'] and not r['waiting']))
            self.undo.setVisible(bool(r['undoable'] and not r['waiting']))
        status=self.filter.currentText() if self.filter.currentIndex() else ''
        count=r[['total','failed','conflict','skipped','waiting','completed','cancelled'][self.filter.currentIndex()]]
        if self.offset>=count:self.offset=0
        items=w.lib.job_details(self.job,status,self.offset,self.page_size)
        self.next.setEnabled(self.offset+len(items)<count)
        self.previous.setEnabled(self.offset>0)
        self.page.setText(f"{self.offset+1}–{self.offset+len(items)} / {count}" if items else '无匹配记录')
        pos=self.table.verticalScrollBar().value()
        current=self.table.currentRow()
        self.table.blockSignals(True)
        self.table.setRowCount(len(items))
        for i,x in enumerate(items):
            why=x['error'] or x['target'] or x['suggest'] or ('沿用识别结果' if x['reused'] else x['state'])
            why=why.replace('：'+x['path'],'')
            original=x['original'] or x['origin'] or x['path']
            outcome='已复用' if x['reused'] and x['status']=='完成' else x['status']
            if r['kind']!='识别' and x['status']=='完成':
                outcome='已'+r['kind'] if x['operation']=='完成' else x['operation'] or '已处理'
            if x['destination']:why='目标：'+x['destination']+(' · '+x['error'] if x['error'] else '')
            for j,text in enumerate((Path(original).name,outcome,why)):
                cell=QTableWidgetItem(text)
                cell.setToolTip('原图：'+original+'\n'+outcome+' · '+why)
                self.table.setItem(i,j,cell)
        if 0<=current<len(items):self.table.selectRow(current)
        self.table.verticalScrollBar().setValue(pos)
        self.table.blockSignals(False)
        self.show_detail()

    def show_detail(self):
        item=self.table.currentItem()
        text=item.toolTip().replace('\n','    ·    ') if item else '选择照片可查看完整路径及处理结果'
        self.file.setToolTip(text)
        self.file.setText(self.file.fontMetrics().elidedText(text,Qt.ElideMiddle,max(220,self.width()-300)))

    def pause_job(self):
        self.w.pausejob()
        self.refresh()

    def resume_job(self,retry):
        if self.w.continue_job(self.job,retry):self.refresh()

    def cancel_job(self):
        if self.w.busy:return
        if QMessageBox.question(self,'取消剩余任务','保留完成项，取消该批次剩余的等待项？',
                                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        self.w.lib.dismiss(self.job)
        self.w.update_jobs()
        self.refresh()

    def undo_job(self):
        self.w.lastMove=self.job
        self.leave(self.w.undo_move)
