"""Synthetic KS/AKB fixtures. No game assets or translator service required."""
from contextlib import closing
from pathlib import Path
import sqlite3
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.missing import collect


def make_ks(directory, scripts):
    """Build a small AKB followed by a QPI placeholder and live KS entries."""
    pool = bytearray(b'group\0')
    files = bytearray()
    for name, _ in scripts:
        raw = name.encode('cp932')
        files.extend(struct.pack('<10I', 0, len(pool), zlib.crc32(raw), *([0] * 7)))
        pool.extend(raw + b'\0')
    header = struct.pack('<11I', 0x424B41, 1, len(scripts), 0, 52 + len(files), *([0] * 6))
    akb = header + struct.pack('<2I', 0, zlib.crc32(b'group')) + files + pool
    payloads = [akb, None] + [text.encode('cp932') for _, text in scripts]
    common = struct.pack('<4I', len(payloads) - 1, 0, 0, 0)
    qpi, qpk = bytearray(b'QPI\0' + common), bytearray(b'QPK\0' + common)
    for raw in payloads:
        if raw is None:
            qpi.extend(struct.pack('<II', len(qpk), 0))
        else:
            qpk.extend(b'\0' * (-len(qpk) % 2048))
            qpi.extend(struct.pack('<II', len(qpk), len(raw)))
            qpk.extend(raw)
    (directory / 'KS.QPI').write_bytes(qpi)
    (directory / 'KS.QPK').write_bytes(qpk)


class MissingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.db = self.data / 'translations.sqlite'
        self.profile = {'prefix_mode': 'none', 'player_src': 'アキ'}
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('CREATE TABLE artificialtrans(id INTEGER PRIMARY KEY,source TEXT,machineTrans TEXT,origin TEXT)')
            db.executemany('INSERT INTO artificialtrans(source,machineTrans) VALUES(?,?)',
                           [(key, '{"rengong":"已有译文"}') for key in ('朝　空？', 'アキ「空」')])
            db.commit()

    def test_scene_filters_and_normalization(self):
        make_ks(self.data, [
            ('one', '; duplicate.ks\r\n[message]朝空?[/message][message name="月"]雪[br]空！[/message]'),
            ('two', '; duplicate.ks\r\n[message]雨[/message][message]雪 空！[/message]'),
        ])
        self.profile['normalize_punct'] = True
        data_before = {f.name: f.read_bytes() for f in self.data.iterdir()}
        self.assertEqual(collect(self.data, self.db, self.profile), ['雪空!', '雨'])
        self.assertEqual(collect(self.data, self.db, self.profile, ['ONE.ks']), ['雪空!'])
        self.assertEqual(collect(self.data, self.db, self.profile, ['two']), ['雨', '雪空!'])
        self.assertEqual(collect(self.data, self.db, self.profile, ['3']), ['雨', '雪空!'])
        with self.assertRaisesRegex(ValueError, 'Unknown'):
            collect(self.data, self.db, self.profile, ['one', 'duplicate.ks'])
        self.assertEqual(data_before, {f.name: f.read_bytes() for f in self.data.iterdir()})

    def test_speaker_lookup_and_fallback(self):
        make_ks(self.data, [('scene', '[message]「空」[/message][message name="雪"]「月」[/message]'
                                      '[message]朝[/message][message]「夜」[/message]')])
        for mode in ('speaker', 'auto'):
            with self.subTest(mode=mode):
                self.profile['prefix_mode'] = mode
                self.assertEqual(collect(self.data, self.db, self.profile), ['朝', '「夜」'])

    def test_no_commands_macros_comments_or_test_scenes(self):
        make_ks(self.data, [
            ('test01', '[message]練習[/message]'),
            ('debug', '; 開発用テスト\r\n[message]練習[/message]'),
            ('normal', '; [message]注釈[/message]\r\n[message]　[/message]'
                       '[message]こんにちは[print value="firstname"][/message]'
                       '[message][unknown]空[/message][message][familyname][/message]'
                       '[select word="選択"][message][f]昼[/f][/message]'),
        ])
        self.assertEqual(collect(self.data, self.db, self.profile), ['昼'])
        self.assertEqual(collect(self.data, self.db, self.profile, ['test01']), [])


if __name__ == '__main__':
    unittest.main()
