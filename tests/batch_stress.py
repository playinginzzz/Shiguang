"""Restart the database partway through a batch, then verify every restored byte."""
from pathlib import Path
import sys,tempfile,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from library import Library,digest
from PIL import Image

def run():
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        lib=Library(root/'index')
        lib.addcat('风景/蓝天')
        expected={}
        pairs=[]
        for i in range(1000):
            path=root/f'{i}.png'
            Image.new('RGB',(48,32),(i%256,i//256,60)).save(path)
            expected[path]=digest(path)
            pairs.append((lib.add(path),'风景/蓝天'))
        job=lib.enqueue('移动',pairs,dict(root=str(root)))
        def batch(items,fn,k):
            for item in items[:500]:fn(item)
        for _ in range(2):
            lib.run_job(job,batch,print)
            lib.db.close()
            lib=Library(root/'index')
        ops=lib.rows('select * from log where batch=? order by id desc',job)
        assert len(ops)==1000 and not lib.pending_jobs()
        for op in ops:
            assert digest(Path(op['dst']))==expected[Path(op['src'])]
            lib.undo(op)
        assert all(digest(p)==h for p,h in expected.items())
        assert lib.rows('pragma integrity_check')[0]['integrity_check']=='ok'
        lib.db.close()
        print('1000 imports, moves, restores & hash checks passed',round(time.monotonic()-start,2),'seconds')

if __name__=='__main__':run()

