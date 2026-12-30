import io, json, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from library import Library,digest
import vision

class Release(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.lib=Library(self.root/'lib')
        self.cfg=dict(root=str(self.root),engine='Ollama',level='均衡',model=vision.DEFAULT)
        self.src=[]
        self.ids=[]
        for n in range(3):
            p=self.root/f'{n}.png'
            Image.new('RGB',(20,10),(n,15,50)).save(p)
            self.src.append(p)
            self.ids.append(self.lib.add(p))
        self.lib.addcat('测试/天空')

    def tearDown(self):
        self.lib.db.close()
        self.tmp.cleanup()

    def reopen(self):
        self.lib.db.close()
        self.lib=Library(self.root/'lib')

    def enqueue(self):
        return self.lib.enqueue('移动',[(i,'测试/天空') for i in self.ids],self.cfg)

    def run_items(self,job,n=3):
        self.lib.run_job(job,lambda items,fn,k:[fn(x) for x in items[:n]],lambda _:None)

    def test_archive_outcomes(self):
        i=self.ids[0]
        p=self.src[0]
        h=digest(p)
        for kind in ('复制','移动','移动'):
            job=self.lib.enqueue(kind,[(i,'测试/天空')],self.cfg)
            self.run_items(job)
            detail=self.lib.job_details(job)[0]
            if kind=='复制':
                self.assertIn('已复制 1',self.lib.job_result(job))
                self.assertEqual(Path(detail['original']),p)
                dst=Path(detail['destination'])
                self.assertEqual(digest(dst),h)
                self.assertEqual(self.lib.photo(i)['state'],'已复制')
            else:
                self.assertEqual(detail['status'],'跳过')
                self.assertIn('保留原图',detail['error'])
                self.assertIn(str(dst),detail['error'])
                self.assertIn('已移动 0',self.lib.job_result(job))
                self.assertEqual(digest(p),h)
        job=self.lib.enqueue('移动',[(self.ids[1],'测试/天空')],self.cfg)
        self.run_items(job)
        moved=self.lib.job_details(job)[0]
        self.assertFalse(self.src[1].exists())
        self.assertEqual(Path(moved['original']),self.src[1])
        self.assertTrue(Path(moved['destination']).is_file())
        same=self.lib.enqueue('移动',[(self.ids[1],'测试/天空')],self.cfg)
        self.run_items(same)
        self.assertIn('原图已在目标位置',self.lib.job_details(same)[0]['error'])
        self.assertIn('已移动 0',self.lib.job_result(same))

    def test_batch_resume_undo_conflict(self):
        job=self.enqueue()
        self.run_items(job,1)
        self.reopen()
        self.assertEqual(self.lib.pending_jobs()[0]['n'],2)
        self.run_items(job)
        self.assertFalse(self.lib.pending_jobs())
        ops=self.lib.rows('select * from log where batch=? order by id desc',job)
        self.assertEqual(len(ops),3)
        self.src[0].write_bytes(b'other')
        for op in ops[:2]:self.lib.undo(op)
        with self.assertRaises(FileExistsError):self.lib.undo(ops[2])
        self.assertEqual(self.src[0].read_bytes(),b'other')
        self.assertTrue(Path(ops[2]['dst']).exists())
        self.assertEqual(digest(self.src[1]),ops[1]['h'])
        self.assertEqual(digest(self.src[2]),ops[0]['h'])

    def test_crash_after_rename_and_during_undo(self):
        job=self.enqueue()
        with patch.object(self.lib,'finish',side_effect=SystemExit):
            with self.assertRaises(SystemExit):self.run_items(job)
        self.reopen()
        self.assertEqual(self.lib.pending_jobs()[0]['n'],2)
        op=self.lib.rows('select * from log')[0]
        self.assertEqual(op['status'],'完成')
        with patch.object(self.lib,'finish',side_effect=SystemExit):
            with self.assertRaises(SystemExit):self.lib.undo(op)
        self.reopen()
        self.assertEqual(self.lib.rows('select status from log order by id'),[dict(status='已撤销'),dict(status='已恢复')])
        self.assertTrue(self.src[0].exists())
        self.assertEqual(Path(self.lib.photo(self.ids[0])['path']),self.src[0])

    def test_both_exist_after_interruption(self):
        def interrupt(a,b,h):
            b.write_bytes(a.read_bytes())
            raise SystemExit
        job=self.enqueue()
        with patch('library.transfer',interrupt):
            with self.assertRaises(SystemExit):self.run_items(job)
        self.reopen()
        op=self.lib.rows('select * from log')[0]
        self.assertIn('核对',op['status'])
        self.assertEqual(digest(self.src[0]),digest(Path(op['dst'])))
        self.assertEqual(self.lib.pending_jobs()[0]['n'],2)
        self.lib.dismiss(job)
        self.assertFalse(self.lib.pending_jobs())

    def test_offline_then_resume(self):
        job=self.lib.enqueue('识别',[(i,'') for i in self.ids],self.cfg)
        with patch('vision.preflight'),patch('vision.infer',side_effect=vision.Offline):
            with self.assertRaises(vision.Offline):self.run_items(job)
        self.reopen()
        self.assertEqual(self.lib.pending_jobs()[0]['n'],3)
        with patch('vision.preflight'),patch('vision.infer',return_value=dict(category='测试/天空',description='天空',tags=['天空'],uncertain=False)):
            self.run_items(job)
        self.assertEqual(len(self.lib.rows("select * from items where job=? and status='完成'",job)),3)
        self.assertFalse(self.lib.rows('select * from log'))

    def test_tree_merge(self):
        self.run_items(self.enqueue())
        self.lib.addcat('旅行/天空')
        self.lib.addcat('测试/月亮')
        self.lib.sql("insert into edits(pid,album) values(?,?)",self.ids[0],'测试/天空')
        with self.assertRaises(ValueError):self.lib.rename_tree('测试','测试/天空/子类')
        self.lib.rename_tree('测试','旅行')
        self.assertEqual(set(self.lib.cats()),{'旅行','旅行/天空','旅行/月亮'})
        self.assertEqual(self.lib.photo(self.ids[1])['cat'],'旅行/天空')
        self.assertEqual(self.lib.rows('select album from edits')[0]['album'],'旅行/天空')
        self.assertEqual(Path(self.lib.photo(self.ids[1])['path']),self.root/'本机'/'天空'/'1.png')

    def test_download_retry_cancel(self):
        stop=threading.Event()
        with patch('vision.connect',side_effect=[[],[],[{'name':'x'}]]),patch('vision.request',side_effect=[vision.Offline(),io.BytesIO(b'{"status":"success"}\n'),{'capabilities':['vision']}]),patch.object(stop,'wait',return_value=False):
            self.assertIn('下载完成',vision.pull('x',print,stop))
        with patch('vision.connect',side_effect=[[],[{'name':'x'}]]),patch('vision.request',side_effect=[io.BytesIO(b'{"status":"success"}\n'),{'capabilities':[]}]):
            with self.assertRaisesRegex(ValueError,'不支持图片'):vision.pull('x',print,stop)
        stop.set()
        with patch('vision.connect') as connect:
            self.assertIn('停止',vision.pull('x',print,stop))
            connect.assert_not_called()

    def test_no_autostart(self):
        with patch('vision.request',side_effect=vision.Offline),patch('vision.subprocess.Popen') as popen:
            with self.assertRaises(vision.Offline):vision.connect(False)
            popen.assert_not_called()

    def test_no_model(self):
        with patch('vision.connect',return_value=[]):
            with self.assertRaisesRegex(ValueError,'未安装'):vision.preflight(self.cfg)

    def test_upgrade_old_library(self):
        # The original schema cannot contain an index over a not-yet-existing column.
        self.lib.sql('drop index if exists log_batch')
        self.lib.sql('alter table log drop column batch')
        self.lib.sql('alter table log drop column reverses')
        self.reopen()
        import sqlite3
        backup=sqlite3.connect(self.root/'lib'/'library-before-3.db')
        try:
            self.assertEqual(backup.execute('select count(*) from photos').fetchone()[0],3)
            self.assertNotIn('batch',[r[1] for r in backup.execute('pragma table_info(log)')])
        finally:backup.close()
        self.run_items(self.enqueue())
        self.assertEqual(len(self.lib.rows('select batch from log')),3)

    def test_description_only_without_destination(self):
        self.cfg.update(root='',only=True)
        self.lib.sql("update photos set manual='保留',cat='测试/天空',state='已整理'")
        job=self.lib.enqueue('识别',[(self.ids[0],'')],self.cfg)
        self.reopen()
        with patch('vision.preflight'),patch('vision.infer',return_value=dict(description='山',tags=['山'])):
            self.run_items(job)
        r=self.lib.photo(self.ids[0])
        self.assertEqual((r['cat'],r['manual'],r['state'],r['descr']),('测试/天空','保留','已整理','山'))
        self.assertFalse(self.lib.rows('select * from log'))
        self.assertTrue(self.src[0].exists())

    def test_safe_relink(self):
        new=self.root/'new'
        new.mkdir()
        self.src[0].rename(new/self.src[0].name)
        self.src[1].rename(new/self.src[1].name)
        (new/self.src[1].name).write_bytes(b'changed')
        self.lib.relink(self.root,new)
        self.assertEqual(Path(self.lib.photo(self.ids[0])['path']),new/self.src[0].name)
        self.assertEqual(Path(self.lib.photo(self.ids[1])['path']),self.src[1])

