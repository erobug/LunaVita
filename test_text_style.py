"""Font effects and per-mode selection, without starting the emulator."""
import tempfile
import unittest
from pathlib import Path
from PIL import Image

import font_menu as fonts
import font_panel
import luna_hook
import subtitle_controls
from text_style import Style, compose, save_subtitle


class StyleTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.mask = Image.new('L', (31,31))
        self.mask.putpixel((15,15),255)

    def test_native_defaults_and_bad_files(self):
        for text in ('', 'effects-v2 0 0 0 0 0 0 0 0 0 0',
                     'effects-v1 4 1 2 3 4 5 6 7 8 9 extra',
                     'effects-v1 1 1 2 3 4 5 6 7 8 201'):
            (self.folder/'effects.txt').write_text(text)
            self.assertEqual(Style.read(self.folder,True),Style(edge=0))
            self.assertEqual(Style.read(self.folder),Style())
        for params in (dict(angle=361),dict(radius=-1),dict(ink=0x1000000),
                       dict(opacity=101),dict(distance=13),dict(edge=7)):
            with self.assertRaises(ValueError):
                Style(**params)

    def test_custom_slot_and_existing_layout(self):
        settings = self.folder/'settings.txt'
        tail=' 28 3 -2 5 7\ncover-v1 1 2357 100 400 640 110\nwait-ms 65\n'
        settings.write_text('default'+tail)
        faces=subtitle_controls.font_choices(self.folder,reserve=True)
        self.assertEqual([f.key for f in faces[:2]],['default','custom'])
        font=faces[0].path
        style=Style(6,0xffffff,100,12,360,0x123456,100,12,0xaa22aa,200)
        save_subtitle(self.folder,'custom',font,style)
        self.assertEqual(Style.read(self.folder),style)
        self.assertEqual(settings.read_text(),'custom'+tail)
        self.assertEqual(subtitle_controls.settings(self.folder,faces)[0],'custom')
        with self.assertRaises(ValueError):
            save_subtitle(self.folder,'custom',self.folder/'missing.otf',Style())
        self.assertEqual(Style.read(self.folder),style)
        save_subtitle(self.folder,'default','',style)
        self.assertEqual(settings.read_text(),'default'+tail)
        self.assertEqual(fonts.custom_path(self.folder),str(font.resolve()))
        self.assertFalse(any(p.suffix.lower() in fonts.EXTENSIONS for p in self.folder.iterdir()))
        self.assertFalse(fonts.custom_path(self.folder/'other'))

    def test_font_before_first_layout(self):
        save_subtitle(self.folder,'default','',Style())
        self.assertTrue(luna_hook.needs_cover(self.folder))
        luna_hook.initial_cover(self.folder,(42,2,3,4,5))
        self.assertFalse(luna_hook.needs_cover(self.folder))
        settings=self.folder/'settings.txt'
        self.assertIn('cover-v1 1 42 2 3 4 5',settings.read_text())
        disabled=settings.read_text().replace('cover-v1 1','cover-v1 0')
        settings.write_text(disabled)
        luna_hook.initial_cover(self.folder)
        self.assertEqual(settings.read_text(),disabled)

    def test_invalid_reserved_slot(self):
        faces=subtitle_controls.font_choices(self.folder,reserve=True)
        (self.folder/'settings.txt').write_text('custom 26 1 2 3 4')
        self.assertEqual(subtitle_controls.settings(self.folder,faces),('default',[26,1,2,3,4]))

    def test_direction_outline_and_opacity(self):
        for angle,x,y in ((0,20,15),(90,15,20),(180,10,15),(270,15,10)):
            style=Style(1,0x112233,100,5,angle,0x442211,50)
            out=compose(self.mask,style)
            self.assertEqual(out.getpixel((15,15)),(255,255,255,255))
            self.assertEqual(out.getpixel((14,15)),(17,34,51,255))
            self.assertEqual(out.getpixel((x,y)),(68,34,17,128))
            self.assertEqual(out.getpixel((30-x,30-y))[3],0)

    def test_glow_and_no_effect(self):
        def pixel(strength):
            return compose(self.mask,Style(edge=0,radius=3,light=0x1a2b3c,strength=strength)).getpixel((16,15))
        self.assertEqual(pixel(0)[3],0)
        self.assertEqual(pixel(100)[:3],(26,43,60))
        self.assertGreater(pixel(200)[3],pixel(100)[3])

    def test_launch_modes(self):
        args=font_panel.launch_args
        self.assertEqual(args('PCSG00611','auto-layout')[-2:],['--hook','--auto-layout'])
        self.assertEqual(args('PCSG00829','hook-overlay')[-2:],['--hook','--hook-overlay'])
        self.assertEqual(font_panel.settings_mode('hook-overlay'),'universal')
        self.assertEqual(font_panel.qr_database_setting('PCSG00619','menu').name,'PCSG00619.source.txt')
        self.assertEqual(font_panel.qr_database_setting('PCSG00619','subtitles').name,'PCSG00619.db.txt')
        self.assertEqual(args('PCSG00611','universal')[-1],'--screen')
        self.assertEqual(Path(args('PCSG01183','subtitles')[-1]).name,'subtitle_mode.py')
        self.assertEqual(Path(args('PCSG00614','subtitles')[-2]).name,'qr_subtitles.py')
