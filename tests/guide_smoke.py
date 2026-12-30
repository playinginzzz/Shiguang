import os,sys,tempfile,time,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['QT_QPA_PLATFORM']='offscreen'
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QPushButton,QLineEdit,QTabWidget,QMessageBox
from PySide6.QtCore import QTimer
from desktop import Window
from model_library import LocalModels,Recommendations,RECOMMENDED
import vision

a=QApplication([])
def wait(condition):
    deadline=time.monotonic()+4
    while not condition():
        a.processEvents()
        time.sleep(.01)
        assert time.monotonic()<deadline

def click(d,name):
    next(b for b in d.findChildren(QPushButton) if b.text()==name).click()

def modal(button,fn):
    ok=[]
    def work():
        d=a.activeModalWidget()
        try:
            fn(d)
            ok.append(True)
        except Exception:
            traceback.print_exc()
            d.reject()
    QTimer.singleShot(60,work)
    button.click()
    assert ok

with tempfile.TemporaryDirectory() as temp,patch('vision.inventory',return_value=[]) as probe:
    home=Path(temp)
    w=Window(home)
    w.show()
    w.resize(980,700)
    g=w.guide
    g.begin()
    wait(lambda:'未找到' in g.note.text())
    assert g.step==0 and w.manageModels.isVisible()
    g.skip.click()
    assert g.step==1
    g.dismiss()
    assert g.isHidden()
    probe.return_value=[dict(name='local:4b',size=4500000000,quant='Q4_K_M',vision=True,error='')]
    modal(w.openSettings,lambda d:click(d,'重新打开快速上手'))
    wait(lambda:'保存或跳过' in g.note.text())
    assert g.step==0 and w.cfg['model']==vision.DEFAULT
    g.skip.click()
    assert g.step==1
    def storage(d):
        assert d.findChild(QTabWidget).currentIndex()==1
        d.findChild(QLineEdit).setText(str(home))
        click(d,'保存设置')
    modal(w.openSettings,storage)
    assert w.cfg['root']==str(home) and g.step==2
    g.dismiss()
    g.begin()
    wait(lambda:g.step==2)
    def models(d):
        table=d.findChild(LocalModels)
        wait(lambda:table.rowCount()==2)
        table.search.setText('q4')
        assert table.isRowHidden(1) and not table.isRowHidden(0)
        table.search.clear()
        table.pick(1,0)
        assert d.findChild(QTabWidget).currentIndex()==1
        catalog=d.findChild(Recommendations)
        catalog.search.setText('gemma 4b')
        found=[i for i in range(catalog.rowCount()) if not catalog.isRowHidden(i)]
        assert len(found)==1 and catalog.item(found[0],2).text()=='可下载'
        catalog.pick(found[0],0)
        assert catalog.model.currentText()=='gemma3:4b'
        catalog.search.clear()
        catalog.pick(0,0)
        assert catalog.model.currentText()==vision.DEFAULT
        def confirm():
            box=a.activeModalWidget()
            next(b for b in box.buttons() if b.text()=='确认下载').click()
        QTimer.singleShot(50,confirm)
        click(d,'开始下载')
        wait(lambda:not w.busy)
        assert d.findChild(QTabWidget).currentIndex()==0
        click(d,'保存设置')
    def fake(name,progress,cancel):
        probe.return_value=probe.return_value+[dict(name=name,size=2,quant='Q4',vision=True,error='')]
        return '下载完成'
    with patch('vision.pull',side_effect=fake):modal(w.manageModels,models)
    assert w.cfg['model']==vision.DEFAULT
    from PIL import Image
    image=home/'fixture.png'
    Image.new('RGB',(16,16),'red').save(image)
    w.lib.add(image)
    modal(w.openSettings,lambda d:click(d,'重新打开快速上手'))
    wait(lambda:'保存或跳过' in g.note.text())
    assert g.step==0 and w.cfg['root']==str(home)
    g.skip.click()
    assert g.step==1
    g.skip.click()
    assert g.step==2 and g.isVisible()
    g.skip.click()
    assert g.isHidden()
    w.close()
    w.lib.db.close()
    print('Guide, storage, skip/restart, native list, simulated download and save OK')
