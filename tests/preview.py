"""Optional local screenshots with Windows sample wallpapers. Never move originals."""
import os,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['QT_QPA_PLATFORM']='offscreen'
from desktop import Window,QApplication,QTimer,QTabWidget
from PySide6.QtGui import QFontDatabase
app=QApplication([])
for f in ('msyh.ttc','msyhbd.ttc'):QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+f)
with tempfile.TemporaryDirectory() as tmp:
    w=Window(Path(tmp))
    w.show()
    w.indexTimer.stop()
    for name in ['人像','风景/山川','旅行','壁纸']:w.lib.addcat(name)
    paths=sorted(Path(os.environ['WINDIR'],'Web','Wallpaper').rglob('*.jpg'))
    for k,p in enumerate(paths[:24]):
        i=w.lib.add(p)
        album=['风景/山川','旅行','人像','壁纸'][k%4]
        w.lib.sql('insert into edits(pid,album) values(?,?)',i,album)
        w.lib.sql('update photos set taken=?,source=? where id=?',f'2026-{12-k//8:02d}-01','Windows',i)
    w.refresh()
    w.grid.setCurrentRow(0)
    app.processEvents()
    w.grab().save('build/gallery31.png')
    def capture(name):
        d=app.activeModalWidget()
        if name=='sorting32':d.findChild(QTabWidget).setCurrentIndex(1)
        if name=='models31':d.findChild(QTabWidget).setCurrentIndex(0)
        app.processEvents()
        d.grab().save('build/'+name+'.png')
        d.reject()
    w.lib.sql("update photos set suggest='风景/自然',state='新分类' where id<7")
    for name,fn in [('detail31',w.viewer),('models31',lambda:w.settings(True)),('review31',w.approve),('settings31',w.settings)]:
        QTimer.singleShot(150,lambda:capture(name))
        fn()
    if Path('build/clip.onnx').exists() and any(p.name=='img28.jpg' for p in paths[:24]):
        import similarity,similar_ui,clip_model,threading
        clip_model.install(Path('build/clip.onnx'),similarity.model(w.lib))
        pid=w.lib.rows("select id from photos where path like '%img28.jpg'")[0]['id']
        groups,skipped=similarity.compare(w.lib,pid,True,.83,threading.Event(),lambda *_:None)
        assert not skipped and groups
        print([(Path(r['path']).name,round(s,3)) for r,s in groups[0][:6]])
        QTimer.singleShot(300,lambda:capture('similar32'))
        similar_ui.results(w,groups)
    QTimer.singleShot(150,lambda:capture('sorting32'))
    w.settings()
    w.close()
    w.lib.db.close()
