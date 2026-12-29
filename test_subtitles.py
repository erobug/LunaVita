"""Synthetic regression tests for the external text layer."""
import unittest
from pathlib import Path
import tempfile

import mages
import subtitle_mode as sub
from test_mages import mes


class Mask:
    def __init__(self):
        self.data = bytearray(64+1536*24)

    def unpack(self):
        return bytes(self.data)


class SubtitleTest(unittest.TestCase):
    def test_live_settings_keep_font_and_separate_coordinates(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            faces = sub.subtitle_controls.font_choices(folder)
            saved = faces[1]
            (folder/'settings.txt').write_text(saved.key+' 27 4 -6 12 15')
            key, values = sub.subtitle_controls.settings(folder,faces)
            self.assertEqual(key,saved.key)
            self.assertEqual(values,[27,4,-6,12,15])
            self.assertEqual((folder/'live.txt').read_text().split()[1:],['1','27','4','-6','12','15'])
            (folder/'settings.txt').write_text('unknown 350 -500 -400 900 800')
            key, values = sub.subtitle_controls.settings(folder,faces)
            self.assertEqual(key,faces[0].key)
            self.assertEqual(values,[30,-100,-180,72,140])

    def test_dialogue_reserves_portrait_and_cursor_space(self):
        font = sub.font_menu.first_font(('msyhbd.ttc','msyh.ttc','simhei.ttf'))
        text = '夜色渐深，明天再一起去湖边散步吧。'
        image = sub.render_caption(text,font,30,sub.BODY_WIDTH+2*sub.PAD,True)
        pos = sub.positions({16:image},[b'\x08\xff']*17)
        x,y = pos[16]
        self.assertEqual((x,y),(256,432))
        self.assertLessEqual(x+image.width//2,820)
        self.assertGreater(image.info['cells']*sub.CELL,image.width//2)

    def test_markers_are_unique_and_dont_touch_visible_cells(self):
        assets = {key:Mask() for key in sub.FONT_FILES}
        assets['font.gxt'].data[64+1] = 255
        assets['font2_2.gxt'].data[64+1536+24] = 17
        codes = list(sub.empty_cells(assets,b'\x9c\xc2'))
        self.assertEqual(codes[0],0x9cc3)
        masks = sub.marker_masks(assets,codes)
        for name,buf in masks.items():
            self.assertEqual(buf[:64+72],assets[name].data[:64+72])
            self.assertEqual(buf[64+1536:],assets[name].data[64+1536:])
            for tag, code in enumerate(codes,1):
                offset=64+24*(code%64)
                self.assertEqual(buf[offset:offset+16],sub.SIGNATURE)
                bits=buf[offset+16:offset+24]
                self.assertLessEqual(max(bits),1)
                self.assertEqual(sum(bit<<n for n,bit in enumerate(bits)),tag)

    def test_speaker_coordinates_page_control_and_unknown_line_survive(self):
        prefix = b'\x01\x8d\xe3\x02\x11\x00\x88'
        unknown = b'\x81\xdd\x04\x80\x00\xff'
        data = mes(prefix+b'\x81\xdd\x81\xde\x08\xff',unknown)
        out = mages.rewrite(data, {0:'@@'}, {'@':0x9cd7})
        self.assertEqual(mages.messages(out)[1],[prefix+b'\x9c\xd7\x9c\xd7\x08\xff',unknown])

    def test_transparent_caption_wrap(self):
        font = sub.font_menu.first_font(('msyhbd.ttc','msyh.ttc','simhei.ttf'))
        image = sub.render_caption('透明字幕测试。'*5,font,24,646)
        self.assertEqual(image.mode,'RGBA')
        self.assertEqual(image.height,2*2*(24+6))
        self.assertLessEqual(image.width,646*2)
        self.assertEqual(image.getchannel('A').getextrema(),(0,255))
        self.assertEqual(image.getpixel((0,0))[3],0)
        with self.assertRaises(ValueError):
            sub.render_caption('字'*200,font,30,646)


if __name__ == '__main__':
    unittest.main()
