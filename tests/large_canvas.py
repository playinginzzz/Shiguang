
"""Synthetic scrolling test. No real photos, inference or production database."""
import os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QRect
from PIL import Image
from canvas import Canvas

a=QApplication([])
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    sizes=[(480,320),(320,480),(480,270),(360,360)]
    for i in range(200):
        Image.new("RGB",sizes[i%4],(i,40,160)).save(root/f'{i}.jpg')
    data=[dict(id=i,h=str(i%200),path=f'{i}.jpg',size='%d × %d'%sizes[i%4]) for i in range(10000)]
    w=Canvas(root)
    w.resize(1220,760)
    w.show()
    w.load(data)
    a.processEvents()
    for masonry in (False,True):
        w.columns=masonry
        w.arrange()
        a.processEvents()
        samples=[]
        checked=[]
        for step in range(100):
            t=time.perf_counter()
            w.verticalScrollBar().setValue(w.verticalScrollBar().maximum()*step//99)
            w.viewport().repaint()
            a.processEvents()
            samples.append((time.perf_counter()-t)*1000)
            rect=QRect(0,w.offset(),1200,760)
            ids=w.nearby(rect)
            checked.append(len(ids))
            assert ids
            if step%10==0:
                assert all(not b.intersects(rect) or i in ids for i,b in enumerate(w.boxes))
            for i in ids:
                assert w.hit(w.boxes[i].center())==i
        assert max(checked)<100
        print('masonry:',masonry,'max candidates:',max(checked),'median ms:',round(sorted(samples)[49],2))
    w.close()

