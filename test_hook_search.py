"""Player discovery uses real capture boundaries and the same trusted replay as Pilot."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import unittest
from unittest.mock import patch

import discover
import font_panel
import hook_panel
import hook_profiles
import hook_search


class Search(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(hook_profiles,'ROOT',self.root))
        self.title='PCSG99999'
        self.ver='01.00'
        self.run=self.title+'-20260101-010000-123456'
        self.folder=self.root/'pilot/runs'/self.run
        (self.folder/'work').mkdir(parents=True)
        self.w=hook_search.Windows(self.folder)
        self.path=self.w.path
        self.header=b'LV1\t2164260864\t512\n'
        self.path.write_bytes(self.header)

    def add(self,text,pc=2164260868):
        with self.path.open('ab') as out:
            out.write(f'{pc}\t1\t0\t{text.encode().hex()}\n'.encode())

    def finish(self):
        self.w.finish(self.title,self.ver,0)
        return discover.analyze(self.folder,blind=True)[0]

    def test_complete_records_only(self):
        self.path.write_bytes(self.header+b'2164260868\t1')
        self.assertEqual(hook_search.boundary(self.path),(len(self.header),False))
        self.assertEqual(self.finish()['candidates'],[])

    def test_ignore_duplicate_ticks_and_single_mark(self):
        self.add('こんにちは。')
        self.w.tick(True)
        self.w.tick(True)
        self.add('こんばんは。')
        result=self.finish()
        self.assertEqual(result['checkpoints'],['part1','part2'])
        self.assertEqual(result['candidates'][0]['distinct'],2)

    def test_manual_stops_exclude_later_menu(self):
        for text in ['今日はいい天気だね。','海に行こうか。']:
            self.add(text)
            self.w.tick(True)
        self.add('終了確認')
        result=self.finish()
        self.assertEqual(result['checkpoints'],['page1','page2'])
        self.assertNotIn('終了確認',str(result))

    def test_limit_and_recent_windows(self):
        for i in range(35):
            self.add(f'おはようございます{i}')
            self.w.tick()
        with self.path.open('ab') as out:
            out.write(b'LIMIT\n')
        result=self.finish()
        self.assertTrue(result['limited'] and self.w.limited)
        self.assertEqual(len(result['checkpoints']),32)
        self.assertNotIn('おはようございます0',str(result['candidates']))

    def test_failed_launch_and_missing_stream(self):
        with self.assertRaises(RuntimeError):
            self.w.finish(self.title,self.ver,1)
        self.path.unlink()
        with self.assertRaises(ValueError):
            self.finish()
        self.assertFalse((self.folder/'events.jsonl').exists())

    def test_player_ranking_and_filtered_identity(self):
        for i in range(7):
            self.add('操作'+str(i))
            if i<2:
                self.add(['一緒に遊びましょう。','まだ時間はありますか？'][i],2164260872)
            self.w.tick()
        self.finish()
        sources=hook_panel.candidates(self.title,self.ver,self.run)
        self.assertIn('遊び',sources[0].sample)
        chosen=next(s for s in sources if '操作' in s.sample)
        self.assertNotEqual(chosen.key,self.run+'#1')
        pref=hook_panel.preference(self.root,self.ver)
        pref.write_text(json.dumps(chosen.settings(chosen.defaults())))
        self.assertEqual(hook_panel.restore(self.root,self.title,self.ver)[0],chosen)
        with self.assertRaises(ValueError):
            hook_panel.candidates(self.title,'01.01',self.run)
        self.assertFalse((self.root/'hooks').exists())

    def test_search_is_opt_in_and_isolated(self):
        with patch.dict(os.environ,{'LUNAVITA_HOOK':'x','LUNAVITA_SCREEN':'1',
                                   'LUNAVITA_TRIAL':'old','VITA3K_QR_SESSION':'q','PATH':'p'},clear=True):
            env=hook_search.environment(self.folder)
            self.assertEqual(env,{'LUNAVITA_DISCOVER':str(self.folder),'PATH':'p'})
            self.assertNotIn('LUNAVITA_DISCOVER',os.environ)

    def test_launcher_order_and_mode_flags(self):
        self.assertEqual(list(font_panel.MODES),
            ['universal','hook-overlay','auto-layout','subtitles','menu'])
        self.assertIn('--screen',font_panel.launch_args(self.title,'universal'))
        for mode in font_panel.HOOK_MODES:
            self.assertIn('--hook',font_panel.launch_args(self.title,mode))
