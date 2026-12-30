"""Offline checks for the optional VitaPilot integration."""
import json
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

import luna_hook
import pilot_tsuki
import universal_match

AVAILABLE = (Path(__file__).resolve().parents[1] / 'VitaPilot/vitapilot/runner.py').is_file()
if AVAILABLE:
    import pilot_run as pilot


class WatchTests(unittest.TestCase):
    def test_original_tile_positions(self):
        self.assertEqual(universal_match.glyph_pattern('夏…　…空\n夏空'),[6,0,1,1,3,0,3])
        self.assertEqual(universal_match.glyph_pattern('春'*257),[0])

    def test_paired_indent_and_ruby(self):
        text='　<雪,ゆき>の雪　'
        self.assertEqual(universal_match.glyph_pattern(text,paired=True),[5,0,1,2,1,0])
        self.assertEqual(universal_match.glyph_pattern('　雪の雪　'),[3,0,1,0])

    def test_full_page_and_panel_guards(self):
        im=Image.new('RGB',(960,544))
        self.assertFalse(pilot_tsuki.novel_screen(im))
        im.paste('white',(120,40,200,50))
        self.assertTrue(pilot_tsuki.novel_screen(im))
        self.assertFalse(pilot_tsuki.lower_panel(im))
        im.paste((243,234,154),(0,389,960,392))
        im.paste((205,175,43),(0,540,960,543))
        self.assertTrue(pilot_tsuki.lower_panel(im))

    def test_page_audit_rejects_missing_group_and_solid_fallback(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            events=[]
            lines=[]
            for n in range(1,13):
                events.append(dict(event='hook',seq=n,hit=n<12))
                events.append(dict(event='verified',name=f'page-{n:02d}',seq=n))
                if n<12:
                    count=n if n<=4 else n-4 if n<=9 else n-9
                    lines.extend([f'page group {n} visible {n} blocks {count} elapsed 65 ms',
                                  f'glyph group {n} hidden 6 letters 3 complete true'])
            (folder/'events.jsonl').write_text('\n'.join(map(json.dumps,events)))
            log=folder/'vita3k.log'
            log.write_text('\n'.join(lines))
            self.assertEqual(len(pilot_tsuki.audit(folder,'rapid')),11)
            for altered in [lines[:-1],lines+['hook group 4 visible true'],
                            lines+['page group 9 visible 4 blocks 1 elapsed 3 ms']]:
                log.write_text('\n'.join(altered))
                with self.assertRaises(ValueError):
                    pilot_tsuki.audit(folder,'rapid')

    def test_native_skip_audit_requires_complete_page_and_clear(self):
        records=[]
        for n,seq in [(27,22),(28,23)]:
            records.append(dict(event='hook',seq=seq,hit=n==27))
            records.append(dict(event='verified',name=f'skip-{n}',seq=seq))
        log=('page group 22 visible 22 blocks 5 elapsed 46 ms\n'
             'glyph group 22 hidden 10 letters 5 complete true\n'
             'page group 23 visible 0 blocks 0 elapsed 8 ms')
        self.assertEqual(pilot_tsuki.audit_skip(records,log),{22:46})
        for altered in (log.replace('blocks 5','blocks 1'),log.replace('blocks 0','blocks 2'),
                        log.replace('complete true','complete false')):
            with self.assertRaises(ValueError):
                pilot_tsuki.audit_skip(records,altered)

    def test_automatic_mode_does_not_read_keyboard(self):
        with TemporaryDirectory() as tmp, patch('universal_match.selection') as keyboard:
            universal_match.watch(Path(tmp), None, True, Mock(side_effect=[True,False]), interactive=False)
            keyboard.assert_not_called()

    def test_hook_observer_reports_hit_without_reply(self):
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            data = '花'.encode('utf8')
            (work/'frame.bin').write_bytes(luna_hook.HEADER.pack(
                3, luna_hook.TAG, 224, 415, 494, 100, 4, len(data)) + data)
            record = Mock()
            reader = universal_match.Recognizer(universal_match.Index({'花': '甲'}), None)
            universal_match.watch(work, reader, True, Mock(side_effect=[True, False]),
                                  hook=True, interactive=False, on_hook=record)
            record.assert_called_once_with(3, 'qr', True, True)
            self.assertFalse((work/'reply.txt').exists())


@unittest.skipUnless(AVAILABLE, 'Optional VitaPilot project not installed')
class PilotTests(unittest.TestCase):
    def test_measured_regions_require_current_group_and_bounds(self):
        lines=['Universal: auto group 47 rect 150 42 430 36 blocks 1']
        self.assertIsNone(pilot.measured_rect(lines,48))
        self.assertEqual(pilot.measured_rect(lines,47),(150,42,430,36))
        self.assertIsNone(pilot.measured_rect(['Universal: auto group 47 rect 870 42 430 36 blocks 1'],47))

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.shared = root / 'profiles'
        self.shared.mkdir()
        self.local = root / 'local/profiles'
        self.local.mkdir(parents=True)
        self.enterContext(patch.multiple(pilot, HOME=self.local.parent, PILOT=root, UX=root/'ux0'))
        self.args = SimpleNamespace(title='PCSG00696', to='story', hook=True, inspect=False,
                                    check_dialogue=False, profile=None, after=None, min_hooks=0)
        self.sample = [{'name':'title', 'path':'title.dat', 'press':'start'},
                       {'name':'story', 'path':'story.dat', 'press':'circle'}]
        self.profile = self.shared / 'PCSG00696.json'
        self.profile.write_text(json.dumps(self.sample))

    def test_no_save_prompt_only_for_shared_profile(self):
        steps = pilot.steps_for(self.args)
        self.assertEqual([s.get('press') for s in steps], ['left', 'circle', 'start', None])
        self.assertNotEqual(steps[0]['match'], steps[1]['match'])
        slot = pilot.UX/'user/00/savedata/PCSG00696/sce_sys/sdslot.dat'
        slot.parent.mkdir(parents=True)
        slot.touch()
        self.assertEqual(len(pilot.steps_for(self.args)), 2)

    def test_three_localized_profiles(self):
        self.args.to='third'
        for title in (luna_hook.FLOWERS,luna_hook.TSUKI,luna_hook.KENKA):
            self.args.title=title
            steps=pilot.steps_for(self.args)
            self.assertEqual([s['name'] for s in steps[-3:]], ['story','second','third'])
            self.assertNotIn('press',steps[-1])
            for step in steps[-3:]:
                self.assertRegex(step['text_sha256'],r'^[a-f0-9]{64}$')
                self.assertIn('match',step)

    def test_611_uses_verified_local_hook_and_four_guarded_lines(self):
        import pilot_layout
        self.args.title='PCSG00611'
        self.args.to='fourth'
        self.args.use_samples=False
        steps=pilot.steps_for(self.args)
        self.assertEqual([s.get('press') for s in steps],
                         ['circle','start','circle','circle','circle',None])
        self.assertTrue(all(s.get('path') and s.get('match') for s in steps))
        self.assertEqual(list(pilot.references(steps,self.args)),
                         ['story','second','third','fourth'])
        command=pilot_layout.command('611')
        self.assertNotIn('--builtin',command)
        self.assertIn('--auto-layout',command)
        self.assertIn('--check-overlay',command)
        self.assertNotIn('611',pilot_layout.DEFAULT_CASES)
        for case in pilot_layout.DEFAULT_CASES:
            self.assertIn('--builtin',pilot_layout.command(case))

    def test_reference_rejects_stale_or_wrong_text(self):
        with TemporaryDirectory() as temp:
            work = Path(temp)
            raw = '　雪 空'.encode('cp932')
            (work/'frame.bin').write_bytes(luna_hook.HEADER.pack(
                9,luna_hook.TAG,224,415,494,100,5,len(raw))+raw)
            expected = hashlib.sha256('雪空'.encode()).hexdigest()
            self.assertEqual(pilot.check_text(work,expected),(9,'tsuki'))
            with self.assertRaises(RuntimeError):
                pilot.check_text(work,'0'*64)

    def test_local_route_wins_and_destination_is_passive(self):
        (self.local / self.profile.name).write_text(json.dumps(self.sample))
        self.args.to = 'title'
        self.assertEqual(pilot.steps_for(self.args), [dict(name='title', path='title.dat')])
        self.args.after = 1
        self.assertEqual(pilot.steps_for(self.args), self.sample[:1])

    def test_japanese_story_only_for_shared_route(self):
        self.args.title = 'PCSG00481'
        path = self.shared/'PCSG00481.json'
        path.write_text(json.dumps(self.sample))
        self.assertIn('match', pilot.steps_for(self.args)[-1])
        self.args.profile = path
        self.assertNotIn('match', pilot.steps_for(self.args)[-1])

    def test_open_requires_no_route(self):
        self.args.to = 'open'
        self.args.title = 'PCSG99999'
        self.assertEqual(pilot.steps_for(self.args), [])
        self.args.after = 1
        with self.assertRaises(ValueError):
            pilot.steps_for(self.args)

    def test_reject_unguarded_or_duplicate_steps(self):
        for bad in [dict(name='oops'), dict(name='oops', path=''), self.sample[0],
                    dict(name='oops', path='x', press='invalid')]:
            self.profile.write_text(json.dumps([self.sample[0], bad, self.sample[1]]))
            with self.assertRaises(ValueError):
                pilot.steps_for(self.args)

    def test_dialogue_needs_verified_mode(self):
        self.args.check_dialogue = True
        for key, value in [('title','PCSG00481'), ('to','title'), ('hook',False),
                           ('inspect',True), ('after',1)]:
            with patch.object(self.args, key, value), self.assertRaises(ValueError):
                pilot.steps_for(self.args)

    def test_same_group_visibility_and_clear(self):
        lines = ['Universal: hook group 5 visible true elapsed 112 ms',
                 'Universal: hook group 6 reply 20 ms']
        self.assertIsNone(pilot.timing(lines, 6))
        lines.append('Universal: hook group 6 visible true elapsed 123 ms')
        self.assertEqual(pilot.timing(lines, 6), dict(reply_ms=20, visible_ms=123))
        self.assertIsNone(pilot.timing(lines, 7))
        lines.append('Universal: hook group 6 visible false elapsed 2000 ms')
        self.assertEqual(pilot.timing(lines, 7), {})
        self.assertIsNone(pilot.timing(lines, 6))

    def test_reviewed_references_do_not_override_route(self):
        args=SimpleNamespace(hook=True,to='b',use_samples=True,reviewed={'a':{'x'},'b':{'y'}})
        steps=[dict(name='a',text_sha256='manual'),dict(name='b',dialogue=True)]
        self.assertEqual(pilot.references(steps,args),{'a':'manual','b':'y'})
        for values in (set(),{'x','y'}):
            args.reviewed['b']=values
            with self.assertRaises(ValueError):
                pilot.references(steps,args)

    def test_overlay_requires_current_reply_filled_frame_and_renderer(self):
        import os
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            source='青空'
            digest=hashlib.sha256(source.encode()).hexdigest()
            payload=source.encode()
            (folder/'frame.bin').write_bytes(luna_hook.HEADER.pack(
                2,luna_hook.TAG,180,430,660,110,20,len(payload))+payload)
            os.utime(folder/'frame.bin',(1,1))
            _,line=luna_hook.decode_event((folder/'frame.bin').read_bytes())
            frame=Image.new('RGB',(960,544),'#999999')
            frame.paste('black',(192,438,250,459))
            frame.paste('white',(195,440,248,455))
            def score(visible,translation='蓝天'):
                return pilot.overlay_distance(frame,{'text_sha256':digest},folder,
                                              {digest:translation},(153,153,153),visible)
            self.assertEqual(score(2),255)
            universal_match.respond(folder,2,1,line,'蓝天')
            self.assertEqual(score(2),0)
            self.assertEqual(score(1),255)
            self.assertEqual(score(None),255)
            self.assertEqual(score(2,'下雨'),255)
            def glyph_score(groups):
                return pilot.overlay_distance(frame,{'text_sha256':digest},folder,
                                              {digest:'蓝天'},(153,153,153),2,groups)
            self.assertEqual(glyph_score({2}),255)  # missing glyph pattern
            universal_match.respond(folder,2,2,line,'蓝天',hide=True)
            self.assertEqual(glyph_score({1}),255)
            self.assertEqual(glyph_score({2}),0)
            frame.paste('white',(180,430,840,540))
            self.assertEqual(score(2),255)

    def test_empty_cover_is_not_text(self):
        frame = Image.new('RGB', (960,544), '#f6ebf0')
        rect = (224,415,494,100)
        self.assertEqual(pilot.cover_state(frame, rect), (True,False))
        frame.paste('black', (230,420,245,435))
        self.assertEqual(pilot.cover_state(frame, rect), (True,True))
