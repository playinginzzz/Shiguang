"""Shared photo information and non-destructive corrections in grid and viewer."""
import json
from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication,QDialog,QFrame,QHBoxLayout,QLabel,QLineEdit,
    QPlainTextEdit,QScrollArea,QSizePolicy,QVBoxLayout,QWidget)
from widgets import button,label,row,tool
import catalog_details as details

def save_edits(w,pid,**changes):
    with w.lib.lock,w.lib.db:
        w.lib.sql('begin')
        undo=details.user_edit(w.lib,pid,**changes)
    if undo:
        w.undoStack=(w.undoStack+[undo])[-50:]
        w.refresh()
        w.status.setText('照片信息已更新   ·   Ctrl+Z 撤销')
    return bool(undo)

class Editor(QDialog):
    def __init__(self,parent,w,r):
        super().__init__(parent.window())
        self.w=w
        self.r=r
        self.draft=None
        self.running=False
        self.setObjectName('metadataEditor')
        self.setWindowTitle('编辑照片信息')
        self.resize(650,536)
        box=QVBoxLayout(self)
        box.setContentsMargins(24,20,24,20)
        box.setSpacing(9)
        self.preview=QLabel(alignment=Qt.AlignCenter)
        self.preview.setFixedSize(92,72)
        pic=QPixmap(str(w.lib.cache/(r['h']+'.jpg')))
        if not pic.isNull():self.preview.setPixmap(pic.scaled(92,72,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        heading=label(Path(r['path']).name,'taskHeading')
        heading.setToolTip(r['path'])
        heading.setText(heading.fontMetrics().elidedText(heading.text(),Qt.ElideMiddle,400))
        row(box,self.preview,heading,None)
        self.create=button('生成详细描述',self.generate,'accent')
        self.restoreCaption=button('还原简述',lambda:self.caption.setPlainText(r['descr'] or ''),'link')
        row(box,label('画面描述','strong'),None,self.restoreCaption,self.create)
        self.caption=QPlainTextEdit()
        self.caption.setAccessibleName('画面描述')
        self.caption.setPlaceholderText('描述照片中实际可见的内容，也可以让模型生成一段文字。')
        self.caption.setPlainText(details.description(r))
        self.caption.setMinimumHeight(96)
        box.addWidget(self.caption,2)
        self.check=button('看图校对标签',lambda:self.generate(True),'accent')
        row(box,label('识别标签','strong'),None,button('还原模型标签',self.restore_tags,'link'),self.check)
        self.terms=QPlainTextEdit()
        self.terms.setPlaceholderText('用逗号分隔，标签内可以有空格')
        self.terms.setAccessibleName('识别标签')
        self.terms.setPlainText('，'.join(details.tags(r)))
        self.terms.setFixedHeight(68)
        self.terms.textChanged.connect(self.terms_changed)
        self.reset=False
        box.addWidget(self.terms)
        self.note=label('标签用逗号分隔。手动修正的内容会保留，不影响已确认的分类和原图。','muted')
        self.note.setMinimumHeight(36)
        box.addWidget(self.note)
        self.cancelButton=button('取消',self.reject)
        self.apply=button('保存',self.accept,'primary')
        row(box,None,self.cancelButton,self.apply)
        QShortcut('Ctrl+Return',self,activated=self.accept)
        self.create.setEnabled(not (r['locked'] or r['trash'] or w.busy))
        self.check.setEnabled(self.create.isEnabled())

    def terms_changed(self):
        self.reset=False

    def restore_tags(self):
        self.terms.setPlainText('，'.join(details.raw_tags(self.r)))
        self.reset=True
        self.note.setText('保存后将使用最近一次识别的原始标签。')

    def generate(self,check=False):
        if self.w.busy or self.running:return
        self.running=True
        self.checking=check
        self.suggestions=None
        self.apply.setEnabled(False)
        self.create.setEnabled(False)
        self.check.setEnabled(False)
        self.caption.setReadOnly(True)
        self.terms.setReadOnly(True)
        self.note.setText('正在独立看图校对，原标签暂时保留…' if check else '正在读取原图生成描述，标签和分类保持原样…')
        pid=self.r['id']
        cfg=self.w.cfg.copy()
        def work():
            if check:
                self.suggestions=details.check_tags(self.w.lib,pid,cfg)
                return '已生成候选标签，原分类保持不变'
            self.draft=None
            self.draft=details.caption_from_image(self.w.lib,pid,cfg)
            return '画面描述已生成，请核对后保存'
        self.w.done.connect(self.generated)
        self.w.run(work)

    def generated(self,msg):
        self.w.done.disconnect(self.generated)
        self.running=False
        self.apply.setEnabled(True)
        self.create.setEnabled(True)
        self.check.setEnabled(True)
        self.caption.setReadOnly(False)
        self.terms.setReadOnly(False)
        if self.suggestions:
            before=self.terms.toPlainText()
            self.terms.setPlainText('，'.join(self.suggestions))
            msg='上次标签   '+(before or '无')+'\n上方为新建议，保存后生效。分类保持不变。'
        elif not self.checking and self.draft:self.caption.setPlainText(self.draft)
        self.note.setText(msg[:128]+('…' if len(msg)>128 else ''))
        self.note.setToolTip(msg)

    def reject(self):
        if self.running:
            self.w.done.disconnect(self.generated)
            self.w.cancel.set()
        super().reject()

    def accept(self):
        if self.running or self.w.busy:return
        r=self.r
        changes={}
        try:
            if self.reset:changes['terms']=None
            elif self.terms.toPlainText()!='，'.join(details.tags(r)):
                words=details.parse_user_tags(self.terms.toPlainText())
                changes['terms']=None if words==details.raw_tags(r) else words
            text=self.caption.toPlainText().strip()
            if text!=details.description(r):
                changes['caption']=None if text==r['descr'] else text
                changes['source']='AI 详述' if text==self.draft else '手动编辑'
            if changes:save_edits(self.w,r['id'],**changes)
        except ValueError as e:
            self.note.setText(str(e))
            return
        super().accept()

def edit_details(parent,w,pid,generate=False):
    if w.busy:
        w.status.setText('请等待当前任务结束后再编辑照片信息')
        return False
    dialog=Editor(parent,w,details.get(w.lib,pid))
    if generate:QTimer.singleShot(0,dialog,dialog.generate)
    changed=dialog.exec()==QDialog.Accepted
    dialog.deleteLater()
    return changed

def exposure(path):
    try:
        with Image.open(path) as im:
            ex=im.getexif().get_ifd(0x8769)
            values=[]
            for key,fmt in [(37386,'{:g} mm'),(33437,'ƒ/{:g}'),(33434,'{:g} s'),(34855,'ISO {:g}')]:
                if key not in ex:continue
                v=float(ex[key])
                values.append(f'1/{round(1/v)} s' if key==33434 and 0<v<.5 else fmt.format(v))
            return '   '.join(values)
    except (OSError,ValueError,TypeError,ZeroDivisionError,SyntaxError,OverflowError,AttributeError):
        return ''

def decision(lib,r):
    entries=lib.rows("select category,weights,legacy,basis from recognition where pid=? and h=?",r['id'],r['h'])
    if not entries:return lib.explanation(r['id'])
    model=entries[0]
    if not model['legacy']:return lib.explanation(r['id']) or model['category']
    try:weights=json.loads(model['weights'] or '{}')
    except ValueError:weights={}
    from legacy_rules import CATEGORIES,normalize_labels
    weights=normalize_labels(weights)
    rank=sorted((k for k in CATEGORIES if weights.get(k,0)>0),key=lambda k:-weights[k])
    basis=model['basis'] or '旧版九类 · '+model['category']
    if not rank:return basis+'  ·  无有效权重'
    return basis+'\n模型权重（非概率）    '+'    '.join(f'{k} {weights[k]:g}' for k in rank[:3])

def location(w,pid):
    p=Path(w.lib.photo(pid)['path']).parent
    if not p.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))):
        w.status.setText('文件夹不可用，请检查原图位置。')


