"""Synthetic draw and lookup fixtures. No game installation or OCR required."""
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from PIL import Image

import subtitle_controls
import universal_match as match
from universal import Draw, read_frame
from universal_match import Index, Recognizer, blocks, position, respond, watch, decode_candidates


def quad(slot,x,y,ink,w=22,h=22,screen=None):
    u=[0.]*64
    v=[0.]*16
    if screen:
        v[0],v[1]=x/960,y/544
        v[9],v[10]=(x+screen)/960,v[1]
    else:
        u[12:16]=[x,y,w,h]
    return Draw(slot,w,h,0,4,slot+1,10,20,0,tuple(u),tuple(v),bytes([ink])*(w*h))


class UniversalTests(unittest.TestCase):
    def screen_session(self, *, inspect=False, screen=True):
        folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        (folder/'settings.txt').write_text('default 24 1 0 0 0\ncover-v1 0 1450552 206 399 642 116\n')
        (folder/'frame.bin').write_bytes(struct.pack('<6I',23,0xffffffff,206,399,642,116)
                                         +bytes([240,20])*(642*116//2))
        args=SimpleNamespace(db=None,hook=False,inspect=inspect,screen=screen,
                             translation_root=folder,region=1)
        self.enterContext(patch.object(match,'database',return_value=None))
        self.enterContext(patch.object(match,'selection',return_value=None))
        return folder,args

    def test_no_library_never_requests_green_highlight(self):
        for screen in (True,False):
            folder,args=self.screen_session(screen=screen)
            if not screen:
                draws=[quad(0,10,20,1),quad(1,32,20,2)]
                self.enterContext(patch.object(match,'read_frame',return_value=(23,draws)))
            reader,inspect=match.setup_reader('PCSG01183',folder,{},args)
            reader.ocr=Mock()
            reader.ocr.recognize.return_value='花鳥'
            watch(folder,reader,inspect,Mock(side_effect=[True,True,False]))
            reader.ocr.recognize.assert_called()
            self.assertFalse((folder/'reply.txt').exists())

    def test_explicit_screen_inspection_keeps_green_highlight(self):
        folder,args=self.screen_session(inspect=True)
        reader,inspect=match.setup_reader('PCSG01183',folder,{},args)
        reader.ocr=Mock()
        reader.ocr.recognize.return_value='花鳥'
        watch(folder,reader,inspect,Mock(side_effect=[True,False]))
        self.assertEqual((folder/'reply.txt').read_text(),'23 1 1 206 399 642 116 0 0')

    @patch('universal_match.subprocess.Popen')
    @patch('universal_match.JapaneseOCR')
    def test_ocr_failure_does_not_enable_diagnostics(self,ocr,child):
        folder,args=self.screen_session()
        for calls in ([RuntimeError('startup')],['',RuntimeError('mid-game')]):
            ocr.return_value.recognize.side_effect=calls
            child.return_value.poll.side_effect=[None,None,0]
            match.run('PCSG01183',folder,{},args)
            self.assertFalse((folder/'reply.txt').exists())

    def test_screen_ellipsis_preserves_ambiguity(self):
        idx=Index({'おはよう…':'早啊', '鳥…鳥':'鸟'})
        from universal_match import screen_key
        self.assertEqual(idx.screen[screen_key('おはよう・')],'早啊')
        self.assertEqual(idx.screen[screen_key('鳥・・鳥')],'鸟')
        self.assertNotEqual(screen_key('鳥・鳥'),screen_key('鳥…鳥'))
        self.assertIsNone(Index({'雨…':'甲','雨・・':'乙'}).screen[screen_key('雨…')])

    def test_screen_region_exact_only(self):
        header=struct.pack('<6I',23,0xffffffff,20,30,40,25)
        pixels=bytes([240,20])*500
        seq,(region,)=decode_candidates(header+pixels)
        self.assertEqual((seq,region.rect,region.slots),(23,(20,30,40,25),()))
        for bad in (header+pixels[:-1],struct.pack('<6I',23,0xffffffff,930,30,40,25)+pixels):
            with self.assertRaises(ValueError):
                decode_candidates(bad)
        ocr=Mock()
        reader=Recognizer(Index({'青い花が咲きました。':'蓝花开了。'}),ocr)
        ocr.recognize.return_value='青い花が咲きましだ。'
        self.assertEqual(reader.recognize(region)[1],'')
        ocr.recognize.return_value='青い花が咲きました。'
        self.assertEqual(reader.recognize(region)[1],'蓝花开了。')
        region.image.paste(255,(0,0,40,25))
        self.assertEqual(reader.recognize(region),('',''))

    def test_cover_controls_do_not_reset_font_or_offsets(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            faces=subtitle_controls.font_choices(folder)
            setting=f'{faces[1].key} 25 4 -8 12 -15\ncover-v1 1 2236962 150 392 600 114\n'
            (folder/'settings.txt').write_text(setting,encoding='ascii')
            key,values=subtitle_controls.settings(folder,faces)
            self.assertEqual((key,values),(faces[1].key,[25,4,-8,12,-15]))
            subtitle_controls.cover_menu(folder)
            self.assertEqual((folder/'settings.txt').read_text(),setting)
            for i in range(8):
                with Image.open(folder/f'cover{i}.png') as image:
                    self.assertEqual(image.size,(800,88) if i<6 else (480,44))
            for i in range(4):
                with Image.open(folder/f'wait{i}.png') as image:
                    self.assertEqual(image.size,(800,54))

    def test_decode(self):
        record=struct.pack('<II8I80f',17,1,10,12,0,4,2,1,2,0,*([0]*80))+bytes(120)
        seq,ds=read_frame(record)
        self.assertEqual((seq,len(ds[0].mask)),(17,120))
        self.assertIsNone(position(ds[0]))
        for bad in (b'',record[:25],record[:-1],record+b'x',struct.pack('<II',2,257)):
            with self.assertRaises(ValueError):
                read_frame(bad)

    def test_reversed_and_variable_size(self):
        ds=[quad(0,60,220,1),quad(1,39,220,2,h=23),quad(2,16,220,3),
            quad(3,16,251,4),quad(4,38,251,5),quad(5,750,40,9)]
        b,=blocks(ds)
        self.assertEqual([g.draw.slot for g in b.glyphs],[2,1,0,3,4])
        self.assertEqual(b.rect,(16,220,66,53))

    def test_keep_name_and_include_shadows_and_ruby(self):
        ds=[quad(0,22,466,1,screen=19),quad(1,41,466,2,screen=19),
            quad(2,201,380,3,screen=22),quad(3,223,380,4,screen=22),
            quad(4,245,380,5,screen=22),quad(5,201,371,6,screen=9),
            quad(6,203,382,3,screen=22),quad(7,225,382,4,screen=22)]
        body,name=blocks(ds)
        self.assertEqual(len(body.glyphs),3)
        self.assertEqual(body.slots,[2,3,4,5,6,7])
        self.assertEqual(name.slots,[0,1])

    def test_ambiguous_and_short(self):
        idx=Index({'猫！':'甲','猫!':'乙','小鳥':'丙'})
        self.assertIsNone(idx.match([1,2],'猫!',{}))
        self.assertIsNone(idx.match([1,2],'大鳥',{}))
        self.assertIsNone(idx.match([1,1],'小鳥',{}))
        self.assertIsNone(idx.match([1,2],'小鳥',{1:'大'}))

    def test_conservative_correction(self):
        keys=list(range(8))
        line='冬森空花鳥雲月雪'
        idx=Index({line:'译文'})
        self.assertEqual(idx.match(keys,'冬森空花島雲月雪',{}),(line,'译文'))
        idx=Index({line:'甲','冬森空花山雲月雪':'乙'})
        self.assertIsNone(idx.match(keys,'冬森空花島雲月雪',{}))
        self.assertIsNone(idx.match([1]*8,line,{}))

    def test_missing_punctuation_needs_unique_pattern(self):
        keys=[0,1,1,2,3,4,1,1,5]
        src='「……雨の日……」'
        self.assertEqual(Index({src:'雨天'}).match(keys,'雨の日',{}),(src,'雨天'))
        self.assertIsNone(Index({src:'雨天','「……虹の日……」':'彩虹'}).match(keys,'雨の日',{}))

    def test_cache_is_local_and_skips_ocr(self):
        ocr=Mock()
        ocr.recognize.return_value='花鳥'
        idx=Index({'花鳥':'花鸟','鳥花':'鸟花'})
        reader=Recognizer(idx,ocr)
        b,=blocks([quad(0,10,20,1),quad(1,32,20,2)])
        self.assertEqual(reader.recognize(b)[1],'花鸟')
        self.assertEqual(reader.line(b.glyphs[::-1])[1],'鸟花')
        self.assertEqual(ocr.recognize.call_count,1)
        self.assertFalse(Recognizer(idx,ocr).known)

    def test_miss_in_multiline_keeps_whole_block(self):
        ocr=Mock()
        ocr.recognize.side_effect=lambda im:'花鳥' if im.width==228 else '空'
        reader=Recognizer(Index({'花鳥':'花鸟'}),ocr)
        b,=blocks([quad(0,10,20,1),quad(1,32,20,2),quad(2,10,52,3)])
        self.assertEqual(reader.recognize(b)[1],'')

    def test_reply(self):
        b,=blocks([quad(0,10,20,1),quad(1,32,20,2)])
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            respond(folder,12,1,b,'')
            self.assertEqual((folder/'reply.txt').read_text(),'12 1 1 10 20 44 22 2 0 1 0')
            respond(folder,12,2,b,'云')
            self.assertEqual((folder/'reply.txt').read_text(),f'12 2 2 10 20 44 22 2 0 1 1 {ord("云")}')

    @patch('universal_match.selection',return_value=None)
    @patch('universal_match.time.sleep')
    def test_inspect_never_suppresses_or_falls_back_to_other_region(self,*_):
        ds=[quad(0,10,20,1),quad(1,32,20,2)]
        reader=Mock()
        reader.recognize.return_value=('花鳥','花鸟')
        with tempfile.TemporaryDirectory() as tmp, patch('universal_match.read_frame',return_value=(4,ds)):
            folder=Path(tmp)
            (folder/'frame.bin').write_bytes(b'frame')
            watch(folder,reader,False,Mock(side_effect=[True,False]),1)
            self.assertFalse((folder/'reply.txt').exists())
            watch(folder,reader,True,Mock(side_effect=[True,False]))
            self.assertEqual((folder/'reply.txt').read_text().split()[2],'1')
            watch(folder,reader,False,Mock(side_effect=[True,False]))
            self.assertEqual((folder/'reply.txt').read_text().split()[2],'2')


if __name__=='__main__':
    unittest.main()
