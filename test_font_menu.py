"""Offline tests for font selection, session binding and renderer integration."""
import argparse
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

import font_menu as menu
import font_panel as panel
import launch_qr as launcher


class FontMenuTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.faces = menu.catalogue()
        self.assertEqual(self.faces[0].key, 'auto')
        self.assertGreater(len(self.faces), 1)
        self.active = self.faces[1]
        self.title = 'PCSG99998'
        self.args = argparse.Namespace(title=self.title, auto=True, engine='seed', prepare=False)

    def test_per_game_and_invalid_choice(self):
        folder = self.root/self.title
        folder.mkdir()
        (folder/'choice').write_text(self.active.key+'\n')
        self.assertEqual(menu.preference(folder, self.faces), self.active)
        self.assertIsNone(menu.preference(self.root/'PCSG99999', self.faces).path)
        (folder/'choice').write_text('../other.ttf')
        self.assertIsNone(menu.preference(folder, self.faces).path)
        (folder/'choice').write_text('auto')
        self.assertIsNone(menu.preference(folder, self.faces).path)

    def test_custom_path_is_external_and_shared_with_f8(self):
        folder = self.root/'字体 测试'/self.title
        with patch.dict(os.environ, {'字体目录': str(self.active.path.parent)}):
            menu.save_choice(folder, menu.CUSTOM, f'"%字体目录%\\{self.active.path.name}"')
        self.assertEqual(menu.custom_path(folder), str(self.active.path))
        items = menu.catalogue(folder)
        chosen = menu.preference(folder, items)
        self.assertEqual(chosen.key, menu.CUSTOM)
        self.assertEqual(chosen.path, self.active.path)
        self.assertNotEqual(chosen.key, self.active.key)
        self.assertEqual(panel.sample(chosen.path, 1).size, (388, 100))
        menu.render(folder, self.title, items, chosen)
        self.assertEqual((folder/'items.txt').read_text().splitlines()[:3], ['custom', 'auto', 'custom'])
        self.assertFalse(any(p.suffix.lower() in menu.EXTENSIONS for p in folder.iterdir()))
        menu.save_choice(folder, 'auto')
        self.assertEqual(menu.custom_path(folder), str(self.active.path))
        self.assertEqual(menu.custom_path(folder.parent/'PCSG99999'), '')
        (folder/'choice').write_text('custom\n')
        self.assertEqual(menu.preference(folder, menu.catalogue(folder)).path, self.active.path)

    def test_invalid_custom_cannot_overwrite_choice_or_path(self):
        folder = self.root/self.title
        menu.save_choice(folder, menu.CUSTOM, self.active.path)
        broken = self.root/self.active.path.name
        broken.write_bytes(b'not a font')
        for value in ('', 'foo.ttf', str(self.root/'不存在.ttf'), str(broken), str(self.root/'file.exe')):
            with self.subTest(value=value), self.assertRaises(ValueError):
                menu.save_choice(folder, menu.CUSTOM, value)
        self.assertEqual(menu.custom_path(folder), str(self.active.path))
        self.assertEqual((folder/'choice').read_text().strip(), menu.CUSTOM)
        menu.write_setting(folder/'custom-font.txt', str(broken))
        items = menu.catalogue(folder)
        self.assertEqual(menu.preference(folder, items).key, 'auto')
        self.assertNotIn(menu.CUSTOM, [f.key for f in items])

    def test_panel_uses_existing_qr_launch_modes(self):
        self.assertEqual(set(panel.GAMES), set(launcher.GAMES) | {launcher.ALICE, 'PCSG00619'})
        for title in panel.GAMES:
            argv = panel.launch_args(title)
            self.assertIn(title, argv)
            self.assertEqual('--auto' in argv, title == 'PCSG00619')
            if title == 'PCSG00619':
                self.assertEqual(argv[-3:], ['--auto', '--engine', 'Flamecho'])

    def test_launcher_reads_custom_slot(self):
        folder = self.root/'menu'/self.title
        menu.save_choice(folder, menu.CUSTOM, self.active.path)
        with (patch.object(launcher,'ROOT',self.root), patch.object(launcher,'check_portable'),
              patch.object(launcher,'auto_game') as start):
            launcher.run(self.args)
        active = start.call_args.args[-1]
        self.assertEqual(active.path, self.active.path)
        self.assertEqual(active.key, menu.CUSTOM)

    def test_assets_follow_the_active_font(self):
        menu.render(self.root, self.title, self.faces, self.active)
        index = (self.root/'items.txt').read_text().splitlines()
        self.assertEqual(index, [self.active.key]+[f.key for f in self.faces])
        for i in range(len(self.faces)):
            with Image.open(self.root/f'{i}.png') as image:
                self.assertEqual(image.size, (960,544))
                self.assertEqual(image.mode, 'RGBA')
        with Image.open(self.root/'0.png') as a, Image.open(self.root/'1.png') as b:
            self.assertNotEqual(a.crop((400,300,850,375)).tobytes(),b.crop((400,300,850,375)).tobytes())
        with patch.object(menu,'menu_image',side_effect=AssertionError):
            menu.render(self.root, self.title, self.faces, self.active)

    def test_preparation_uses_selected_file(self):
        with patch.object(launcher.qr, 'prepare') as prepare:
            launcher.prepare_font_session(self.args, self.root, self.root/'seed.sqlite', self.active)
            opts = prepare.call_args.args[0]
            self.assertEqual(opts.font, self.active.path)
            self.assertEqual(opts.engine, 'seed')
            self.assertIsNone(opts.endpoint)

    def test_no_launch_on_font_mismatch(self):
        with patch.object(launcher.qr, 'verify', return_value={'inputs':dict(title=self.title,font='auto')}):
            with self.assertRaisesRegex(ValueError, 'Font changed'):
                launcher.start_session(self.args, self.root, self.faces, self.active)

    def test_launcher_binds_session_and_menu_in_child(self):
        before = os.environ.get('LUNAVITA_MENU')
        with (patch.object(launcher,'ROOT', self.root), patch.object(menu,'render'),
              patch.object(launcher.qr, 'verify',return_value={'inputs':dict(title=self.title,font='auto')}),
              patch.object(launcher.subprocess,'call',return_value=0) as call):
            launcher.start_session(self.args, self.root, self.faces, self.faces[0])
            env = call.call_args.kwargs['env']
            self.assertEqual(Path(env['LUNAVITA_MENU']), self.root/'menu'/self.title)
            self.assertEqual(Path(env['VITA3K_QR_SESSION']), self.root.resolve())
        self.assertEqual(os.environ.get('LUNAVITA_MENU'),before)


if __name__ == '__main__':
    unittest.main()
