"""MPK proof-of-concept regression tests. Synthetic messages and files only."""
from pathlib import Path
import sqlite3
import struct
import tempfile
import unittest
import zlib
from contextlib import closing

import mages as m


def mes(*records):
    header = bytearray(struct.pack('<4sIII', b'MES\0', 2, len(records), 16+12*len(records)))
    body = bytearray()
    for i, raw in enumerate(records):
        header.extend(struct.pack('<III', i*100, len(body), len(body)))
        body.extend(raw)
    return bytes(header+body)


def mpk():
    data = bytearray(b'MPK\0\0\0\2\0\2'+bytes(2048-9))
    for i, name in enumerate([b'first.msb',b'second.scx']):
        payload = b'content'
        if i:
            payload = zlib.compress(payload)
        struct.pack_into('<IIQQQ224s', data, 64+i*256, i, i, len(data), len(payload), 7, name)
        data.extend(payload)
        if not i:
            data.extend(bytes(2048-len(payload)))
    return data


class MagesTest(unittest.TestCase):
    def test_ruby_and_position(self):
        prefix = b'\x01\x8d\xe3\x02\x11\0\x98\x12\0\xfa'
        line = m.parse(prefix+b'\x09\x82\xe3\x0a\x81\xde\x0b\x81\xdd\x08\xff')
        self.assertEqual(line, m.Line(prefix, '一あ', b'\x08\xff'))
        for raw in [b'\x81\xdd',b'\x09\x81\xdd\xff',b'\x81\xdd\x04\xff',b'\x81\xff',b'\xff']:
            self.assertIsNone(m.parse(raw))

    def test_reindex_and_keep_other_bytes(self):
        other = b'\x01\x80\x01\x02\x81\xdd\x03\xff'
        source = mes(b'\x81\xdd\x08\xff',other)
        result = m.rewrite(source,{0:'中文'}, {'中':0x9801,'文':0x9802})
        rows, records = m.messages(result)
        self.assertEqual(rows[1], (100,6,6))
        self.assertEqual(records,[b'\x98\x01\x98\x02\x08\xff',other])
        invalid = bytearray(source)
        struct.pack_into('<I',invalid,24,1)
        with self.assertRaises(ValueError):
            m.rewrite(invalid,{},{})

    def test_repack_and_reject_overlaps(self):
        source = mpk()
        files = m.archive(source)
        large = bytes(3000)
        new = m.archive(m.repack(source,files,{'first.msb':large}))
        self.assertEqual(new['first.msb'].unpack(),large)
        self.assertEqual(new['second.scx'].start,6144)
        self.assertEqual(new['second.scx'].packed,files['second.scx'].packed)
        self.assertEqual(new['second.scx'].unpack(),b'content')
        struct.pack_into('<Q',source,64+256+8,2048)
        with self.assertRaises(ValueError):
            m.archive(source)

    def test_ocr_is_not_a_source_and_edits_survive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root/'sample.sqlite'
            lines = {(m.OPENING,0):m.Line(b'','日本語',b'\xff')}
            m.collect(db,lines)
            with closing(sqlite3.connect(db)) as conn, conn:
                conn.execute('UPDATE artificialtrans SET machineTrans=?', ('{"rengong":"日语"}',))
            m.collect(db,lines)
            trace = root/'test.tsv'
            trace.write_text(''.join(f'{i*3000}\t0\tocr\t{s.encode().hex()}\n'
                                     for i,s in enumerate(('日本語','日本誤'))),encoding='ascii')
            for _ in range(2):
                m.import_trace(db,trace)
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(conn.execute('SELECT count(*),count(source_id) FROM observations').fetchone(), (2,1))
                self.assertEqual(conn.execute('SELECT machineTrans FROM artificialtrans').fetchall(),
                                 [('{"rengong":"日语"}',)])


if __name__ == '__main__':
    unittest.main()
