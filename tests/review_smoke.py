"""A long group, an ambiguous item and a protected category in the review dialog."""
import os,sys,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6.QtWidgets import QApplication,QInputDialog
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PIL import Image

from desktop import Window
from review import Review,suggestions,PAGE
from library import digest

app=QApplication([])
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    w=Window(root/'library')
    w.indexTimer.stop()
    w.show()
    w.cfg['root']=str(root/'target')
    Path(w.cfg['root']).mkdir()
    with w.lib.lock,w.lib.db:
        w.lib.sql('begin')
        for n in range(PAGE+7):
            p=root/f'shot-{n}.png'
            Image.new('RGB',(23,16),(n,74,80)).save(p)
            pid=w.lib.add(p)
            c='动物' if n<PAGE+5 else '风景/远山'
            w.lib.sql("update photos set suggest=?,state='待确认' where id=?",c,pid)
            w.lib.sql('insert into decisions values(?,?,?)',pid,94 if n>0 else 34,'旧版九类')
    w.refresh()
    dlg=Review(w,suggestions(w.lib))
    dlg.show()
    app.processEvents()
    assert dlg.photos.count()==PAGE and not dlg.submit.isEnabled()
    QTest.mouseClick(dlg.photos.viewport(),Qt.LeftButton,pos=dlg.photos.visualItemRect(dlg.photos.item(0)).center())
    assert dlg.selected=={1}
    dlg.next.click()
    assert dlg.photos.count()==5
    dlg.toggle_one(dlg.photos.item(0))
    assert dlg.selected=={1,PAGE+1}
    with patch.object(QInputDialog,'getItem',return_value=('动物/猫',True)):dlg.reassign()
    assert dlg.destination(1)=='动物/猫' and dlg.destination(PAGE+1)=='动物/猫' and dlg.destination(2)=='动物'
    dlg.target.setCurrentText('动物/其他')
    assert dlg.destination(2)=='动物/其他'
    dlg.mark(True)
    assert len(dlg.pairs())==PAGE+7
    assert dlg.destination(PAGE+7)=='风景/远山'
    dlg.check.click()
    assert dlg.selected=={1} and dlg.photos.count()==1
    assert dlg.pairs()==[(1,'动物/猫')]
    assert str(Path(w.cfg['root'])/'本机'/'猫') in dlg.where.toolTip()
    dlg.mode.setCurrentIndex(1)
    assert dlg.submit.text()=='确认移动 1 张'
    dlg.reject()
    assert not list(Path(w.cfg['root']).iterdir())
    assert all(digest(Path(r['path']))==r['h'] for r in w.lib.rows('select * from photos'))
    assert w.lib.rows('select count(*) n from log')[0]['n']==0
    w.close()
    w.lib.db.close()
print('Review selection, paging, native paths, overrides and cancellation passed')
