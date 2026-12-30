"""Independent fixtures for ranking, provenance, reuse and safe review."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import vision
import hashlib
from library import Library,digest
from legacy_rules import VISION_PROMPT,classify_result
from review import suggestions
from details_ui import decision

GAME='游戏截图'

def sample(**kwargs):
    result=dict(description='海报上有面包和绘制的厨师',tags=['面包','厨师'],
                scene='广告',subject='美食',labels={GAME:100,'美食':75})
    result.update(kwargs)
    return result

class SceneRules(unittest.TestCase):
    def test_original_contract(self):
        self.assertEqual(hashlib.sha256(VISION_PROMPT.encode()).hexdigest(),
                         '08bbefbc572c40c913dff372e23867bf9d88aa075eb1bd9e644f587621dc025b')
        from legacy_rules import CATEGORIES
        self.assertEqual(CATEGORIES,('人物','风景','动物','建筑','美食','交通工具','物品','游戏截图','其他'))
        for weights,expected in [({'动物':99,'人物':99},'人物'),({GAME:100,'美食':95},GAME)]:
            self.assertEqual(classify_result(sample(labels=weights),'')[2],[expected])

class Recognition(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p=Path(tmp.name)
        self.file=p/'游戏截图.png'
        Image.new('RGB',(120,100),'green').save(self.file)
        self.hash=digest(self.file)
        self.lib=Library(p/'lib')
        self.addCleanup(self.lib.db.close)
        self.i=self.lib.add(self.file)
        self.cfg=dict(engine='Ollama',level='大类',model=vision.DEFAULT,policy='全部审核')

    def task(self,**options):
        job=self.lib.enqueue('识别',[(self.i,'')],dict(self.cfg,**options))
        def batch(items,do,_):
            for item in items:do(item)
        with patch('vision.preflight'):
            self.lib.run_job(job,batch,lambda _:None,review_first=True)
        self.assertEqual(self.lib.rows('select status from items where job=?',job)[0]['status'],'完成')
        self.assertEqual(digest(self.file),self.hash)

    def test_conflict_and_cache(self):
        with patch('vision.infer',return_value=sample()) as infer:
            self.task(only=True)
            self.assertFalse(suggestions(self.lib))
            self.task()
            self.task()
            self.assertEqual(infer.call_count,1)
            self.assertEqual(infer.call_args.args[1],VISION_PROMPT)
        r=suggestions(self.lib)[0]
        self.assertEqual((r['suggest'],r['points']),(GAME,100))
        self.assertEqual(json.loads(r['weights']),sample()['labels'])
        self.assertIn('非概率',decision(self.lib,r))

    def test_other_recipe_kept_until_explicit_refresh(self):
        with patch('vision.infer',return_value=sample()) as infer:
            self.task()
            self.lib.sql("update observations set recipe='场景九类 · 画面用途与主体'")
            self.lib.sql("update photos set suggest='美食'")
            before=self.lib.photo(self.i)
            job=self.lib.enqueue('识别',[(self.i,'')],self.cfg)
            with patch('vision.preflight') as pre:
                self.lib.run_job(job,lambda items,fn,_:[fn(r) for r in items],print)
                pre.assert_not_called()
            self.assertEqual(before,self.lib.photo(self.i))
            self.assertEqual(infer.call_count,1)
            self.assertEqual(self.lib.rows('select status from items where job=?',job)[0]['status'],'跳过')
            self.task(only=True,force=True)
            self.assertEqual(suggestions(self.lib)[0]['suggest'],GAME)
            self.assertEqual(infer.call_count,2)

    def test_manual_lock_survives_refresh(self):
        self.lib.sql("insert or replace into edits(pid,album,protected,tag_override) values(?, '自选',1,?)",self.i,'["手工"]')
        with patch('vision.infer',return_value=sample()) as infer:
            self.task(only=True,force=True)
            infer.assert_called_once()
        self.assertFalse(suggestions(self.lib))
        self.assertEqual(self.lib.photo(self.i)['tags'],'手工')
        self.assertEqual(self.lib.rows('select album,protected from edits where pid=?',self.i),
                         [dict(album='自选',protected=1)])

if __name__=='__main__':unittest.main()
