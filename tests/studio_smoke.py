
import os, sys, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['QT_QPA_PLATFORM']='offscreen'
from desktop import Window,QApplication,Qt
from PySide6.QtTest import QTest
from PySide6.QtCore import QPoint,QTimer
from PIL import Image
a=QApplication([])
from PySide6.QtGui import QFontDatabase
for font in ['msyh.ttc','msyhbd.ttc']:
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+font)
with tempfile.TemporaryDirectory() as folder:
    p=Path(folder)
    import json
    weights=p/'old.gguf'
    weights.write_bytes(b'keep')
    prefs=p/'preferences.json'
    prefs.write_text(json.dumps(dict(engine='本地 llama.cpp（零端口）',gguf=str(weights),proj='old',
                                     model='custom-model:4b',strictLegacy=False,level='精细',
                                     autostart=False,root=str(p),unrelated='preserved')),'utf8')
    w=Window(p)
    migrated=json.loads(prefs.read_text('utf8'))
    assert migrated['engine']=='Ollama' and migrated['model']=='custom-model:4b'
    assert not migrated['autostart'] and migrated['root']==str(p) and migrated['unrelated']=='preserved'
    assert not {'gguf','proj','level','strictLegacy','cli','device'} & migrated.keys()
    assert weights.read_bytes()==b'keep'
    w.indexTimer.stop()
    w.show()
    for j in range(30):
        im=Image.new("RGB",[(400,260),(260,400),(360,240),(520,250)][j%4],['#3347a8','#a54228','#339a84','#908468','#f3b228'][j%5])
        im.putpixel((0,0),(j,0,0))
        path=p/f'photo-{j}.png'
        im.save(path)
        w.lib.add(path)
    for c in ['风景/海边','精选','人物','灵感素材']:w.lib.addcat(c)
    w.cfg['keys']['1']='精选'
    w.refresh()
    a.processEvents()
    from sidebar import COUNT
    def count(key):
        return w.nav.nodes[key].data(0,COUNT)
    assert [count(k) for k in (0,9,10,11)]==[30,22,8,0]
    w.lib.sql("update photos set taken='2024-02-02',source='Camera' where id=1")
    w.lib.sql("update photos set taken='2024-03-02',source='Camera' where id=2")
    w.refresh()
    for key,expected in [(10,8),('date:2024-02',1),('date:2024',2),('src:Camera',2),(0,30)]:
        node=w.nav.nodes[key]
        parent=node.parent()
        while parent:
            parent.setExpanded(True)
            parent=parent.parent()
        w.nav.scrollToItem(node)
        a.processEvents()
        QTest.mouseClick(w.nav.viewport(),Qt.LeftButton,pos=w.nav.visualItemRect(node).center())
        assert w.grid.count()==expected==count(key),(key,w.grid.count(),count(key))
    w.grid.setCurrentRow(0)
    w.classify('风景/海边')
    assert count('cat:风景')==count('cat:风景/海边')==1
    w.undoedit()
    assert count('cat:风景')==0
    w.lib.sql("update photos set locked=1,note=? where id=1",'IMG [2].jpg ["风景","游戏截图","风景"]')
    w.refresh()
    assert count('cat:风景')==count('cat:游戏截图')==1
    w.openalbum('游戏截图')
    assert w.grid.count()==1 and w.lib.photo(1)['cat']==''
    w.nav.setCurrentRow(0)
    w.lib.sql("update photos set taken='2026-01-01',locked=0,note=''")
    w.refresh()
    while w.pending:w.indexcolors()
    w.grid.setCurrentRow(0)
    QTest.keyClick(w.grid,Qt.Key_Down)
    assert w.grid.currentRow()>0
    QTest.keyClick(w.grid,Qt.Key_Up)
    assert w.grid.currentRow()==0
    w.favorite()
    w.grid.select({0,1})
    w.favorite()
    assert count(1)==2
    w.undoedit()
    assert count(1)==1
    w.setQuick('仅收藏')
    assert w.grid.count()==1
    w.filterBar.clear()
    assert w.grid.count()==30
    w.undoedit()
    assert count(1)==0
    w.applyquery(('', '', '9999', ['无匹配项'], [], False, False))
    assert w.grid.count()==0 and not w.filterBar.isHidden()
    assert w.empty.text()=='还没有符合条件的照片'
    w.filterBar.clear()
    assert w.grid.count()==30
    from photo_search import offline
    w.lib.sql("update photos set descr='聊天界面显示消息',state='待确认',suggest='其他' where id=1")
    w.lib.sql("update photos set descr='游戏界面内有聊天窗口',state='待确认',suggest='游戏截图' where id=2")
    phrase='找普通的软件截图，不要游戏截图'
    w.search.setText(phrase)
    assert w.grid.count()==30 and 'Enter' in w.filterBar.summary.toolTip()
    from unittest.mock import patch
    import time
    def search_idle():
        limit=time.monotonic()+5
        while w.busy and time.monotonic()<limit:QTest.qWait(20)
        assert not w.busy
    def delayed(cfg,q):
        assert cfg['_cancel'].wait(3)
        return offline(q),'AI 搜索'
    with patch('vision.query_photos',side_effect=delayed):
        w.aiSearch.click()
        assert w.grid.count()==30 and w.aiSearch.text()=='取消搜索'
        w.aiSearch.click()
        search_idle()
        assert w.grid.count()==30 and not w.search.text() and w.filter is None
    w.search.setText(phrase)
    with patch('vision.query_photos',return_value=(offline(phrase),'AI 搜索')):
        QTest.keyClick(w.search,Qt.Key_Return)
        search_idle()
    assert [r['id'] for r in w.grid.rows]==[1]
    w.filterBar.clear()
    assert w.grid.count()==30
    w.search.setText('聊天')
    assert {r['id'] for r in w.grid.rows}=={1,2}
    w.search.clear()
    assert w.grid.count()==30
    w.lib.sql("update photos set descr='',state='未识别',suggest='' where id in (1,2)")
    w.refresh()
    assert w.overview.isHidden()
    w.summaryButton.trigger()
    assert not w.overview.isHidden()
    w.summaryButton.trigger()
    from gallery_tools import photo_menu
    w.grid.select({0,1})
    def choose_fav():
        popup=a.activePopupWidget()
        if not popup:return
        action=next((item for item in popup.actions() if item.text()=='加入收藏'),None)
        if action:
            popup.setActiveAction(action)
            QTest.keyClick(popup,Qt.Key_Return)
        else:popup.close()
    QTimer.singleShot(100,choose_fav)
    photo_menu(w,w.grid.boxes[0].center()+QPoint(8,6-w.grid.offset()))
    assert count(1)==2
    w.undoedit()
    w.grid.select(set())
    w.grid.setCurrentRow(0)
    w.activateWindow()
    w.grid.setFocus()
    a.processEvents()
    def palette():
        dlg=a.activeModalWidget()
        dlg.field.setText('风海')
        dlg.grab().save('build/commands.png')
        QTest.keyClick(dlg.field,Qt.Key_Return)
    QTimer.singleShot(100,palette)
    QTest.keyClick(w.grid,Qt.Key_K,Qt.ControlModifier)
    w.activateWindow()
    a.processEvents()
    assert w.active=='风景/海边'
    w.nav.setCurrentRow(0)
    w.grid.setCurrentRow(0)
    w.inspect()
    a.processEvents()
    w.tag('旅行 日落')
    w.activateWindow()
    w.grid.setFocus()
    a.processEvents()
    w.grab().save('build/studio.png')
    QTest.keyClick(w.grid,Qt.Key_1)
    assert w.lib.rows('select album from edits where pid=1')[0]['album']=='精选'
    QTest.keyClick(w.grid,Qt.Key_X)
    assert w.grid.count()==29 and count(8)==1 and count(0)==29
    QTest.keyClick(w.grid,Qt.Key_Z,Qt.ControlModifier)
    assert w.grid.count()==30
    w.search.setFocus()
    QTest.keyClicks(w.search,'x1')
    assert w.search.text()=='x1'
    w.search.clear()
    w.dots[5].click()
    assert w.grid.count()==6
    w.dots[5].click()
    w.mode()
    w.resize(990,710)
    a.processEvents()
    w.grid.select({0,1})
    a.processEvents()
    w.grab().save('build/narrow.png')
    w.toggle()
    w.inspect()
    w.activateWindow()
    w.grid.setFocus()
    QTest.keyClick(w.grid,Qt.Key_Backslash,Qt.ControlModifier)
    assert w.side.isHidden()
    w.grid.setCurrentRow(0)
    def advance():
        dlg=a.activeModalWidget()
        dlg.view.adjust(2)
        assert dlg.view.factor==2
        QTest.keyClick(dlg,Qt.Key_F)
        assert dlg.strip.isHidden()
        QTest.keyClick(dlg,Qt.Key_F)
        QTest.keyClick(dlg,Qt.Key_Right)
        QTest.keyClick(dlg,Qt.Key_Space)
    QTimer.singleShot(100,advance)
    QTimer.singleShot(1000,lambda:a.activeModalWidget() and a.activeModalWidget().reject())
    QTest.keyClick(w.grid,Qt.Key_Space)
    assert w.grid.currentRow()==1
    w.grid.verticalScrollBar().setValue(0)
    v=w.grid.viewport()
    QTest.mousePress(v,Qt.LeftButton,pos=QPoint(2,2))
    QTest.mouseMove(v,QPoint(450,130))
    QTest.mouseRelease(v,Qt.LeftButton,pos=QPoint(450,130))
    assert len(w.ids())>=2
    w.tag('测试批量')
    assert all('测试批量' in w.lib.photo(i)['manual'] for i in w.ids())
    w.undoedit()
    assert all('测试批量' not in w.lib.photo(i)['manual'] for i in w.ids())
    assert all((p/f'photo-{i}.png').exists() for i in range(30))
    from PySide6.QtWidgets import QRadioButton,QPushButton,QMessageBox
    from unittest.mock import patch
    import time
    def settle():
        deadline=time.monotonic()+5
        while w.busy and time.monotonic()<deadline:QTest.qWait(20)
        assert not w.busy
    def add_files(files,auto):
        def accept():
            dlg=a.activeModalWidget()
            radios=dlg.findChildren(QRadioButton)
            assert radios[int(w.cfg['auto'])].isChecked()
            radios[int(auto)].click()
            next(b for b in dlg.findChildren(QPushButton) if b.text()=='开始导入').click()
        QTimer.singleShot(50,accept)
        w.add(files)
        settle()
    w.nav.setCurrentRow(10)
    w.selectAllButton.click()
    assert len(w.ids())==8 and w.selectAllButton.text()=='取消全选'
    w.selectAllButton.click()
    assert not w.ids()
    w.nav.setCurrentRow(0)
    w.selectAllButton.click()
    assert len(w.ids())==30
    w.cfg['policy']='全部审核'
    files=[]
    for j in range(4):
        path=p/f'import-{j}.png'
        Image.new('RGB',(128,96),(20,50,min(j,2))).save(path)
        files.append(str(path))
    with patch.object(w,'identify',return_value='测试完成') as identify:
        add_files([files[0],str(p/'photo-0.png')],False)
        assert w.importNotice.isVisible() and w.importIds==(31,)
        identify.assert_not_called()
        w.importSort.click()
        settle()
        identify.assert_called_once_with([31])
        assert w.importNotice.isHidden()
        add_files(files[1:2],False)
        w.importLater.click()
        assert w.importNotice.isHidden()
        identify.reset_mock()
        add_files(files[2:],True)
        identify.assert_called_once_with([33])
        assert w.importNotice.isHidden()
        add_files(files,True)
        identify.assert_called_once_with([33])
    assert all(Path(f).exists() for f in files)
    from PySide6.QtWidgets import QListWidget
    w.lib.sql("update photos set tags='旅行 湖泊',manual='旅行 相机' where id>=31")
    w.refresh()
    def choose_pair():
        w.grid.selected={i for i,r in enumerate(w.grid.rows) if r['id'] in (31,32)}
        assert len(w.grid.selected)==2
    choose_pair()
    def check_tag():
        dialog=a.activeModalWidget()
        tags=dialog.findChild(QListWidget)
        for j in range(tags.count()):
            if tags.item(j).data(Qt.UserRole)=='旅行':tags.item(j).setCheckState(Qt.Checked)
        dialog.accept()
    QTimer.singleShot(20,check_tag)
    w.remove_tags()
    assert w.lib.photo(31)['tags']=='湖泊' and w.lib.photo(32)['manual']=='相机'
    assert w.lib.photo(33)['tags']=='旅行 湖泊'
    w.undoedit()
    assert w.lib.photo(31)['tags']=='旅行 湖泊' and w.lib.photo(32)['manual']=='旅行 相机'
    choose_pair()
    with patch('photo_files.recycle_original') as recycle:
        QTimer.singleShot(20,lambda:a.activeModalWidget().reject())
        w.recycle_selected()
        recycle.assert_not_called()
    from PySide6.QtWidgets import QTabWidget
    def save_preferences():
        dlg=a.activeModalWidget()
        assert dlg.findChild(QTabWidget).count()==2
        next(b for b in dlg.findChildren(QPushButton) if b.text()=='保存设置').click()
    QTimer.singleShot(40,save_preferences)
    w.settings()
    w.albumNodes['风景'].setExpanded(False)
    w.close()
    w.lib.db.close()
    w=Window(p)
    assert not w.albumNodes['风景'].isExpanded()
    assert 'strictLegacy' not in w.cfg and w.cfg['engine']=='Ollama'
    w.close()
    w.lib.db.close()
print('Studio smoke passed')
