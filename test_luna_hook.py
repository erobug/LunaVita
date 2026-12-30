"""Direct Hook fixtures. No external services, games or Japanese OCR required."""
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import luna_hook as hook
from universal_match import Index, Recognizer, decode_candidates, run, watch


def packet(payload, channel=1, seq=1):
    return hook.HEADER.pack(seq, hook.TAG, 224, 415, 494, 100, channel, len(payload)) + payload


def sfo(version):
    return (struct.pack('<4s4I', b'\0PSF', 257, 36, 44, 1)
            + struct.pack('<HHIII', 0, 0x204, len(version), 8, 0) + b'APP_VER\0' + version)


class HookTests(unittest.TestCase):
    def test_title_gate(self):
        good = sfo(b'01.00\0')
        for title in hook.SUPPORTED:
            hook.check_version(title, good)
        with self.assertRaises(ValueError):
            hook.check_version('PCSG01183', good)
        for bad in (b'', good[:-2], sfo(b'01.01\0'), good.replace(b'APP_VER', b'BAD_KEY')):
            with self.assertRaises(ValueError):
                hook.check_version(hook.ANGELIQUE, bad)

    def test_hook_lookup_no_ocr(self):
        ocr = Mock()
        reader = Recognizer(Index({'青い花':'蓝花','花！':'甲','花!':'乙'}), ocr)
        for src, expected in [('青い　\n花　','蓝花'),('青い鳥',''),('花！','')]:
            _, (event,) = decode_candidates(packet(src.encode('cp932')))
            self.assertEqual(reader.recognize(event), (src,expected))
        self.assertEqual(hook.decode_event(packet('花'.encode('cp932')+b'\x87\x60\x87\x5f'))[1].text,'花')
        self.assertEqual(hook.decode_event(packet('空と海'.encode(),4))[1].text,'空と海')
        self.assertFalse(ocr.recognize.called)

    def test_invalid_and_empty(self):
        for payload in (b'', b'\x82', b'A\0B'):
            self.assertEqual(hook.decode_event(packet(payload))[1].text, '')
        for data in (b'bad', packet(b'x')[:-1], packet(b'x',99), packet(b'x'*1024),packet(b'x',seq=0)):
            with self.assertRaises(ValueError):
                hook.decode_event(data)

    def test_page_history(self):
        raw=packet('最新'.encode('cp932'),5,24)
        tail=struct.pack('<I',4)+'青空'.encode('cp932')
        self.assertEqual(hook.decode_event(raw+tail)[1].prior,('青空',))
        for data in (raw+tail[:-1],raw+tail*12,raw+b'x',packet(b'a')+tail):
            with self.assertRaises(ValueError):
                hook.decode_event(data)
        reader=Recognizer(Index({'青空':'蓝天'}),None)
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/'frame.bin').write_bytes(raw+tail)
            watch(folder,reader,False,Mock(side_effect=[True,False]),hook=True,overlay=True,hide=True,paired=True)
            reply=list(map(int,(folder/'reply.txt').read_text().split()))
            self.assertEqual(reply[:3],[24,1,1])
            self.assertEqual(reply[8:],[0,2,0,1,1,2,ord('蓝'),ord('天'),2,0,1])

    def test_three_encodings(self):
        def decode(text, channel):
            codec = 'utf-16le' if channel in (6, 7) else 'cp932'
            return hook.decode_event(packet(text.encode(codec),channel))[1].text
        self.assertEqual(decode('空　ﾊﾅ',5),'空　ﾊﾅ')
        self.assertEqual(decode('ｻｸﾗ､テスト｡',8),'さくら、テスト。')
        self.assertEqual(decode(r'A[wait]青\n空\k%x%C#ff00aa;星%r%B%p-1;',6),'A青空%x星')
        self.assertEqual(decode(r'A[wait,3]雪\n　花',7),'A雪花')
        for invalid in (b'A', b'\x00\xd8', b'\0\0'):
            self.assertEqual(hook.decode_event(packet(invalid,6))[1].text,'')

    def test_auto_protocol_uses_the_selected_channel_codec(self):
        for channel,encoding in [(5,'cp932'),(7,'utf-16le'),(19,'utf8')]:
            src='青空'.encode(encoding)
            prev='海原'.encode(encoding)
            p=packet(src,channel,2)+b'AUTO'+struct.pack('<I',len(prev))+prev
            _,line=hook.decode_event(p)
            self.assertTrue(line.automatic)
            self.assertEqual(line.prior,('海原',))
            with self.assertRaises(ValueError):
                hook.decode_event(p[:-1])
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)
                (path/'frame.bin').write_bytes(p)
                reader=Recognizer(Index({'青空':'晴空','海原':'大海'}),None)
                watch(path,reader,False,Mock(side_effect=[True,False]),hook=True,overlay=True,hide=True)
                reply=list(map(int,(path/'reply.txt').read_text().split()))
                self.assertEqual(reply[8:],[2,ord('晴'),ord('空'),2,0,1,0,1,2,ord('大'),ord('海'),2,0,1,0])

    @patch('universal_match.hook_layout.initialize',side_effect=AssertionError('preset used'))
    @patch('universal_match.capture.translations',return_value={'青空':'晴空'})
    def test_auto_does_not_select_a_title_display_rule(self,load,layout):
        import universal_match
        args=SimpleNamespace(hook=True,db='sample',inspect=False,hide_glyphs=True,hook_overlay=True,auto_layout=True)
        for title in [*hook.SUPPORTED,'PCSG99999']:
            with tempfile.TemporaryDirectory() as tmp:
                env={}
                reader,inspect=universal_match.setup_reader(title,Path(tmp),env,args)
                self.assertFalse(inspect)
                self.assertIsNone(reader.ocr)
                self.assertIn('LUNAVITA_AUTO_LAYOUT',env)
                self.assertNotIn('LUNAVITA_PAIRED_PAGES',env)
                self.assertFalse((Path(tmp)/'settings.txt').exists())
        layout.assert_not_called()

    def test_preserve_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            hook.initial_cover(folder)
            path = folder/'settings.txt'
            self.assertIn('224 415 494 100',path.read_text())
            path.write_text('custom')
            hook.initial_cover(folder)
            self.assertEqual(path.read_text(),'custom')

    @patch('universal_match.subprocess.Popen')
    @patch('universal_match.watch')
    @patch('universal_match.JapaneseOCR')
    @patch('universal_match.capture.translations')
    def test_launch_never_starts_ocr(self,load,ocr,monitor,child):
        args=SimpleNamespace(db='synthetic',inspect=False,hook=True,screen=False,region=1)
        child.return_value.returncode=0
        for title,mapping,observe in (('PCSG00619',{'花':'花'},True),
                                      (hook.TSUKI,{'花':'花'},True),
                                      (hook.KENKA,{'花':'花'},True),
                                      (hook.FLOWERS,{'花':'花'},True),
                                      ('PCSG00696',{},True),
                                      ('PCSG00696',{'花':'花'},False)):
            with tempfile.TemporaryDirectory() as tmp:
                env={}
                load.return_value=mapping
                self.assertEqual(run(title,Path(tmp),env,args),0)
                self.assertEqual('LUNAVITA_OBSERVE' in env,observe)
                self.assertEqual(monitor.call_args.args[2],observe)
                self.assertEqual((Path(tmp)/'settings.txt').exists(),not observe)
        ocr.assert_not_called()

    @patch('universal_match.time.sleep')
    def test_only_body_can_cover(self, _):
        reader = Recognizer(Index({'青空':'蓝天'}),None)
        for channel,inspect in ((1,True),(2,False),(3,False),(4,False),(1,False)):
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                (folder/'frame.bin').write_bytes(packet('青空'.encode('utf8' if channel==4 else 'cp932'),channel,45))
                watch(folder,reader,inspect,Mock(side_effect=[True,False]),hook=True)
                reply = folder/'reply.txt'
                self.assertEqual(reply.exists(),channel==1 and not inspect)
                if reply.exists():
                    self.assertTrue(reply.read_text().startswith('45 1 2 224 415 494 100 0 2 '))