class InfoPanel(QFrame):
    """The same data, labels and corrections are available at either zoom level."""
    def __init__(self,w,close,viewer=False):
        super().__init__(objectName='inspect')
        self.w=w
        self.viewer=viewer
        self.pid=None
        self.setFixedWidth(312 if viewer else 292)
        box=QVBoxLayout(self)
        box.setContentsMargins(14,9,12,14)
        row(box,label('照片信息','taskHeading'),None,tool('关闭照片信息','close',close,w.cfg['dark']))
        self.scroller=QScrollArea()
        self.scroller.setWidgetResizable(True)
        self.scroller.setFrameShape(QFrame.NoFrame)
        self.scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        box.addWidget(self.scroller,1)
        body=QWidget()
        self.scroller.setWidget(body)
        stack=QVBoxLayout(body)
        stack.setSpacing(8)
        stack.setContentsMargins(2,2,8,6)
        self.preview=QLabel(alignment=Qt.AlignCenter)
        stack.addWidget(self.preview)
        self.name=label('','strong')
        self.name.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.name.setWordWrap(False)
        stack.addWidget(self.name)
        self.stats=label('','muted')
        stack.addWidget(self.stats)
        self.details=QWidget()
        stack.addWidget(self.details)
        content=QVBoxLayout(self.details)
        content.setContentsMargins(0,0,0,0)
        content.setSpacing(8)
        self.chips=QHBoxLayout()
        self.chips.setSpacing(4)
        content.addLayout(self.chips)
        self.editButton=button('编辑',self.edit,'link')
        self.aiButton=button('AI 详述',lambda:self.edit(True),'link')
        self.aiButton.setToolTip('从原图生成更详细的描述，预览后保存')
        row(content,label('画面描述','strong'),None,self.aiButton,self.editButton)
        self.fields={}
        for name,title in [('description',''),('tags','识别标签'),('category','分类'),('reason',''),('model','')]:
            if title:
                content.addSpacing(4)
                content.addWidget(label(title,'strong'))
            style='description' if name=='description' else 'muted' if name in ('reason','model') else 'bodyText'
            text=label('',style)
            text.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            text.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.fields[name]=text
            content.addWidget(text)
        self.lockButton=button('锁定分类',self.lock,'link')
        content.addWidget(self.lockButton)
        stack.addStretch()
        self.input=QLineEdit()
        self.input.setPlaceholderText('手动标签，用空格分隔' if viewer else '添加标签，按回车保存')
        self.input.setAccessibleName('手动标签')
        if not viewer:self.input.returnPressed.connect(lambda:w.tag(self.input.text()))
        box.addWidget(self.input)
        self.message=label('','muted')
        self.message.hide()
        box.addWidget(self.message)
        if viewer:
            self.retry=button('重新识别',lambda:None,'accent')
            self.retry.setToolTip('只更新模型结果，保留手工修正和原图')
            row(box,button('打开位置',lambda:location(w,self.pid)),None,self.retry)
        else:
            self.movebutton=button('复制或移动到分类…',w.assign,'accent')
            self.remove=button('移除标签',w.remove_tags,'link')
            self.open=button('查看原图',w.viewer,'link')
            self.delete=button('删除原图…',w.recycle_selected,'dangerLink')
            box.addWidget(self.movebutton)
            row(box,self.open,None,self.remove,self.delete)

    def lock(self):
        if self.pid is None:return
        self.w.protect([self.pid])
        self.display([self.pid])

    def edit(self,generate=False):
        if self.pid is None or self.w.busy:return
        pid=self.pid
        if self.viewer:self.window().store()
        edit_details(self,self.w,pid,generate)
        if self.viewer:self.window().describe()
        else:self.w.selection()

    def display(self,ids):
        pid=ids[0] if len(ids)==1 else None
        if self.pid!=pid:
            self.scroller.verticalScrollBar().setValue(0)
            self.message.hide()
        self.pid=pid
        one=pid is not None
        self.details.setVisible(one)
        self.preview.setVisible(one and not self.viewer)
        self.input.setEnabled(bool(ids))
        if not self.viewer:
            self.movebutton.setEnabled(bool(ids) and self.w.nav.currentRow()!=8 and not self.w.busy)
            self.remove.setEnabled(bool(ids) and not self.w.busy)
            self.open.setEnabled(one)
            self.delete.setEnabled(bool(ids) and not self.w.busy)
        if not one:
            self.name.setText(f'已选择 {len(ids)} 张照片' if ids else '尚未选择照片')
            self.stats.setText('输入共同标签或拖到左侧分类。' if ids else '选择一张照片查看画面描述、标签和拍摄信息。')
            return
        r=details.get(self.w.lib,pid)
        path=Path(r['path'])
        self.name.setToolTip(str(path))
        self.name.setText(self.name.fontMetrics().elidedText(path.name,Qt.ElideMiddle,self.width()-54))
        pic=QPixmap(str(self.w.lib.cache/(r['h']+'.jpg')))
        if not self.viewer:
            self.preview.clear()
            if not pic.isNull():self.preview.setPixmap(pic.scaled(248,140,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        meta=[r['taken']+'    '+r['size']+'    '+path.suffix[1:].upper(),r['source'],exposure(path)]
        self.stats.setText('\n'.join(x for x in meta if x))
        colors=self.w.lib.rows('select swatches from colors where h=?',r['h'])
        while self.chips.count():
            old=self.chips.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        if colors and colors[0]['swatches']:
            for hexcode in colors[0]['swatches'].split(','):
                if len(hexcode)!=7 or not hexcode.startswith('#'):continue
                b=button('',lambda c=hexcode:QApplication.clipboard().setText(c))
                b.setToolTip('复制 '+hexcode)
                b.setAccessibleName('复制颜色 '+hexcode)
                b.setFixedHeight(18)
                b.setStyleSheet(f'QPushButton {{background:{hexcode};border:1px solid rgba(128,128,128,40);border-radius:5px;padding:0}}')
                self.chips.addWidget(b)
        editable=not (r['locked'] or r['trash'] or self.w.busy)
        self.aiButton.setEnabled(editable)
        self.editButton.setEnabled(not self.w.busy)
        self.fields['description'].setText(details.description(r) or '还没有画面描述。可生成详述或手动填写。')
        self.fields['description'].setToolTip((r['caption_source'] or '识别简述')+('\n原始简述  '+r['descr'] if r['caption'] else ''))
        summary='  ·  '.join(details.tags(r)) or '暂无标签'
        if r['tag_override'] is not None:summary+='  （已修正）'
        if not self.viewer and r['manual']:summary+='\n手动   '+r['manual']
        self.fields['tags'].setText(summary)
        self.fields['tags'].setToolTip('模型原始标签   '+'、'.join(details.raw_tags(r)))
        category=r['album'] or r['cat']
        if r['locked'] and not category:
            from sidebar import legacy_categories
            from legacy_rules import CATEGORIES
            category='、'.join(legacy_categories(r,CATEGORIES))
        if category:category+='  ·  已锁定' if r['protected'] else ''
        hints=[category]
        if not r['protected'] and r['suggest'] and r['suggest']!=category:hints.append('建议   '+r['suggest'])
        self.fields['category'].setText('\n'.join(filter(None,hints)) or '未分类')
        self.lockButton.setVisible(bool(category) and not r['locked'] and not r['trash'])
        self.lockButton.setEnabled(not self.w.busy)
        self.lockButton.setText('解除分类锁定' if r['protected'] else '锁定此分类')
        self.fields['reason'].setText(decision(self.w.lib,r))
        self.fields['reason'].setVisible(bool(self.fields['reason'].text()))
        self.fields['reason'].setToolTip(self.fields['reason'].text())
        model=r['model']
        if model.startswith('sha256-'):model='本地模型 '+model[7:17]
        self.fields['model'].setText('  ·  '.join(filter(None,(r['recipe'],model))))
        self.fields['model'].setVisible(bool(self.fields['model'].text()))
        self.fields['model'].setToolTip('  ·  '.join(filter(None,(r['backend'],r['model'],r['observed']))))
        if self.viewer:
            self.input.setText(r['manual'])
            self.retry.setEnabled(editable and r['state']!='重复')
            self.retry.setText('重新识别' if r['model'] or r['descr'] else '识别照片')
