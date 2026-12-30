import unittest, tempfile
from unittest.mock import patch
from pathlib import Path
from PIL import Image
from library import Library,category
import vision

class Desktop(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.lib=Library(self.root/'lib')
        self.addCleanup(self.lib.db.close)
        self.p=self.root/'IMG.jpg'
        Image.new('RGB',(64,32),'orange').save(self.p)
        self.i=self.lib.add(self.p)
        self.cat='风景/日落'
        self.target=self.root/'本机'/'日落'/self.p.name
        self.cfg=dict(root=str(self.root),engine='Ollama',model=vision.DEFAULT,level='均衡')
    def test_new(self):
        with patch('vision.infer',return_value=dict(description='夕阳',tags=['太阳'],labels={'风景':98})):
            vision.recognize(self.lib,self.i,self.cfg)
            self.assertTrue(self.p.exists())
            self.assertEqual(self.lib.photo(self.i)['suggest'],'风景')
            self.lib.addcat(self.cat)
            vision.recognize(self.lib,self.i,self.cfg)
            self.assertFalse(self.target.exists())
            self.lib.move(self.i,self.cat,self.root)
            self.assertTrue(self.target.exists())
            self.lib.undo(self.lib.rows('select * from log')[0])
            self.assertTrue(self.p.exists())
    def test_uncertain(self):
        self.lib.addcat(self.cat)
        with patch('vision.infer',return_value=dict(description='夕阳',tags=['太阳'],category=self.cat,uncertain=True)):
            vision.recognize(self.lib,self.i,self.cfg)
        self.assertTrue(self.p.exists())
        self.assertEqual(self.lib.photo(self.i)['state'],'待确认')
    def test_duplicate(self):
        self.lib.addcat(self.cat)
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(self.p.read_bytes())
        state=self.lib.photo(self.i)['state']
        self.assertIn('保留原图',self.lib.move(self.i,self.cat,self.root))
        self.assertTrue(self.p.exists())
        self.assertEqual(self.lib.photo(self.i)['state'],state)
    def test_source_first_and_copy_conflict(self):
        from photo_metadata import source_label
        self.assertEqual(source_label('zzz.png',dict(camera='SONY Alpha',software='Editor')),'Sony Alpha')
        self.assertEqual(source_label('zzz.png',dict(software='Editor')),'绝区零')
        self.assertEqual(source_label('file.png',dict(software='Editor')),'Editor')
        self.assertEqual(source_label('file.png',{}),'本机')
        self.lib.addcat(self.cat)
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(b'preserve me')
        self.lib.move(self.i,self.cat,self.root,copy=True)
        op=self.lib.rows('select * from log')[0]
        dest=Path(op['dst'])
        self.assertEqual(dest.parent,self.root/'本机'/'日落')
        self.assertEqual(self.target.read_bytes(),b'preserve me')
        self.assertEqual(dest.read_bytes(),self.p.read_bytes())
        with patch('photo_files.recycle',side_effect=lambda file,h:file.rename(self.root/'bin.jpg')):
            self.lib.undo(op)
        self.assertTrue(self.p.is_file())
        self.assertFalse(dest.exists())
        self.assertEqual(self.target.read_bytes(),b'preserve me')
    def test_collision(self):
        self.lib.addcat(self.cat)
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(b'other')
        self.lib.move(self.i,self.cat,self.root)
        self.assertEqual(self.target.read_bytes(),b'other')
        self.assertRegex(self.lib.photo(self.i)['path'],r'IMG_[0-9a-f]{6}\.jpg')
    def test_modified(self):
        self.lib.addcat(self.cat)
        self.p.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.lib.move(self.i,self.cat,self.root)
        self.assertTrue(self.p.exists())
    def test_cross_volume_copy_failure(self):
        from library import transfer,digest
        import shutil
        dst=self.root/'copied.jpg'
        original=Path.stat
        def stat(p,*a,**kw):
            result=original(p,*a,**kw)
            if p==self.root:
                from types import SimpleNamespace
                return SimpleNamespace(st_dev=-1)
            return result
        h=digest(self.p)
        with patch.object(Path,'stat',stat):
            with patch.object(shutil,'copy2',lambda a,b:b.write_bytes(b'corrupt')):
                with self.assertRaises(ValueError):transfer(self.p,dst,h)
            self.assertEqual(digest(self.p),h)
            self.assertFalse(dst.exists())
            transfer(self.p,dst,h)
        self.assertEqual(digest(dst),h)
        self.assertFalse(self.p.exists())
    def test_invalid(self):
        for c in ['../x','/root','a/b/','CON','a\\b','C:/图片']:
            with self.assertRaises(ValueError):category(c)
