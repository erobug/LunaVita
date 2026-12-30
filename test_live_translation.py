"""Synthetic, loopback-only tests for live translation, caching and frame binding."""
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sqlite3
import struct
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock
from urllib.parse import urlsplit, parse_qs

from PIL import Image
import live_translation as live
from translator.runtime.luna_api import translators
from test_luna_hook import packet
from test_universal import quad
from translation_panel import arguments
import universal_match as match


@contextmanager
def service(replies):
    calls=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def do_GET(self):
            url=urlsplit(self.path)
            calls.append((url.path,parse_qs(url.query)))
            data=replies.pop(0) if replies else {}
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

    with HTTPServer(('127.0.0.1',0),Handler) as server:
        thread=threading.Thread(target=server.serve_forever,args=(.01,),daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}/api/translate',calls
        finally:
            server.shutdown()
            thread.join()


class LiveTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.frame=self.root/'frame.bin'
        self.reply=self.root/'reply.txt'
        self.title='PCSG00611'
        self.endpoint='http://127.0.0.1:12345/api/translate'
        self.enterContext(patch.object(match,'database',return_value=None))

    def reader(self,mode='live',engine='',endpoint=None,db=None,**kwargs):
        params=dict(hook=True,hook_overlay=True,auto_layout=True,hide_glyphs=True,inspect=False,
                    db=db,translation_root=self.root,mode=mode,engine=engine,
                    endpoint=endpoint or (self.endpoint if mode!='offline' else ''))
        params.update(kwargs)
        reader,inspect=match.setup_reader(self.title,self.root,{},SimpleNamespace(**params))
        self.assertFalse(inspect)
        return reader

    def send(self,seq,src,channel=1,prior=None):
        data=packet(src.encode('cp932'),channel,seq)+b'AUTO'
        if prior:
            encoded=prior.encode('cp932')
            data+=struct.pack('<I',len(encoded))+encoded
        self.frame.write_bytes(data)

    def run_watch(self,reader,condition):
        deadline=time.monotonic()+3
        def running():
            if time.monotonic()>deadline:
                self.fail('live translation timed out')
            return condition()
        match.watch(self.root,reader,False,running,hook=True,interactive=False,overlay=True,hide=True)

    def visible(self):
        if not self.reply.exists():
            return None
        fields=list(map(int,self.reply.read_text().split()))
        if fields[2]==2:
            return fields[0],''.join(map(chr,fields[9:9+fields[8]]))
        return None

    def wait_ready(self,client):
        with client.cv:
            self.assertTrue(client.cv.wait_for(lambda:bool(client.ready),timeout=2))

    def test_explicit_opt_in_and_panel(self):
        self.assertEqual(arguments('offline','','http://unused','','bad'),['--mode','offline'])
        for url in ('','https://127.0.0.1:88/api/translate','http://example.org:90/api/translate',
                    'http://localhost:90/api/translate?token=x','http://127.0.0.1:1/api/dictionary'):
            with self.assertRaises(ValueError):
                live.Config('live',url)
        for values in [('offline',self.endpoint),('live',self.endpoint,'rengong'),
                       ('live',self.endpoint,'demo',float('nan'))]:
            with self.assertRaises(ValueError):
                live.Config(*values)
        with self.assertRaises(ValueError):
            self.reader(inspect=True)
        with self.assertRaises(ValueError):
            self.reader(db=self.root/'input.sqlite')
        result=arguments('live','ignored',self.endpoint,'demo','5')
        self.assertIn('--endpoint',result)
        self.assertNotIn('--db',result)

    def test_live_then_offline_without_seed(self):
        self.send(1,'春の海')
        with service([[dict(id='demo',name='演示')],dict(id='demo',result='春天的海')]) as (url,calls):
            self.assertEqual(translators(url),[('demo','演示')])
            reader=self.reader(endpoint=url)
            self.run_watch(reader,lambda:self.visible() is None)
            self.assertEqual(self.visible(),(1,'春天的海'))
            self.assertEqual(calls,[('/api/list/translator',{}),('/api/translate',{'text':['春の海']})])
        with closing(sqlite3.connect(reader.client.path)) as db:
            source,metadata,origin=db.execute('select source,machineTrans,origin from artificialtrans').fetchone()
            self.assertEqual((source,json.loads(metadata),origin),('春の海',{'demo':'春天的海'},'春の海'))
        offline=self.reader('offline')
        self.assertIsNone(offline.client)
        self.assertEqual(offline.index.exact['春の海'],'春天的海')
        self.assertFalse(live.Config(engine='demo').path(self.root,self.title).exists())
        self.assertFalse(live.Config().path(self.root,'PCSG00614').exists())

    def test_manual_hook_live_hybrid_and_offline_share_only_their_own_cache(self):
        cfg=live.Config(engine='demo')
        scope='a'*24
        flags=dict(manual_hook=scope,hook_scope=scope)
        formal=cfg.path(self.root,self.title)
        live.prepare_cache(formal,None)
        live.save(formal,'春の海','demo','原缓存')
        before=formal.read_bytes()
        seed=self.root/'seed.sqlite'
        live.prepare_cache(seed,None)
        live.save(seed,'秋風','rengong','秋风')
        self.send(1,'春の海')
        with service([dict(id='demo',result='春天的海'),dict(id='demo',result='蓝天')]) as (url,calls):
            reader=self.reader('live','demo',url,**flags)
            self.assertEqual(reader.client.path,cfg.path(self.root,self.title,scope))
            self.run_watch(reader,lambda:self.visible()!=(1,'春天的海'))
            reader=self.reader('hybrid','demo',url,seed,**flags)
            self.assertEqual(reader.index.exact['春の海'],'春天的海')
            self.assertEqual(reader.index.exact['秋風'],'秋风')
            self.send(2,'青空')
            self.run_watch(reader,lambda:self.visible()!=(2,'蓝天'))
            self.assertEqual([query['text'][0] for _,query in calls],['春の海','青空'])
        self.assertEqual(formal.read_bytes(),before)
        self.assertEqual(self.reader('offline','demo').index.exact['春の海'],'原缓存')
        self.assertEqual(self.reader('offline','demo',**flags).index.exact['青空'],'蓝天')
        for options in [dict(engine='demo',hook_scope='b'*24),dict(engine='other',**flags)]:
            other=self.reader('hybrid',db=seed,**options)
            self.assertNotIn('青空',other.index.exact)
            other.client.close()
        for invalid in [dict(manual_hook='saved'),dict(hook_scope='../'),dict(inspect=True,**flags),
                        dict(candidate='1'),dict(discover=True)]:
            with self.assertRaises(ValueError):
                self.reader(**invalid)

    def test_hybrid_respects_human_normalization_and_never_edits_seed(self):
        seed=self.root/'input.sqlite'
        live.prepare_cache(seed,None)
        live.save(seed,'夜！','rengong','夜晚')
        live.save(seed,'朝','demo','早晨')
        before=seed.read_bytes()
        cache=live.Config(engine='demo').path(self.root,self.title)
        live.prepare_cache(cache,seed)
        live.save(cache,'夜!','demo','旧译')
        with service([dict(id='demo',result='花朵')]) as (url,calls):
            reader=self.reader('hybrid','demo',url,seed)
            self.assertEqual(reader.index.exact['夜!'],'夜晚')
            self.assertEqual(reader.index.exact['朝'],'早晨')
            self.send(1,'夜!')
            def advance():
                if self.visible()==(1,'夜晚'):
                    self.send(2,'花')
                return self.visible()!=(2,'花朵')
            self.run_watch(reader,advance)
            self.assertEqual(calls,[('/api/translate',{'text':['花'],'id':['demo']})])
        self.assertEqual(seed.read_bytes(),before)
        with self.assertRaises(ValueError):
            live.prepare_cache(seed,seed)

    def test_slow_page_cannot_overwrite_current_page(self):
        old_started=threading.Event()
        release=threading.Event()
        self.send(1,'先の台詞')
        reader=self.reader()
        calls=[]
        def translate(server,text,engine,timeout):
            calls.append(text)
            if text=='先の台詞':
                old_started.set()
                release.wait(2)
                return 'demo','旧句'
            return 'demo','新句'
        seen=[]
        def advance():
            if self.visible():
                seen.append(self.visible())
                return False
            if old_started.is_set() and not release.is_set():
                self.send(2,'次の台詞')
                release.set()
            return True
        with patch.object(live,'request_translation',translate):
            self.run_watch(reader,advance)
        self.assertEqual(seen,[(2,'新句')])
        self.assertEqual(calls,['先の台詞','次の台詞'])
        self.assertEqual(reader.index.exact['先の台詞'],'旧句')

    def test_broken_cache_does_not_block_seed_or_memory_translation(self):
        seed=self.root/'seed.sqlite'
        live.prepare_cache(seed,None)
        live.save(seed,'青空','rengong','蓝天')
        cache=live.Config().path(self.root,self.title)
        cache.parent.mkdir(parents=True)
        cache.write_bytes(b'not sqlite')
        self.assertEqual(self.reader('offline',db=seed).index.exact['青空'],'蓝天')
        reader=self.reader('hybrid',db=seed)
        self.assertIsNone(reader.client.path)
        self.send(1,'朝です')
        with patch.object(live,'request_translation',return_value=('demo','早上了')):
            self.run_watch(reader,lambda:self.visible() is None)
        self.assertEqual(reader.index.exact['朝です'],'早上了')
        self.assertEqual(cache.read_bytes(),b'not sqlite')
        with self.assertRaisesRegex(ValueError,'原译文库'):
            self.reader('hybrid',db=cache)
        with self.assertRaisesRegex(ValueError,'原译文库'):
            self.reader('hybrid','demo',db=self.root)
        cache.write_bytes(seed.read_bytes())
        with self.assertRaisesRegex(ValueError,'独立'):
            self.reader('hybrid',db=cache)

    def test_late_translation_can_only_recover_explicit_history(self):
        started=threading.Event()
        release=threading.Event()
        reader=self.reader()
        reader.index=match.Index({'次の段':'本段'})
        self.send(1,'古い段')
        def translate(*_):
            started.set()
            release.wait(2)
            return 'demo','前段'
        def advance():
            if self.visible()==(2,'本段'):
                release.set()
                fields=list(map(int,self.reply.read_text().split()))
                # One preceding block, two translated characters and its pattern.
                offset=9+len('本段')+len(match.auto_pattern('次の段'))
                return fields[offset:offset+4]!=[1,2,ord('前'),ord('段')]
            if started.is_set():
                self.send(2,'次の段',prior='古い段')
            return True
        with patch.object(live,'request_translation',translate):
            self.run_watch(reader,advance)
        self.assertEqual(self.visible(),(2,'本段'))

    def test_skip_queue_and_duplicate(self):
        client=self.reader().client
        self.addCleanup(client.close)
        with patch.object(live,'request_translation',return_value=('demo','最后一句')) as request:
            for i in range(100):
                client.select(str(i),'原文'+str(i))
            client.select('99','原文99')
            self.wait_ready(client)
            client.select('99','原文99')
            with client.cv:
                self.assertIsNone(client.queued)
                self.assertIsNone(client.active)
            self.assertEqual(client.drain(),[('99','原文99','最后一句')])
            self.assertEqual(request.call_count,1)

    def test_ambiguous_and_excluded_channels_never_send(self):
        reader=self.reader()
        reader.index=match.Index({'花!':'甲','花！':'乙'})
        with patch.object(live,'request_translation') as request:
            frames=iter([(1,'花!',1),(2,'選択肢',3),(3,'傍白',2),(4,'',1)])
            def advance():
                data=next(frames,None)
                if data:
                    self.send(*data)
                return bool(data)
            self.run_watch(reader,advance)
            self.assertFalse(reader.client.thread)
            request.assert_not_called()
            self.assertFalse(self.reply.exists())

    def test_failures_are_not_cached(self):
        for invalid in [dict(error='failed'),dict(id='other',result='错误引擎'),
                        dict(id='demo',result='字'*97),dict(id='demo',result='朝です')]:
            with service([invalid]) as (url,_):
                client=self.reader('live','demo',url).client
                client.select('朝です','朝です')
                self.wait_ready(client)
                self.assertEqual(client.drain()[0][2],'')
                client.close()
                self.assertEqual(live.rows(client.path,'demo',True),({},{}))
        client=self.reader().client
        with patch.object(live,'request_translation',side_effect=TimeoutError):
            client.select('朝です','朝です')
            self.wait_ready(client)
            self.assertEqual(client.drain()[0][2],'')
            client.close()

    def test_multiline_echo_does_not_hide_or_cache_and_can_retry(self):
        client=self.reader().client
        self.addCleanup(client.close)
        text='　青い\n　空'
        with patch.object(live,'request_translation',side_effect=[('demo',text),('demo','蓝天')]):
            client.select('青い空',text)
            self.wait_ready(client)
            self.assertEqual(client.drain(),[('青い空',text,'')])
            self.assertEqual(live.rows(client.path,'demo',True),({},{}))
            client.select('青い空',text)
            self.wait_ready(client)
            self.assertEqual(client.drain(),[('青い空',text,'蓝天')])

    def test_multiline_ocr_only_submits_when_every_line_misses(self):
        block,=match.blocks([quad(0,10,20,1),quad(1,32,20,2),quad(2,10,52,3),quad(3,32,52,4)])
        for mapping,expected in [({'青い':'蓝色'},None),({'青い':'甲','青 い':'乙'},None),({},'青い花鳥')]:
            with self.subTest(mapping=mapping):
                reader=match.Recognizer(match.Index(mapping),Mock())
                attempts=1 if reader.index.exact.get('青い') else 3
                reader.ocr.recognize.side_effect=['青い花鳥']*3+['青い']*attempts+['花鳥']*3
                src,zh=reader.recognize(block)
                self.assertEqual((src,zh),('青い 花鳥',''))
                self.assertEqual(match.request_key(reader,block,src),expected)

    def test_ocr_only_submits_consistent_glyphs(self):
        reader=match.Recognizer(match.Index({}),Mock())
        block,=match.blocks([quad(0,10,20,1),quad(1,32,20,2)])
        self.assertIsNone(match.request_key(reader,block,'花花'))
        self.assertEqual(match.request_key(reader,block,'花鳥'),'花鳥')
        screen=match.ScreenRegion((1,1,56,36),Image.new('L',(56,36)))
        self.assertIsNone(match.request_key(reader,screen,'。'))
        self.assertIsNone(match.request_key(reader,screen,'Menu'))
        self.assertEqual(match.request_key(reader,screen,'こんにちは'),'こんにちは')
