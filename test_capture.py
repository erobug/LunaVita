"""Offline stream and anonymous QR probe checks."""
from pathlib import Path
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace
from capture import Lookup, Streams, follow, translations
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent/'translator'))
import probe_qr


class CaptureTest(unittest.TestCase):
    def setUp(self):
        self.out = []
        self.streams = Streams(self.out.append)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def send(self, text, ms, thread=1, source='strlen', codec='utf8'):
        self.streams.feed(f'{ms}\t{thread}\t{source}\t{text.encode(codec).hex()}')

    def test_progressive_and_duplicate(self):
        self.send('今日', 1)
        self.send('今日は晴れ', 42)
        self.send('今日は晴れ', 80, source='strcpy')
        self.send('今日は晴れ', 2000)
        self.streams.flush()
        self.assertEqual([e.text for e in self.out], ['今日は晴れ']*2)
        self.assertEqual(self.streams.stats['duplicates'], 1)

    def test_glyph_streams_are_separate(self):
        for i, ch in enumerate('ここで'):
            self.send(ch, i*10, 2, 'sceFontGetCharInfo', 'utf-16-le')
            self.send('花', i*10, 3, 'sceFontGetCharInfo', 'utf-16-le')
        self.streams.flush(300)
        self.assertEqual([e.text for e in self.out], ['ここで', '花花花'])

    def test_cp932_and_malformed(self):
        self.send('天気予報', 0, codec='cp932')
        self.send('abc/123', 10)
        self.streams.feed('invalid')
        self.streams.feed('33\t1\tsceFont\t00d8')
        self.streams.feed('34\t1\tstrlen\tff')
        self.streams.flush()
        self.assertEqual([e.text for e in self.out], ['天気予報'])
        self.assertEqual(self.streams.stats['malformed'], 2)

    def test_final_drain(self):
        path = self.root/'input.tsv'
        path.write_text('0\t0\tocr\t'+'花火'.encode().hex()+'\n# calls=2 dropped=0\n1\t2', encoding='ascii')
        child = SimpleNamespace(returncode=0, poll=lambda: 0)
        self.assertEqual(follow(path, child, self.streams), 0)
        self.assertEqual(self.out[0].text, '花火')
        self.assertEqual(self.streams.stats['calls'], 2)
        self.assertEqual(self.streams.stats['incomplete'], 1)

    def test_ocr_still_frame_and_punctuation(self):
        for ms in range(0, 10000, 1500):
            self.send('元気ですか?', ms, source='ocr')
        self.streams.flush()
        self.assertEqual(len(self.out), 1)
        lookup = Lookup({'元気ですか？':'你好吗？'})
        self.assertEqual(lookup.get(self.out[0].text), '你好吗？')
        conflict = Lookup({'花火！？':'a', '花火!?':'b'})
        self.assertEqual(conflict.get('花火！？'), 'a')
        self.assertIsNone(conflict.get('花火!？'))

    def test_read_only_lookups(self):
        path = self.root/'[db]#.sqlite'
        db = sqlite3.connect(path)
        db.execute('create table artificialtrans(id integer, source text, machineTrans text)')
        db.execute('insert into artificialtrans values(1,?,?)', ('天気', '{"rengong":"天气"}'))
        db.commit()
        db.close()
        before = path.read_bytes()
        self.assertEqual(translations(path), {'天気':'天气'})
        self.assertEqual(path.read_bytes(), before)

    def test_no_false_qr_match(self):
        for name in probe_qr.FILES:
            (self.root/name).write_bytes(b'not a resource')
        with self.assertRaises(ValueError):
            probe_qr.probe(self.root)
        self.assertEqual(len(list(self.root.iterdir())), 4)


if __name__ == '__main__':
    unittest.main()
