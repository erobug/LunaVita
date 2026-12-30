"""Offline checks for LunaTranslator's pinned Vita3K registration set."""
import json
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import hook_panel
import hook_profiles
import luna_hook
import luna_registry as registry
import luna_glyphs
from test_luna_hook import packet,sfo


class Catalogue(unittest.TestCase):
    def test_collection_entry(self):
        title='PCSG00921'
        args=SimpleNamespace(app_version='01.00')
        self.assertEqual(registry.program_args(title,args),[])
        for address,program in [(0x80129BE0,'Geten_Vita_Release.self'),
                                (0x8014C56C,'GetenPK_Vita_Release.self')]:
            args.catalog_site=next(s for s in registry.entries(title,'01.00') if s.pc==address)
            self.assertEqual(registry.program_args(title,args),['--self',program])
            self.assertEqual(registry.program_args('PCSG00611',args),[])
            args.app_version='01.01'
            self.assertEqual(registry.program_args(title,args),[])
            args.app_version='01.00'

    def test_coverage(self):
        sites=list(registry.SITES.values())
        self.assertEqual(len(sites),330)
        self.assertEqual(len({s.key for s in sites}),330)
        self.assertEqual(len({s.title for s in sites}),189)
        for site in sites:
            with self.subTest(site=site.key):
                self.assertTrue(site.available)
                self.assertEqual(registry.select(site.title,site.version or '01.00',site.key),site)
                self.assertEqual(luna_hook.CHANNELS[site.channel],site.key)
                raw='明日は晴れ。'.encode(site.codec)
                data=packet(raw,site.channel)+b'AUTO'+struct.pack('<I',len(raw))+raw
                event=luna_hook.decode_event(data)[1]
                self.assertEqual(event.prior,(event.text,))
                for invalid in (b'',b'\xff',b'\x00'*32):
                    luna_hook.decode_event(packet(invalid,site.channel))

    def test_title_and_version(self):
        self.assertFalse(registry.entries('PCSG01183','01.00'))
        self.assertEqual([s.pc for s in registry.entries('PCSG00367','01.01')],[0x8004d4a0])
        site=registry.entries('PCSG00367','01.00')[0]
        self.assertEqual(site.register,14)
        with self.assertRaises(ValueError):
            registry.select(site.title,'01.01',site.key)
        with self.assertRaises(ValueError):
            registry.select('PCSG00611','01.00',site.key)
        self.assertIn(registry.entries('PCSG00574','01.00')[0].pc,
                      [s.pc for s in registry.entries('PCSG00618','01.00')])
        self.assertEqual([s.register for s in registry.entries('PCSG00611','01.00')],[3,5])

    def test_saved_site_online_confirmation(self):
        title,ver='PCSG00367','01.00'
        root=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(hook_profiles,'ROOT',root))
        folder=root/'auto-layout'/title
        folder.mkdir(parents=True)
        row=hook_panel.sources(title,ver)[0][0]
        site=row.catalog_site
        args=SimpleNamespace(candidate=None,from_run=None,hook_overlay=False,builtin=False,hook_alt=False,hook=True,mode='offline',
                             luna_site=site.key,manual_hook=None)
        hook_profiles.validate(args)
        self.assertIsNone(hook_profiles.resolve(title,sfo(b'01.00'),args))
        self.assertEqual(args.catalog_site,site)
        self.assertEqual(row.arguments(*row.defaults()),['--luna-site',site.key])
        with self.assertRaises(ValueError):
            row.arguments('R1','','')
        pref=hook_panel.preference(folder,ver)
        settings=row.settings(row.defaults())
        pref.write_text(json.dumps(settings))
        flags,manual=hook_panel.saved_launch(folder,title,ver)
        self.assertEqual(flags,['--manual-hook',manual.key])
        self.assertEqual(manual.catalog_site,site)
        args.mode='hybrid'
        with self.assertRaises(ValueError):
            hook_profiles.validate(args)
        args.luna_site=None
        args.manual_hook=manual.key
        with self.assertRaisesRegex(ValueError,'确认'):
            hook_profiles.resolve(title,sfo(b'01.00'),args)
        manual.confirm()
        hook_profiles.resolve(title,sfo(b'01.00'),args)
        self.assertEqual(args.catalog_site,site)
        pref.write_text(json.dumps(dict(settings,source='luna-not-registered')))
        with self.assertRaises(ValueError):
            hook_panel.saved_launch(folder,title,ver)

    def test_text_filters(self):
        def decode(f,text):
            site=next(s for s in registry.SITES.values() if s.cleaner==f and s.reader=='0')
            return registry.decode(site,text.encode(site.codec))
        self.assertEqual(decode('PCSG00766','#Ruby[明日,あした]#n#Color[2]は晴れ。'),'明日は晴れ。')
        self.assertEqual(decode('FPCSG00912','今日は%N晴れ。'),'今日は晴れ。')
        self.assertEqual(decode('FPCSG00839',r'[w]帰る\n\x'),'帰る')
        self.assertEqual(decode('FPCSG00855_2<0>','∫何Δ∨'),'「何。」')
        self.assertEqual(decode('PCSG00780','<水,みず>^です。'),'水です。')

    def test_glyph_names_and_page(self):
        from luna_charsets import TABLES
        for i,(suffix,limit,_) in enumerate(luna_glyphs.GLYPHS):
            table=TABLES['common']+TABLES[suffix]
            self.assertGreaterEqual(len(table),limit)
            data=struct.pack('<24H',2,*([65535]*23))
            page=struct.pack('<8H',0xfff0,77,0xffe6,0xffff,1,0xffff,limit-1,0xfffb)
            self.assertEqual(luna_glyphs.glyphs(f'TGlyphLog_page<{i}>',data+page),
                             '【'+table[2]+'】'+table[1]+'\n'+table[limit-1])
            self.assertEqual(luna_glyphs.glyphs(f'TGlyphLog_char<{i}>',b'\x01\x00'),table[1])
        self.assertEqual(luna_glyphs.glyphs('TGlyphLog_page<0>',b'\x01'),'')

    def test_mages_ruby_and_speaker(self):
        self.assertEqual(luna_glyphs.manimani(b'\x01\x80\x01\x02\x09\x80\x02\x0a\x80\x03\x0b'),'【0】1')
        self.assertEqual(luna_glyphs.manimani(b'\x80'),'')
        self.assertEqual(luna_glyphs.manimani(b'\xaf\xff'),'')
