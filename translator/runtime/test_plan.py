"""Exercise the cross-project scene format with generated, non-game inputs."""
from pathlib import Path
import struct
import tempfile
import unittest

from runtime.plan import write_plan, crc
from runtime.test_missing import make_ks


class PlanTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.jp, self.cn, self.dest = [Path(temp.name)/s for s in ('jp','cn','dest')]
        for folder in (self.jp, self.cn, self.dest):
            folder.mkdir()
        make_ks(self.jp, [('a','abcdef'), ('b','second')])
        make_ks(self.cn, [('a','a1234def'), ('b','second')])
        for file in ('GOF.QPI','GOF.QPK'):
            (self.cn/file).write_bytes(b'font')
            (self.jp/file).write_bytes(b'original-font')

    def test_shifted_replacements_and_placeholders(self):
        stats = write_plan(self.jp, self.cn, self.dest, 'PCSG00614', {2:[(1,3,b'1234')]})
        self.assertEqual((stats['scenes'],stats['longer']), (1,1))
        qpi = (self.dest/'KS.QPI').read_bytes()
        qpk = (self.dest/'KS.QPK').read_bytes()
        start, size = struct.unpack_from('<II', qpi, 20+8*2)
        self.assertEqual(size,8)
        self.assertEqual(qpk[start:start+6], b'abcdef')
        plan = (self.dest/'scenes.bin').read_bytes()
        self.assertEqual(plan[:13], b'QRL1PCSG00614')
        self.assertEqual(crc(plan[:-4]), struct.unpack('<I',plan[-4:])[0])
        self.assertEqual(struct.unpack_from('<II',plan,49),(2,start))
        self.assertEqual((self.dest/'GOF.QPK').read_bytes(),b'font')

    def test_overlapping_or_wrong_translation_refused(self):
        for ops in ([(1,3,b'bad')],[(1,3,b'1234'),(2,4,b'abc')]):
            with self.assertRaises(ValueError):
                write_plan(self.jp,self.cn,self.dest,'PCSG00614',{2:ops})
        self.assertFalse((self.dest/'scenes.bin').exists())


if __name__=='__main__':
    unittest.main()
