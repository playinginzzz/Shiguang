"""Exercise the actual Qt history buttons in a temporary gallery."""
from pathlib import Path
import os,sys,tempfile,time
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['QT_QPA_PLATFORM']='offscreen'
from desktop import QApplication,Window,QTimer,QPushButton,QTableWidget,QMessageBox
from PIL import Image

app=QApplication([])
from PySide6.QtGui import QFontDatabase
for font in ['msyh.ttc','msyhbd.ttc']:
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+font)
with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    w=Window(root)
    w.show()
    w.cfg['root']=td
    w.cfg['filing']='移动'
    w.lib.addcat('新建/测试')
    pairs=[]
    for n in range(3):
        p=root/f'{n}.png'
        Image.new('RGB',(32,32),(30,70,n)).save(p)
        pairs.append((w.lib.add(p),'新建/测试'))
    job=w.lib.enqueue('移动',pairs,w.cfg)
    w.update_jobs()
    assert w.resumeButton.isVisible()
    w.execute_job(job)
    w.update_jobs()
    assert not w.resumeButton.isVisible()
    def undo():
        d=app.activeModalWidget()
        d.grab().save('build/history.png')
        table=d.findChild(QTableWidget)
        assert table.rowCount()==3
        b=next(b for b in d.findChildren(QPushButton) if b.text()=='撤销整批')
        assert b.isEnabled()
        b.click()
    QTimer.singleShot(80,undo)
    QTimer.singleShot(2000,lambda:app.activeModalWidget() and app.activeModalWidget().reject())
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):w.history()
    end=time.monotonic()+10
    while w.busy and time.monotonic()<end:
        app.processEvents()
        time.sleep(.01)
    assert all((root/f'{n}.png').exists() for n in range(3))
    assert len(w.lib.rows("select * from log where status='已撤销'"))==3
    assert 'level' not in w.cfg
    w.lib.addcat('游戏截图')
    w.lib.sql("update photos set state='待确认',suggest='人物' where id=3")
    checked=[]
    def review_dialog():
        dlg=app.activeModalWidget()
        if not dlg:
            QTimer.singleShot(50,review_dialog)
            return
        checked.append(dlg.windowTitle())
        assert all((root/f'{n}.png').exists() for n in range(3))
        buttons=dlg.findChildren(QPushButton)
        next(b for b in buttons if b.text()=='全部选择').click()
        assert dlg.mode.currentIndex()==1
        assert dlg.original.toolTip() and dlg.where.toolTip()
        next(b for b in buttons if b.text()=='确认移动 2 张').click()
    def wait():
        end=time.monotonic()+10
        while w.busy and time.monotonic()<end:
            app.processEvents()
            time.sleep(.01)
        assert not w.busy
    data=[dict(category=c,tags=['游戏截图'],description='游戏画面',uncertain=False) for c in ['游戏截图/角色','游戏/战斗']]
    with patch('vision.preflight'),patch('vision.infer',side_effect=data):
        QTimer.singleShot(60,review_dialog)
        w.organize([1,2])
        wait()
    assert checked==['确认整理结果'] and (root/'2.png').exists()
    assert not w.undoMove.isHidden()
    assert all(w.lib.photo(i)['cat']=='游戏截图' for i in [1,2])
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
        w.undoMove.click()
        wait()
    assert all((root/f'{n}.png').exists() for n in range(3))
    assert w.undoMove.isHidden()
    w.close()
    w.lib.db.close()
print('History GUI and batch restore passed')
