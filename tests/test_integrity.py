"""Regressions for duplicate selection, fresh suggestions and reversible operations."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from library import Library, digest
from photo_files import recycle_original
import vision


class Integrity(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.lib = Library(self.root/'index')
        self.addCleanup(lambda:self.lib.db.close())
        self.original = self.root/'first.png'
        Image.new('RGB', (50,40), 'purple').save(self.original)
        self.first = self.lib.add(self.original)
        self.cfg = dict(level='大类', engine='Ollama', model=vision.DEFAULT,
                        policy='全部审核', root=str(self.root))
        self.lib.addcat('风景')
        self.lib.addcat('建筑')

    def copy(self,name):
        p=self.root/name
        shutil.copy2(self.original,p)
        return self.lib.add(p)

    def reopen(self):
        self.lib.db.close()
        self.lib=Library(self.root/'index')

    def run_job(self,pid,**kwargs):
        job=self.lib.enqueue('识别',[(pid,'')],dict(self.cfg,**kwargs))
        self.lib.run_job(job,lambda items,do,_:[do(t) for t in items],lambda _:None,review_first=True)
        return self.lib.rows('select * from items where job=?',job)[0]

    def classify(self,pid,name,**kwargs):
        payload=dict(description=name+'照片',tags=[name],labels={name:91})
        with patch('vision.infer',return_value=payload) as infer,patch('vision.preflight'):
            result=self.run_job(pid,**kwargs)
            self.assertEqual(result['status'],'完成')
            infer.assert_called_once()
        return self.lib.photo(pid)

    def test_last_survivor_can_be_identified(self):
        second=self.copy('other.png')
        self.assertEqual(self.lib.photo(second)['state'],'重复')
        with patch('photo_files.recycle',side_effect=lambda p,h:p.rename(self.root/'removed')):
            recycle_original(self.lib,self.first)
        self.assertEqual(self.lib.photo(second)['state'],'未识别')
        self.assertEqual(self.classify(second,'建筑',only=True,force=True)['tags'],'建筑')

    def test_reopen_old_duplicates_and_restore(self):
        second=self.copy('second.png')
        third=self.copy('third.png')
        self.lib.sql('insert into edits(pid,trash) values(?,2)',self.first)
        self.reopen()
        self.assertEqual(self.lib.photo(second)['state'],'未识别')
        self.assertEqual(self.lib.photo(third)['state'],'重复')
        self.lib.add(self.original)
        rows=self.lib.rows("select id from photos where state!='重复'")
        self.assertEqual(len(rows),1)
        self.assertEqual(self.lib.rows('select trash from edits where pid=?',self.first)[0]['trash'],0)

    def test_new_file_after_removal(self):
        self.lib.sql('insert into edits(pid,trash) values(?,2)',self.first)
        second=self.copy('elsewhere.png')
        self.assertEqual(self.lib.photo(second)['state'],'未识别')

    def test_refresh_pending_classification(self):
        self.classify(self.first,'风景')
        self.lib.sql("update photos set manual='手动标签' where id=?",self.first)
        updated=self.classify(self.first,'建筑',only=True,force=True)
        self.assertEqual((updated['state'],updated['suggest'],updated['manual']),('待确认','建筑','手动标签'))
        self.assertIn('建筑',self.lib.explanation(self.first))
        self.assertTrue(self.original.is_file())
        with patch('vision.infer') as infer,patch('vision.preflight') as pre:
            self.run_job(self.first)
            infer.assert_not_called()
            pre.assert_not_called()
        self.assertEqual(self.lib.photo(self.first)['suggest'],'建筑')

    def test_invalid_refresh_preserves_prior_result(self):
        before=self.classify(self.first,'风景')
        with patch('vision.infer',return_value={}),patch('vision.preflight'):
            with self.assertRaises(ValueError):
                self.run_job(self.first,force=True,only=True)
        self.assertEqual(before,self.lib.photo(self.first))

    def test_undo_chain_requires_newest_first(self):
        self.lib.move(self.first,'风景',self.root)
        self.lib.move(self.first,'建筑',self.root,copy=True)
        move,copy=self.lib.rows('select * from log order by id')
        with self.assertRaises(ValueError):
            self.lib.undo(move)
        with patch('photo_files.recycle',side_effect=lambda p,h:p.rename(self.root/'removed')):
            self.lib.undo(copy)
        self.lib.undo(move)
        self.assertEqual(digest(self.original),move['h'])

    def test_move_undo_restores_suggestion(self):
        old=self.classify(self.first,'风景')
        self.lib.move(self.first,'风景',self.root)
        self.lib.undo(self.lib.rows('select * from log')[0])
        now=self.lib.photo(self.first)
        for field in ('state','suggest','cat','path'):
            self.assertEqual(now[field],old[field])

    def test_move_and_undo_after_copy(self):
        self.lib.move(self.first,'建筑',self.root,copy=True)
        self.lib.move(self.first,'风景',self.root)
        copy,move=self.lib.rows('select * from log order by id')
        self.lib.undo(move)
        self.assertEqual(self.lib.photo(self.first)['state'],'已复制')
        with patch('photo_files.recycle',side_effect=lambda p,h:p.rename(self.root/'removed')):
            self.lib.undo(copy)
        self.assertEqual(self.lib.photo(self.first)['cat'],'')
        self.assertEqual(digest(self.original),copy['h'])

    def test_interrupted_recycle_never_replays(self):
        other=self.copy('twin.png')
        def remove_and_exit(path,h):
            path.rename(self.root/'removed')
            raise SystemExit()
        with patch('photo_files.recycle',side_effect=remove_and_exit) as calls:
            with self.assertRaises(SystemExit):recycle_original(self.lib,self.first)
            self.reopen()
            calls.assert_called_once()
        self.assertEqual(self.lib.photo(other)['state'],'未识别')
        self.assertEqual(self.lib.rows('select trash from edits where pid=?',self.first)[0]['trash'],2)
        self.assertFalse(self.lib.rows('select * from recycling'))

    def test_interrupted_copy_undo_never_replays(self):
        self.lib.move(self.first,'风景',self.root,copy=True)
        op=self.lib.rows('select * from log')[0]
        with patch('photo_files.recycle',side_effect=lambda p,h:p.rename(self.root/'removed')),patch('photo_files.finish_recycling',side_effect=SystemExit):
            with self.assertRaises(SystemExit):self.lib.undo(op)
        with patch('photo_files.recycle') as calls:
            self.reopen()
            calls.assert_not_called()
        self.assertEqual(self.lib.photo(self.first)['cat'],'')
        self.assertEqual(self.lib.rows('select status from log')[0]['status'],'已撤销')
        self.assertEqual(digest(self.original),op['h'])

    def test_existing_duplicate_is_skipped_not_blocked(self):
        self.lib.move(self.first,'风景',self.root,copy=True)
        job=self.lib.enqueue('移动',[(self.first,'风景')],self.cfg)
        self.lib.run_job(job,lambda items,do,_:[do(t) for t in items],lambda _:None)
        self.assertEqual(self.lib.rows('select status from items where job=?',job)[0]['status'],'跳过')
        self.assertEqual(self.lib.photo(self.first)['state'],'已复制')
        self.assertTrue(self.original.exists())

    def test_rename_then_undo_copy(self):
        self.lib.move(self.first,'风景',self.root,copy=True)
        self.lib.rename_tree('风景','自然')
        op=self.lib.rows('select * from log')[0]
        with patch('photo_files.recycle',side_effect=lambda p,h:p.rename(self.root/'removed')):
            self.lib.undo(op)
        self.assertEqual(self.lib.photo(self.first)['cat'],'')

    def test_export_avoids_overwrite_and_partial_files(self):
        from photo_files import export_photo
        row=self.lib.photo(self.first)
        folder=self.root/'export'
        folder.mkdir()
        with patch('photo_files.shutil.copy2',side_effect=lambda src,dst:dst.write_bytes(b'corrupt')):
            with self.assertRaises(ValueError):export_photo(row,folder)
        self.assertEqual(list(folder.iterdir()),[])
        export_photo(row,folder)
        with self.assertRaises(FileExistsError):export_photo(row,folder)
        self.assertEqual(digest(folder/self.original.name),row['h'])
