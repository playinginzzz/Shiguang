import io,threading,unittest
from unittest.mock import patch
import vision
from onboarding import offline_help,check_root

class Models(unittest.TestCase):
    def test_offline(self):
        for installed,tip in [(None,'官方下载'),('exe','开始菜单')]:
            with patch('vision.ollama_executable',return_value=installed),patch('vision.request',side_effect=vision.Offline),patch('vision.subprocess.Popen') as start:
                with self.assertRaises(vision.Offline):vision.inventory()
                self.assertIn(tip,offline_help())
                start.assert_not_called()

    def test_inventory(self):
        tags=[dict(name=n,size=9000) for n in ('plain','old:latest','alias',vision.DEFAULT)]
        info=dict(capabilities=['vision'],details=dict(quantization_level='Q4_K_M'))
        with patch('vision.connect',return_value=tags) as connect,patch('vision.request',side_effect=[{},info,dict(info,remote_host='cloud'),info]):
            rows=vision.inventory()
            connect.assert_called_once_with(False)
        self.assertEqual([r['vision'] for r in rows],[False,True,False,True])
        self.assertEqual(rows[1]['quant'],'Q4_K_M')
        self.assertEqual(vision.select_local(rows,'old'),'old')
        self.assertEqual(vision.select_local(rows,'plain'),vision.DEFAULT)
        self.assertEqual(vision.select_local(rows[:2],vision.DEFAULT),'old:latest')
        self.assertFalse(vision.select_local([],vision.DEFAULT))

    def test_no_cloud(self):
        for name in ('x:cloud','x:7b-cloud','../model','http://example.org','a b'):
            with self.assertRaises(ValueError):vision.pull(name,print)
        with patch('vision.urllib.request.build_opener') as opener:
            opener.return_value.open.return_value=io.BytesIO(b'{"remote_model":"other"}')
            with self.assertRaisesRegex(ValueError,'云端'):vision.request('chat',{'model':'alias'})
            self.assertEqual(opener.return_value.open.call_count,1)
            self.assertTrue(opener.return_value.open.call_args.args[0].full_url.endswith('/show'))

    def test_redirect_redacted(self):
        import json
        for reason in ('redirect target not allowed 198.18.0.129','x509 certificate','proxy error'):
            err=reason+' https://account:secret@example.invalid/file?signature=secret'
            data=io.BytesIO(json.dumps(dict(error=err)).encode())
            with patch('vision.connect',return_value=[]),patch('vision.request',return_value=data),self.assertRaises(ValueError) as raised:
                vision.pull('test',lambda _:None)
            msg=str(raised.exception)
            self.assertNotIn('secret',msg)
            self.assertNotIn('signature',msg)
            if 'redirect' in reason:self.assertIn('真实 DNS',msg)

    def test_child_only_proxy(self):
        import os
        from pathlib import Path
        proxy='http://127.0.0.1:39001'
        refused=vision.Offline()
        refused.__cause__=ConnectionRefusedError()
        with patch('vision.request',side_effect=vision.Offline),patch('vision.subprocess.Popen') as start:
            with self.assertRaises(vision.Offline):vision.connect(temporary_proxy=proxy)
            start.assert_not_called()
        with patch.dict(os.environ,HTTPS_PROXY='http://127.0.0.1:39002'),patch('vision._service',None),patch('vision._service_proxy',''),patch('vision.ollama_executable',return_value=Path('ollama.exe')),patch('vision.subprocess.Popen') as start,patch('vision.request',side_effect=[{'models':[]},refused,{'models':[]}]):
            vision.connect(temporary_proxy=proxy)
            start.assert_not_called()
            vision.connect(temporary_proxy=proxy)
            self.assertEqual(start.call_args.kwargs['env']['HTTPS_PROXY'],proxy)
            self.assertEqual(os.environ['HTTPS_PROXY'],'http://127.0.0.1:39002')
            self.assertNotIn('39001',vision.network_hint())
            self.assertNotIn('39002',vision.network_hint())

    def test_loopback_ignores_proxy(self):
        import os
        for proxy in ('','http://127.0.0.1:1'):
            with patch.dict(os.environ,HTTP_PROXY=proxy,HTTPS_PROXY=proxy),patch('vision.urllib.request.build_opener') as build:
                build.return_value.open.return_value=io.BytesIO(b'{"models":[]}')
                self.assertEqual(vision.connect(False),[])
                self.assertEqual(build.call_args.args[0].proxies,{})
                self.assertEqual(build.return_value.open.call_args.args[0].full_url,'http://127.0.0.1:11434/api/tags')

    def test_installed(self):
        with patch('vision.connect',return_value=[{'name':'x:latest'}]),patch('vision.request',return_value={'capabilities':['vision']}) as req:
            self.assertIn('无需再次下载',vision.pull('x',print))
            self.assertEqual([c.args[0] for c in req.call_args_list],['show'])

    def test_stream(self):
        events=[]
        data=io.BytesIO(b'{"total":200,"completed":0}\n{"total":200,"completed":100}\n{"status":"success"}\n')
        with patch('vision.connect',side_effect=[[],[{'name':'x'}]]),patch('vision.request',side_effect=[data,{'capabilities':['vision']}]),patch('vision.time.monotonic',side_effect=[1,2]):
            self.assertIn('下载完成',vision.pull('x',events.append,threading.Event()))
        self.assertIn('50.0%',events[1])
        self.assertIn('MB/s',events[1])
        with self.assertRaises(ValueError):check_root('relative/path')
