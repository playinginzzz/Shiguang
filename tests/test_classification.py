import unittest,tempfile,threading
from unittest.mock import patch
from pathlib import Path
from PIL import Image,ImageDraw
import vision,similarity
from library import Library

class Classification(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.lib=Library(self.root/'lib')
        self.addCleanup(self.lib.db.close)
        self.cfg=dict(level='均衡',root=str(self.root),engine='Ollama',model=vision.DEFAULT,policy='谨慎')
        self.lib.addcat('风景/湖泊')
        self.lib.addcat('人物/写真')
        for k in range(3):
            im=Image.new('RGB',(180,120),'red' if k==2 else 'blue')
            ImageDraw.Draw(im).ellipse((60+k,30,120,90),fill='yellow')
            file=self.root/f'{k}.png'
            im.save(file)
            self.lib.add(file)
    def classify(self,name='风景/湖泊',tags=('雪山','湖泊'),uncertain=False):
        data=dict(category=name,description='雪山倒影',tags=list(tags),uncertain=uncertain)
        with patch('vision.infer',return_value=data):
            vision.recognize(self.lib,1,self.cfg)
        return self.lib.photo(1)
    def test_broad(self):
        self.cfg.update(level='大类')
        for weights,group in [({'建筑':80,'风景':70},'建筑'),({'交通工具':100},'交通工具'),
                              ({'物品':95},'物品'),({'人物':80,'游戏截图':80},'人物'),
                              ({'人物':0,'插画':99},'风景')]:
            with patch('vision.infer',return_value=dict(labels=weights,tags=['湖泊'],description='湖泊')):
                vision.recognize(self.lib,1,self.cfg)
            self.assertEqual(self.lib.photo(1)['suggest'],group)
    def test_nested_labels(self):
        raw='示例 {"tags":[]} 回复 {"tags":["手机"],"description":"手机","labels":{"物品":99}}'
        with patch('model_backends.ollama',return_value=raw):
            self.assertEqual(vision.infer(self.cfg,'test')['labels'],{'物品':99})
        self.assertTrue((self.root/'0.png').exists())
    def task(self,ids,**opts):
        cfg=dict(self.cfg,level='大类',policy='全部审核')
        cfg.update(opts)
        job=self.lib.enqueue('识别',[(i,'') for i in ids],cfg)
        def batch(items,do,_):
            for item in items:do(item)
            return 'OK'
        self.lib.run_job(job,batch,lambda _:None,review_first=True)

    def test_reuse_and_force(self):
        data=dict(description='雪景',tags=['湖泊','雪山'],uncertain=False)
        with patch('vision.preflight') as pre,patch('vision.infer',return_value=data) as infer:
            self.task([1],only=True)
            self.task([1])
            self.task([1])
            self.assertEqual(self.lib.photo(1)['suggest'],'风景')
            self.assertEqual((pre.call_count,infer.call_count),(1,1))
            self.task([1],only=True,force=True)
            self.assertEqual((pre.call_count,infer.call_count),(2,2))

    def test_independent_legacy_weights(self):
        data=[dict(description='湖泊',tags=['湖泊','雪山'],labels={name:99})
              for name in ['人物','风景','风景']]
        with patch('vision.preflight'),patch('vision.infer',side_effect=data) as infer:
            self.task([1,2,3])
            self.task([1])
            self.assertEqual(infer.call_count,3)
        self.assertEqual([self.lib.photo(i)['suggest'] for i in (1,2,3)],['人物','风景','风景'])

    def test_old_cache_fallback(self):
        self.lib.sql("update photos set tags='街道 楼房',descr='城市',suggest='风景' where id=1")
        with patch('vision.infer') as infer:
            self.task([1])
            infer.assert_not_called()
        self.assertEqual(self.lib.photo(1)['suggest'],'风景')
        self.assertEqual(self.lib.rows('select status from items')[0]['status'],'跳过')

    def test_copy_undo(self):
        src=self.root/'0.png'
        self.lib.move(1,'风景/湖泊',self.root,copy=True)
        op=self.lib.rows('select * from log')[0]
        dst=Path(op['dst'])
        self.assertEqual(src.read_bytes(),dst.read_bytes())
        self.assertTrue(Path(self.lib.photo(1)['path']).samefile(src))
        with patch('photo_files.recycle',side_effect=lambda path,h:path.rename(self.root/'recycled.png')):
            self.lib.undo(op)
        self.assertTrue(src.exists())
        self.assertFalse(dst.exists())
        self.assertEqual(self.lib.photo(1)['cat'],'')

    def test_interrupted_copy(self):
        self.lib.move(1,'风景/湖泊',self.root,copy=True)
        self.lib.sql('delete from copies')
        self.lib.sql("update log set status='复制中'")
        self.lib.init_jobs()
        self.lib.recheck()
        op=self.lib.rows('select * from log')[0]
        self.assertEqual(op['status'],'副本已保留，未接管')
        self.assertTrue(Path(op['src']).exists() and Path(op['dst']).exists())

    def test_changed_copy_and_unavailable_bin(self):
        from photo_files import recycle_original
        self.lib.move(1,'风景/湖泊',self.root,copy=True)
        op=self.lib.rows('select * from log')[0]
        Path(op['dst']).write_bytes(b'edited')
        with patch('photo_files.recycle',side_effect=OSError) as recycle:
            with self.assertRaises(ValueError):self.lib.undo(op)
            recycle.assert_not_called()
            with self.assertRaises(OSError):recycle_original(self.lib,1)
        self.assertTrue((self.root/'0.png').exists())
        self.assertFalse(self.lib.rows('select pid from edits where trash=2'))

    def test_legacy_settings_cannot_move_or_override(self):
        self.lib.sql("insert into edits(pid,album) values(2,'人物/写真')")
        self.lib.sql("update photos set source='相机' where id=1")
        self.cfg.update(level='精细',policy='标准',learn='启用')
        r=self.classify('人物/写真/相机',['湖泊'])
        self.assertEqual(r['suggest'],'风景')
        self.assertFalse(self.lib.rows('select * from log'))
        self.assertTrue((self.root/'0.png').exists())
        with self.assertRaises(ValueError):self.classify(tags=[])

    def test_clusters(self):
        for pid in (None,1):
            groups,missing=similarity.compare(self.lib,pid,.94,threading.Event(),lambda *_:None)
            self.assertEqual(len(groups),1)
            self.assertEqual({x[0]['id'] for x in groups[0]},{1,2})
            self.assertEqual(missing,0)
        self.assertEqual(len(self.lib.rows('select * from features')),3)

class SearchModule(unittest.TestCase):
    def result(self,q,**result):
        import photo_search,datetime
        return photo_search.parse(q,lambda _:result,datetime.date(2026,12,28))

    def test_exact_day(self):
        self.assertEqual(self.result('2025年5月31日的照片',terms=['照片'])[:3],
                         ('2025-05-31','2025-05-31',[]))
        self.assertEqual(self.result('去年5月',terms=[])[:2],('2025-05-01','2025-05-31'))
        self.assertEqual(self.result('2025年5月之后',terms=[])[0],'2025-06-01')

    def test_logic(self):
        from photo_search import matches
        r=dict.fromkeys('album tags descr cat suggest manual source note'.split(),'')
        r.update(path='D:/猫/1.jpg',taken='2025-05-10',tags='狗 日落',fav=0,source='Canon')
        self.assertTrue(matches(r,self.result('猫或者狗',terms=['猫','狗'])))
        self.assertFalse(matches(r,self.result('猫',terms=['猫'])))
        self.assertTrue(matches(r,self.result('佳能拍的落日',terms=['佳能','落日'])))
        self.assertFalse(matches(r,self.result('收藏',terms=['收藏'])))
        self.assertFalse(matches(r,self.result('日落排除狗',terms=['日落'],exclude=['狗'])))

