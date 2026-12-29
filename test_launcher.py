"""Windows launcher smoke tests. All resources and application data are synthetic."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import launch_qr as app


class LauncherTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.title = next(iter(app.GAMES))
        self.root = base/'lab'
        self.ux = self.root/'bin/portable/fs/ux0'
        self.real = base/'regular/Vita3K/Vita3K/ux0'
        self.source = self.real/'app'/self.title
        self.target = self.ux/'app'/self.title
        _, key = app.GAMES[self.title]
        self.session = self.root/'sessions'/self.title/key
        data = self.root/'originals'/self.title
        license_dir = self.real/'license'/self.title
        for p in (data, license_dir, self.source/'sce_sys', self.source/'DATA',
                  self.ux/'app', self.ux/'license', self.session):
            p.mkdir(parents=True)
        (self.source/'eboot.bin').write_bytes(b'test')
        (self.source/'sce_sys/param.sfo').write_bytes(self.title.encode())
        (license_dir/'dummy').write_bytes(b'test')
        for name in app.ORIGINALS:
            (self.source/'DATA'/name).write_bytes(b'patched')
            (data/name).write_bytes(b'original')
        (self.source/'DATA/OTHER.QPI').write_bytes(b'other')
        for name in (*app.qr.FILES, 'scenes.bin'):
            (self.session/name).write_bytes(b'session')
        hashes = lambda folder: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
        info = dict(inputs=dict(title=self.title, source=hashes(data)), files=hashes(self.session))
        (self.session/'session.json').write_text(json.dumps(info), encoding='utf8')
        for context in (patch.multiple(app, ROOT=self.root, UX=self.ux),
                        patch.dict(os.environ, APPDATA=str(base/'regular'))):
            context.start()
            self.addCleanup(context.stop)

    def test_check_copy_and_reuse(self):
        app.provision(self.title, True)
        self.assertFalse(self.target.exists())
        self.assertEqual(app.provision(self.title, False), self.session)
        self.assertEqual((self.target/'DATA/OTHER.QPI').read_bytes(), b'other')
        for name in app.ORIGINALS:
            self.assertEqual((self.target/'DATA'/name).read_bytes(), b'original')
            self.assertEqual((self.source/'DATA'/name).read_bytes(), b'patched')
        self.assertTrue((self.ux/'license'/self.title/'dummy').exists())
        self.assertFalse((self.ux/'user').exists())
        with patch.object(app.shutil, 'copytree', side_effect=AssertionError):
            app.provision(self.title, False)
        (self.target/'DATA/KS.QPI').write_bytes(b'conflict')
        with self.assertRaises(ValueError):
            app.provision(self.title, False)
        self.assertEqual((self.target/'DATA/KS.QPI').read_bytes(), b'conflict')

    def test_failed_copy_does_not_publish(self):
        with patch.object(app.shutil, 'copy2', side_effect=OSError('copy failed')):
            with self.assertRaises(OSError):
                app.provision(self.title, False)
        self.assertFalse(self.target.exists())
        self.assertFalse(any(self.ux.glob('qr-stage-*')))

    def test_auto_provisions_from_regular_without_title_profile(self):
        title = 'PCSG99998'
        source = self.real/'app'/title
        (source/'sce_sys').mkdir(parents=True)
        (source/'sce_sys/param.sfo').write_bytes(title.encode())
        (source/'eboot.bin').write_bytes(b'test')
        (source/'DATA').mkdir()
        (self.real/'license'/title).mkdir()
        (self.real/'license'/title/'dummy').write_bytes(b'test')
        for name in app.ORIGINALS:
            (source/'DATA'/name).write_bytes(b'original')
        meta_path = self.session/'session.json'
        meta = json.loads(meta_path.read_text(encoding='utf8'))
        meta['inputs']['title'] = title
        meta['profile'] = 'auto'
        meta_path.write_text(json.dumps(meta), encoding='utf8')
        app.provision(title, False, inferred=self.session)
        self.assertEqual((self.ux/'app'/title/'DATA/KS.QPI').read_bytes(), b'original')
        self.assertFalse((self.root/'originals'/title).exists())
        with self.assertRaisesRegex(ValueError, 'Session title mismatch'):
            app.provision(self.title, False, inferred=self.session)

    def test_unknown_profile_needs_opt_in_and_is_offline(self):
        from argparse import Namespace
        folder = self.root/'PCSG99998'
        folder.mkdir()
        args = Namespace(psv=folder, title='PCSG99998', auto_profile=False)
        with self.assertRaisesRegex(ValueError, 'Unknown title'):
            app.qr.prepare(args)
        args.auto_profile = True
        args.endpoint = 'http://127.0.0.1:12345/api/translate'
        with self.assertRaisesRegex(ValueError, 'offline databases only'):
            app.qr.prepare(args)
        args.title = 'PCSG99997'
        with self.assertRaisesRegex(ValueError, 'mismatched Title ID'):
            app.qr.prepare(args)

    def test_lock_refuses_second_instance(self):
        with (self.root/'qr-launch.lock').open('a+b') as held:
            app.msvcrt.locking(held.fileno(), app.msvcrt.LK_NBLCK, 1)
            with patch.object(app.sys, 'argv', ['test', self.title]), self.assertRaisesRegex(RuntimeError, 'Close'):
                app.main()


if __name__ == '__main__':
    unittest.main()
