"""Synthetic discovery fixtures. No emulator, game files or active Hook rules."""
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import discover
from universal_match import normalize


def digest(s):
    return hashlib.sha256(normalize(s).encode()).hexdigest()


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder/'work').mkdir()
        self.path = self.folder/'work/samples.tsv'
        self.path.write_bytes(b'LV1\t2164260864\t100\n')

    def write(self, text, codec='cp932', reg=0, offset=4):
        with self.path.open('ab') as stream:
            row = f"{0x81000000+offset}\t{reg}\t{int(codec=='utf-16le')}\t{text.encode(codec).hex()}\n"
            stream.write(row.encode())
            return stream.tell()

    def test_reject_invalid_sites_and_incomplete_streams(self):
        end = self.write('星空',reg=5)
        with self.assertRaises(ValueError):
            discover.read_samples(self.path,[end])
        with self.assertRaises(ValueError):
            discover.read_samples(self.path,[end+1])
        self.path.write_bytes(b'LV1\t2164260864\t100\n')
        end = self.write('海風', offset=100)
        with self.assertRaises(ValueError):
            discover.read_samples(self.path,[end])

    def test_cutoffs_do_not_reuse_previous_text(self):
        a = self.write('赤い花')
        b = self.write('青い星')
        groups,n,limited = discover.read_samples(self.path,[a,a,b])
        self.assertEqual(n,2)
        self.assertFalse(limited)
        self.assertEqual(groups[0x81000004,0,'cp932'],{0:['赤い花'],2:['青い星']})
        with self.path.open('ab') as f:
            f.write(b'LIMIT\n')
        self.assertTrue(discover.read_samples(self.path,[self.path.stat().st_size])[2])

    def test_three_codecs_and_bad_input(self):
        for codec in ('utf-16le','utf-8','cp932'):
            self.assertIn((codec,'海の色'), list(discover.decode('海の色'.encode(codec),codec=='utf-16le')))
        for data, wide in [(b'\x81',False),(b'\x00\xd8',True),(b'A\x00A',False),(b'example',False)]:
            self.assertFalse(list(discover.decode(data,wide)))

    def test_current_beats_preload_and_missing_lines(self):
        sites = {(0x81001000,0,'utf-8'):{0:['夏の空','冬の空']},
                 (0x81002000,2,'cp932'):{0:['夏の空'],1:['冬の空']}}
        rows = discover.rank(sites,[(0,'first',digest('夏の空')),(1,'next',digest('冬の空'))])
        self.assertEqual(rows[0]['luna_pc'],'0x80006000')
        self.assertEqual(rows[0]['matches'],['first','next'])
        self.assertEqual(rows[1]['matches'],[])
        self.assertEqual(rows[1]['overwritten'],['first'])

    def test_blind_filter_selection(self):
        groups = {(0x81002000,1,'cp932'):{0:['空ﾉ色'],1:['花ﾉ香ﾘ']},
                  (0x81002004,1,'utf-16le'):{0:[r'花\n雨']}}
        rows = discover.rank(groups,[(0,'first',None),(1,'second',None)])
        self.assertEqual(rows[0]['samples'],{'first':'空の色','second':'花の香り'})
        self.assertEqual(rows[1]['samples'],{'first':'花雨'})
        self.assertFalse(rows[0]['matches'])

    def test_unknown_title_without_digest_and_html_escaping(self):
        msg = '青空<script>'
        self.write(msg,codec='utf-8',reg=1)
        cutoff = self.write(msg,codec='utf-8',reg=2)
        events = [dict(event='launch',title='PCSG99999'),dict(event='matched',name='story',sample_end=cutoff),
                  dict(event='done'),dict(event='exit',code=0)]
        (self.folder/'route.json').write_text('[{"name":"story","dialogue":true}]')
        log = self.folder/'events.jsonl'
        log.write_text('\n'.join(map(json.dumps,events)))
        with redirect_stdout(StringIO()):
            result = discover.report(self.folder)
        self.assertFalse(result['references'])
        html = (self.folder/'candidates.html').read_text(encoding='utf8')
        self.assertIn('00-story.png',html)
        self.assertIn('另有 1 组同文',html)
        self.assertNotIn('<script>',html)
        self.assertIn('&lt;script&gt;',html)
        log.write_text('\n'.join(map(json.dumps,events[:-1])))
        with self.assertRaises(ValueError):
            discover.report(self.folder)
