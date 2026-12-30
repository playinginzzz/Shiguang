"""Synthetic catalogue, no real media or service."""
import os,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
os.environ['QT_QPA_PLATFORM']='offscreen'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Window,QApplication,Qt
from PySide6.QtTest import QTest
from PySide6.QtCore import QTimer
from photo_search import offline
from canvas import pix
from model_library import LocalModels

a=QApplication([])
with tempfile.TemporaryDirectory() as tmp:
    w=Window(Path(tmp))
    try:
        w.indexTimer.stop()
        w.resize(980,700)
        w.show()
        w.lib.db.execute('begin')
        w.lib.db.executemany("""insert into photos(path,h,source,taken,size,state,descr,suggest)
            values(?,?,'本机','2025-10-01','256×192','待确认',?,'游戏截图')""",
            ((f'item-{i}.png',str(i),'聊天界面' if i%100==0 else '游戏界面，技能栏') for i in range(3000)))
        w.lib.db.commit()
        start=time.perf_counter()
        w.refresh()
        a.processEvents()
        first=time.perf_counter()-start
        reads=pix.cache_info().misses
        assert 0<reads<100,reads
        w.grid.verticalScrollBar().setValue(400)
        w.grid.select({0})
        writes=w.lib.db.total_changes
        start=time.perf_counter()
        w.search.setText('item-1919')
        entry=time.perf_counter()-start
        QTest.qWait(200)
        assert w.grid.count()==1
        w.search.clear()
        assert w.grid.count()==3000 and w.grid.selected=={0} and w.grid.offset()==400
        w.search.setText('找普通的软件截图，不要游戏截图')
        assert w.grid.count()==3000 and 'Enter' in w.filterBar.summary.toolTip()
        def execute(fn):
            with patch('vision.query_photos',side_effect=fn):
                QTest.keyClick(w.search,Qt.Key_Return)
                limit=time.monotonic()+4
                while w.busy and time.monotonic()<limit:QTest.qWait(20)
                assert not w.busy
        execute(lambda cfg,q:(offline(q),'本地解析'))
        assert w.grid.count()==30 and len(w.pendingView)==30
        assert '排除 游戏截图' in w.filterBar.summary.toolTip()
        with patch.object(w,'approve') as approve:
            w.proposals.click()
            approve.assert_called_once_with(ids=w.pendingView)
        w.search.clear()
        w.search.setText('找不可能命中的文字')
        execute(lambda cfg,q:(offline(q),'本地解析'))
        assert w.grid.count()==0 and '没有匹配' in w.filterBar.summary.toolTip()
        w.search.setText('找错误条件')
        with patch('desktop.traceback.print_exc'):
            execute(ValueError('条件无效'))
        assert w.grid.count()==3000 and '解析失败' in w.filterBar.summary.toolTip()
        w.search.clear()
        assert w.lib.db.total_changes==writes
        print(f'3000 rows · first paint {first:.3f}s · input {entry:.4f}s · thumbnail misses {reads} · no writes')
        verified=[]
        def check():
            dialog=a.activeModalWidget()
            verified.append(w.screen().availableGeometry().contains(dialog.frameGeometry()))
            dialog.reject()
        with patch('vision.inventory',return_value=[]):
            QTimer.singleShot(200,check)
            w.manageModels.click()
        assert verified==[True],verified
    finally:
        w.close()
        w.lib.db.close()
