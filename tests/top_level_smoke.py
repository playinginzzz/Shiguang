"""Ensure background controls do not become unexpected top-level windows."""
import os,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6.QtWidgets import QApplication,QPushButton
from PySide6.QtCore import QTimer,QEvent,QObject
from PySide6.QtTest import QTest
from PIL import Image
from desktop import Window
app=QApplication([])
class Watch(QObject):
    def eventFilter(self,obj,event):
        if event.type()==QEvent.Show and isinstance(obj,QPushButton) and obj.isWindow():
            transient.append(obj.text())
        return False
transient=[]
watch=Watch()
app.installEventFilter(watch)
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    w=Window(p/'lib'); w.show(); w.indexTimer.stop(); app.processEvents()
    def no_extra(stage):
        app.processEvents()
        bad=[(x.__class__.__name__,x.windowTitle(),x.objectName()) for x in app.topLevelWidgets() if x.isVisible() and x is not w]
        assert not bad,(stage,bad)
    no_extra('startup')
    paths=[]
    for i in range(6):
        f=p/f'photo{i}.png';Image.new('RGB',(200,100),(i*20,120,100)).save(f);paths.append(str(f))
    def accept():
        dialog=app.activeModalWidget()
        next(b for b in dialog.findChildren(QPushButton) if b.text()=='开始导入').click()
    QTimer.singleShot(30,accept)
    w.add(paths)
    deadline=time.monotonic()+8
    while w.busy and time.monotonic()<deadline:
        no_extra('import'); QTest.qWait(15)
    assert not w.busy
    no_extra('import complete')
    w.dismiss_import(); no_extra('dismiss')
    w.search.setText('photo1'); no_extra('search')
    w.search.clear(); no_extra('clear')
    w.grid.setCurrentRow(0); no_extra('selection')
    assert w.grid.count()==6
    assert w.nav.nodes[9].parent().isExpanded() is False
    assert w.nav.nodes[12].parent().isExpanded() is True
    assert w.aiSearch.text()=='AI 搜索'
    w.close(); no_extra('after close')
    assert not w.isVisible() and not transient,transient
    w.lib.db.close()
print('No unexpected top-level windows during import, search and selection')
