"""Exercise detail controls against an isolated test catalogue. No external service required."""
import os,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from PIL import Image
from desktop import Window
from details_ui import Editor
from focus import Focus
import vision,catalog_details as details

app=QApplication([])
app.setStyle('Fusion')
for font in ('msyh.ttc','msyhbd.ttc'):QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+font)

def wait_for(w):
    stop=time.monotonic()+5
    while w.busy and time.monotonic()<stop:QTest.qWait(20)
    assert not w.busy
    app.processEvents()

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    w=Window(root/'lib')
    w.indexTimer.stop()
    w.show()
    for j in range(7):
        file=root/f'{j}.png'
        Image.new('RGB',(480,300),(23,80+j,199)).save(file)
        w.lib.add(file)
    sample=dict(tags=['湖泊','New York','松林'],description='湖面倒映着晨光，远处有雪山。',labels={'风景':90,'建筑':16})
    with patch('vision.infer',return_value=sample):vision.recognize(w.lib,1,w.cfg)
    w.lib.addcat('旅行')
    w.lib.addcat('物品')
    w.lib.sql("insert into edits(pid,album) values(1,'旅行')")
    w.refresh()
    w.grid.setCurrentRow(0)
    w.inspect()
    app.processEvents()
    panel=w.panel
    assert sample['description']==panel.fields['description'].text()
    assert 'New York' in panel.fields['tags'].text()
    assert '风景 90' in panel.fields['reason'].text()
    panel.lockButton.click()
    assert details.get(w.lib,1)['protected']
    w.classify('物品')
    assert details.get(w.lib,1)['album']=='旅行'
    w.undoedit()
    assert not details.get(w.lib,1)['protected']
    caption='蓝色湖面上有阳光，前景散落着绿色树木。' * 6
    with patch('catalog_details.caption_from_image',return_value=caption):
        dialog=Editor(panel,w,details.get(w.lib,1))
        dialog.show()
        dialog.create.click()
        wait_for(w)
        assert dialog.caption.toPlainText()==caption
        dialog.reject()
        assert not details.get(w.lib,1)['caption']
        dialog=Editor(panel,w,details.get(w.lib,1))
        dialog.show()
        dialog.create.click()
        wait_for(w)
        dialog.terms.setPlainText('松林，纽约，湖泊')
        dialog.apply.click()
        app.processEvents()
        r=details.get(w.lib,1)
        assert details.description(r)==caption and details.tags(r)==['松林','纽约','湖泊']
        assert details.raw_tags(r)==sample['tags']
        assert panel.fields['description'].text()==caption
    w.search.setText('绿色树木')
    assert w.grid.count()==1
    w.search.clear()
    w.grid.setCurrentRow(0)
    dlg=Focus(w,True)
    dlg.show()
    app.processEvents()
    assert dlg.fields['description'].text()==caption
    dlg.tags.setText('摘录')
    dlg.tags.setModified(True)
    dlg.display(1)
    assert dlg.fields['description'].text()!=caption and not dlg.tags.text()
    assert w.lib.photo(1)['manual']=='摘录' and not w.lib.photo(2)['manual']
    dlg.display(0)
    dlg.undo()
    dlg.undo()
    assert dlg.fields['description'].text()==sample['description']
    assert details.tags(details.get(w.lib,1))==sample['tags']
    dlg.reject()
    w.close()
    w.lib.db.close()
print('Details, category protection, cancellation, search and undo passed')
