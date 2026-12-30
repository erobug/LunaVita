"""Use synthetic Windows VitaFS trees. Never touch an installed game or real save."""
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import font_panel
import launch_mpk
import launch_qr
import vita_library as lib


def make_sfo(title):
    keys=b'TITLE_ID\0STITLE\0'
    value=(title+'\0').encode()
    name='测试标题\0'.encode()
    return (b'\0PSF'+struct.pack('<IIII',257,52,52+len(keys),2)+
            struct.pack('<HHIII',0,516,len(value),len(value),0)+
            struct.pack('<HHIII',9,516,len(name),len(name),len(value))+keys+value+name)


class LibraryTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name).resolve()
        self.enterContext(patch.dict(os.environ,APPDATA=str(base)))
        os.environ.pop('LUNAVITA_LIBRARY',None)
        self.root=lib.default_root()
        self.local=base/'launcher/local'
        self.config=self.local/'bin/config.yml'
        self.stock=base/'原版 Vita3K'
        self.stock.mkdir()
        self.game=self.root/'ux0/app/PCSG00611'
        for folder in (self.local/'bin',self.game/'sce_sys',self.root/'ux0/user/03',self.root/'vs0/data'):
            folder.mkdir(parents=True)
        (self.game/'eboot.bin').touch()
        (self.game/'sce_sys/param.sfo').write_bytes(make_sfo(self.game.name))
        (self.root/'ux0/user/03/user.xml').write_text('<user id="03"/>')
        self.selection=lib.Library(self.root,'03')

    def test_default_custom_and_portable_detection(self):
        self.assertEqual(lib.locate(self.root/'ux0')[0],self.root)
        config=self.stock/'config.yml'
        config.write_text('user-id: 03\npref-path: '+json.dumps(str(self.root)),encoding='utf8')
        self.assertEqual(lib.locate(self.stock),(self.root,'03'))
        portable=self.stock/'portable/fs'
        portable.parent.mkdir()
        self.assertEqual(lib.locate(self.stock)[0],portable)
        (portable/'ux0').mkdir(parents=True)
        (portable.parent/'config.yml').write_text('user-id: 07\npref-path: ignored')
        for folder in (self.stock,portable.parent,portable,portable/'ux0'):
            self.assertEqual(lib.locate(folder),(portable,'07'))

    def test_read_only_discovery_and_user(self):
        stock=self.root/'config.yml'
        stock.write_text('user-id: 03\n')
        self.selection.saves.mkdir()
        save=self.selection.saves/'test'
        save.write_bytes(b'save')
        before={p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.selection.save(self.local)
        self.assertEqual(lib.selected(self.local),self.selection)
        self.selection.check(self.local)
        self.assertEqual(lib.installed(self.root),{'PCSG00611':'测试标题'})
        self.assertEqual(lib.users(self.root),['03'])
        self.assertEqual(before,{p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        self.assertFalse((self.local/'bin/portable').exists())

    def test_invalid_game_or_missing_firmware(self):
        for raw in (b'',make_sfo('PCSG00000'),make_sfo(self.game.name)[:33]):
            (self.game/'sce_sys/param.sfo').write_bytes(raw)
            self.assertFalse(lib.installed(self.root))
        (self.root/'vs0/data').rmdir()
        with self.assertRaisesRegex(ValueError,'固件'):
            self.selection.save(self.local)
        self.assertFalse(self.config.exists())

    def test_prevent_cross_library_launch(self):
        self.selection.save(self.local)
        good=self.config.read_text(encoding='utf8')
        for text in (good+'user-id: 04\n',good.replace('"03"','"00"'),good.replace('pref-path','missing')):
            self.config.write_text(text,encoding='utf8')
            with self.assertRaises(ValueError):
                self.selection.check(self.local)
        self.config.write_text(good,encoding='utf8')
        with patch.dict(os.environ,LUNAVITA_LIBRARY='old'):
            with self.assertRaisesRegex(ValueError,'切换'):
                self.selection.check(self.local)
        (self.local/'bin/portable').mkdir()
        with self.assertRaisesRegex(ValueError,'portable'):
            self.selection.check(self.local)
        with self.assertRaises(ValueError):
            self.selection.save(self.local)

    def test_release_never_provisions_from_another_library(self):
        with patch.object(lib,'PACKAGED',True), patch.object(launch_qr,'LIBRARY',None):
            with self.assertRaisesRegex(ValueError,'LunaVita.cmd'):
                launch_qr.check_storage()
            with self.assertRaisesRegex(ValueError,'复制'):
                launch_qr.provision('PCSG00481',False)
            with patch.object(launch_mpk,'check_portable'), patch.object(launch_mpk,'UX',self.root/'ux0'), \
                    patch.object(launch_mpk,'GAME',self.root/'ux0/app/PCSG01183'):
                with self.assertRaisesRegex(ValueError,'许可'):
                    launch_mpk.provision()

    def test_modes_only_list_installed_titles(self):
        games={'PCSG00611':'a','PCSG00481':'b','PCSG01183':'c'}
        self.assertEqual(font_panel.games('hook-overlay',games),games)
        self.assertEqual(font_panel.games('menu',games),{'PCSG00481':'b'})
        self.assertEqual(font_panel.games('subtitles',games),{'PCSG00481':'b','PCSG01183':'c'})
