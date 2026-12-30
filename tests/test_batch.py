import tempfile,threading,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch,Mock
from PIL import Image
import batch_capacity as cap
import vision
from library import Library,digest

room=dict(cpu=16,ram=12000,free=7000,resident=3500,load=12,active=1)
sample=dict(description='绿色图形',tags=['形状'],labels={'物品':90})

class Capacity(unittest.TestCase):
    def test_bounds(self):
        self.assertEqual(cap.capacity(room),4)
        for change in [dict(free=1300),dict(cpu=2),dict(ram=2600),dict(active=2),dict(load=100),dict(resident=0)]:
            self.assertEqual(cap.capacity(dict(room,**change)),1)
        with patch('batch_capacity.resources',return_value=room):
            def pick(f):return cap.select_width(dict(model='x'),lambda _:None,lambda:None,f)
            self.assertEqual(pick(lambda n:n),1)
            self.assertEqual(pick(lambda n:1),4)
            self.assertEqual(pick(lambda n:1 if n<=2 else n),2)
            self.assertEqual(pick(Mock(side_effect=[1,1,1,1,MemoryError()])),1)

class Queue(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.open()
        self.ui=SimpleNamespace(cancel=threading.Event(),paused=threading.Event(),cfg=dict(workers='3'),advanced=Mock(),changed=Mock())
        self.progress=[]
        self.startpatch=patch('batch_capacity.resources',return_value=room)
        self.startpatch.start()
        self.addCleanup(self.startpatch.stop)

    def open(self):
        self.lib=Library(self.root/'data')
        self.addCleanup(self.lib.db.close)

    def create(self,n):
        pairs=[]
        with self.lib.db:
            self.lib.sql('begin')
            for i in range(n):
                p=self.root/f'{i}.png'
                Image.new('RGB',(8,8),(i%256,i//256,14)).save(p)
                pid=self.lib.sql('insert into photos(path,h,source) values(?,?,?)',str(p),digest(p),'本机').lastrowid
                pairs.append((pid,''))
        self.pairs=pairs
        self.job=self.lib.enqueue('识别',pairs+pairs,dict(model=vision.DEFAULT))

    def execute(self,fn):
        with patch('vision.preflight'),patch('vision.infer',new=fn):
            return self.lib.run_job(self.job,None,self.progress.append,ui=self.ui,cancel=self.ui.cancel)

    def test_restart(self):
        self.create(12)
        seen=[]
        self.ui.paused.set()
        def infer(cfg,prompt,path):
            seen.append(path)
            if len(seen)==3:self.ui.cancel.set()
            return sample
        threading.Timer(.2,self.ui.paused.clear).start()
        start=time.monotonic()
        self.execute(infer)
        self.assertGreater(time.monotonic()-start,.15)
        self.assertTrue(0<len(seen)<12)
        self.lib.db.close()
        self.open()
        self.ui.cancel.clear()
        self.execute(infer)
        self.assertEqual(len(seen),12)
        self.assertEqual(len(set(seen)),12)
        self.job=self.lib.enqueue('识别',self.pairs,dict(model=vision.DEFAULT))
        self.assertNotIn('张/分',self.execute(infer))
        self.assertEqual(len(seen),12)
        self.assertEqual(self.lib.job_summary(self.job)[0]['reused'],12)

    def test_pressure(self):
        self.create(10)
        paths=[]
        def infer(cfg,prompt,path):
            paths.append(path)
            if len(paths)==1:raise ValueError('CUDA out of memory')
            return sample
        self.assertIn('串行',self.execute(infer))
        self.assertEqual(len(paths),11)
        self.assertEqual(self.lib.job_summary(self.job)[0]['completed'],10)
        self.create_more()

    def create_more(self):
        self.job=self.lib.enqueue('识别',self.pairs,dict(model=vision.DEFAULT,force=True))
        with self.assertRaises(vision.Offline):self.execute(Mock(side_effect=MemoryError()))
        self.assertEqual(self.lib.job_summary(self.job)[0]['waiting'],10)

    def test_bounded(self):
        self.create(16)
        writes=set()
        workers=set()
        gate=threading.Barrier(3,timeout=3)
        self.lib.db.set_trace_callback(lambda stmt:writes.add(threading.get_ident()))
        def infer(cfg,prompt,path):
            workers.add(threading.get_ident())
            if int(Path(path).stem)<3:gate.wait()
            return sample
        self.execute(infer)
        self.assertEqual(len(workers),3)
        self.assertEqual(writes,{threading.get_ident()})
        self.assertEqual(self.lib.job_summary(self.job)[0]['completed'],16)

    def test_thousands(self):
        self.create(3001)
        self.ui.cfg['workers']='自动'
        calls=[]
        def infer(cfg,prompt,path):
            calls.append(path)
            return sample
        with patch('batch_capacity.calibrate',return_value=2):
            self.execute(infer)
        self.assertEqual(len(set(calls)),3001)
        self.assertEqual(len(calls),3001)
        self.assertEqual(self.lib.job_summary(self.job)[0]['completed'],3001)
        self.assertTrue(any('预计' in x for x in self.progress))
