import tempfile,sys,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['QT_QPA_PLATFORM']='offscreen'
from desktop import QApplication,Window,QTimer
from PIL import Image
a=QApplication([])
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    w=Window(p)
    w.show()
    for i in range(10):
        f=p/f'{i}.png'
        Image.new('RGB',(500,320),(i*20,100,100)).save(f)
        w.lib.add(f)
    w.refresh()
    a.processEvents()
    assert w.grid.count()==10
    w.toggle()
    w.grid.setCurrentRow(0)
    w.favorite()
    w.nav.setCurrentRow(1)
    assert w.grid.count()==1
    w.nav.setCurrentRow(0)
    for cb in [w.viewer,w.settings,lambda:w.settings(True)]:
        QTimer.singleShot(150,lambda:a.activeModalWidget().reject())
        cb()
    w.close()
    w.lib.db.close()
print('UI smoke passed')
