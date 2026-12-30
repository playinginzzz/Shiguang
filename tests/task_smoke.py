"""Exercise the task centre with temporary images and deliberately interrupt a copy."""
import os,sys,time,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['QT_QPA_PLATFORM']='offscreen'
from unittest.mock import patch
from PySide6.QtCore import QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication,QMessageBox
from PIL import Image
from desktop import Window
from library import digest

app=QApplication([])
for name in ('msyh.ttc','msyhbd.ttc'):QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+name)

def wait(pred,timeout=20):
    end=time.monotonic()+timeout
    while not pred() and time.monotonic()<end:
        app.processEvents()
        time.sleep(.012)
    assert pred()
    app.processEvents()

def approve():
    box=app.activeModalWidget()
    assert isinstance(box,QMessageBox)
    next(b for b in box.buttons() if box.buttonRole(b)==QMessageBox.AcceptRole).click()

with tempfile.TemporaryDirectory() as folder:
    p=Path(folder)
    w=Window(p/'index')
    w.show()
    w.indexTimer.stop()
    w.cfg['root']=folder
    w.lib.addcat('旅行/湖畔')
    photos=[]
    for n in range(12):
        path=p/f'湖畔留影-{n:02}.png'
        Image.new('RGB',(90,50),(n,87,96)).save(path)
        photos.append((w.lib.add(path),'旅行/湖畔'))
    w.refresh()
    w.tasksButton.click()
    d=w.taskPanel
    assert d.isVisible() and not d.cache
    d.hide()
    job=w.lib.enqueue('复制',photos,w.cfg)
    original=w.lib.move
    def slow(*args,**kwargs):
        time.sleep(.09)
        return original(*args,**kwargs)
    with patch.object(w.lib,'move',side_effect=slow):
        w.run(lambda:w.execute_job(job))
        wait(lambda:w.lib.job_summary(job)[0]['completed']>=1)
        w.task_center()
        assert d.job==job and d.pause.isVisible()
        d.pause.click()
        assert w.paused.is_set()
        d.pause.click()
        assert not w.paused.is_set()
        d.stop.click()
        wait(lambda:not w.busy)
    assert d.resume.isVisible() and d.cancel.isVisible()
    first=w.lib.job_summary(job)[0]
    assert first['waiting'] and first['completed']
    # Move a single source out of reach. Retry must not duplicate the successes.
    missing=p/'湖畔留影-11.png'
    missing.rename(p/'saved.png')
    QTimer.singleShot(40,approve)
    d.resume.click()
    wait(lambda:not w.busy)
    assert d.retry.isVisible()
    d.filter.setCurrentIndex(1)
    assert d.table.rowCount()==1
    d.table.selectRow(0)
    app.processEvents()
    d.grab().save('build/tasks.png')
    d.resize(832,540)
    app.processEvents()
    assert d.width()<=850
    (p/'saved.png').rename(missing)
    QTimer.singleShot(40,approve)
    d.retry.click()
    wait(lambda:not w.busy)
    assert not d.retry.isVisible()
    assert d.undo.isVisible()
    assert w.lib.job_summary(job)[0]['completed']==12
    ops=w.lib.rows('select * from log where batch=?',job)
    assert len(ops)==12 and all(digest(Path(x['dst']))==digest(Path(x['src'])) for x in ops)
    w.toggle()
    d.filter.setCurrentIndex(0)
    app.processEvents()
    d.grab().save('build/tasks-dark.png')
    d.close()
    w.close()
    w.lib.db.close()
print('Task centre passed: pause, resume, interrupt, continue, isolate failure and retry')
