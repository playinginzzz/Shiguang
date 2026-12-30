import base64
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import catalog_details as details
import vision
from library import Library, digest
from legacy_rules import VISION_PROMPT


class DetailsTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)
        self.path=self.base/'picture.png'
        Image.new('RGB',(360,240),'blue').save(self.path)
        self.lib=Library(self.base/'catalog')
        self.addCleanup(lambda:self.lib.db.close())
        self.id=self.lib.add(self.path)
        self.cfg=dict(engine='Ollama',model=vision.DEFAULT,level='大类',policy='全部审核')
        self.sample=dict(tags=['流光','New York','流光'],description='湖面上的流光',
                         labels={'风景':90,'动物':1,'建筑':37})

    def test_old_input_and_parameters(self):
        for width in (1024,1025):
            im=Image.new('RGBA',(width,153),'teal')
            im.save(self.path)
            with patch('vision.request',return_value={'message':{'content':json.dumps(self.sample)}}) as call:
                self.assertEqual(self.sample,vision.infer(self.cfg,VISION_PROMPT,self.path))
            path,body=call.call_args.args
            self.assertEqual((path,call.call_args.kwargs),('chat',{'timeout':180}))
            self.assertEqual(body['options'],dict(temperature=0,num_ctx=4096,num_predict=320))
            self.assertFalse(body['think'] or body['stream'])
            self.assertEqual(body['format'],'json')
            msg=body['messages'][0]
            self.assertEqual((msg['role'],msg['content']),('user',VISION_PROMPT))
            if width==1024:expected=self.path.read_bytes()
            else:
                buf=io.BytesIO()
                rgb=im.convert('RGB')
                rgb.thumbnail((1024,1024))
                rgb.save(buf,'JPEG',quality=85)
                expected=buf.getvalue()
            self.assertEqual(base64.b64decode(msg['images'][0]),expected)

    def recognize(self,result):
        with patch('vision.infer',return_value=result):
            vision.recognize(self.lib,self.id,self.cfg)
        return details.get(self.lib,self.id)

    def test_tag_boundaries_and_new_model_after_undo(self):
        initial=self.recognize(self.sample)
        self.assertEqual(details.tags(initial),['流光','New York'])
        undo=details.remove(self.lib,[self.id],{'流光'})
        changed=details.get(self.lib,self.id)
        self.assertEqual(details.tags(changed),['New York'])
        self.assertEqual(details.raw_tags(changed),['流光','New York'])
        updated=self.recognize(dict(self.sample,tags=['夕阳','松林']))
        self.assertEqual(details.tags(updated),['New York'])
        self.assertEqual(details.raw_tags(updated),['夕阳','松林'])
        details.restore(self.lib,undo)
        self.assertEqual(self.lib.photo(self.id)['tags'],'夕阳 松林')

    def test_override_survives_restart_and_recognition(self):
        src=digest(self.path)
        self.recognize(self.sample)
        with self.lib.lock,self.lib.db:
            self.lib.sql('begin')
            undo=details.user_edit(self.lib,self.id,terms=[],caption='黄昏时宁静的海湾。',manual='出游')
        self.lib.db.close()
        self.lib=Library(self.base/'catalog')
        r=self.recognize(dict(self.sample,tags=['波浪'],description='水波'))
        self.assertEqual((details.description(r),details.tags(r),r['manual']),('黄昏时宁静的海湾。',[],'出游'))
        self.assertEqual(r['descr'],'水波')
        details.restore(self.lib,undo)
        restored=details.get(self.lib,self.id)
        self.assertEqual((details.description(restored),details.tags(restored),restored['manual']),('水波',['波浪'],''))
        self.assertEqual(src,digest(self.path))

    def test_caption_proposal_cannot_reclassify(self):
        before=self.recognize(self.sample)
        with patch('vision.preflight'),patch('vision.infer',return_value={'description':'湖岸边有几只海鸟。','tags':['动物']}):
            self.assertEqual(details.caption_from_image(self.lib,self.id,self.cfg),'湖岸边有几只海鸟。')
        self.assertEqual(before,details.get(self.lib,self.id))

    def test_additive_migration_verified_snapshot(self):
        root=self.base/'catalog'
        self.lib.sql("update photos set tags='天空 海岸',descr='海边的天空',manual='旅行'")
        self.lib.sql("insert into edits(pid,album) values(?,?)",self.id,'海边')
        self.lib.sql('drop table observations')
        for col in ('caption','caption_source','protected','tag_override'):
            self.lib.sql('alter table edits drop column '+col)
        self.lib.db.close()
        self.lib=Library(root)
        state=details.get(self.lib,self.id)
        self.assertEqual((details.tags(state),state['manual'],state['album']),(['天空','海岸'],'旅行','海边'))
        before=root/'library-before-details.db'
        self.assertTrue(before.is_file())
        old=sqlite3.connect(before.as_uri()+'?mode=ro',uri=True)
        try:
            self.assertEqual('ok',old.execute('pragma quick_check').fetchone()[0])
            self.assertEqual('海边的天空',old.execute('select descr from photos').fetchone()[0])
            self.assertNotIn('caption',[r[1] for r in old.execute('pragma table_info(edits)')])
        finally:old.close()
        signature=digest(before)
        self.lib.db.close()
        self.lib=Library(root)
        self.assertEqual(digest(before),signature)
