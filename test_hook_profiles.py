"""Local profile promotion, strict codec and overlay checks."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

import hook_layout
import hook_panel as panel
import hook_profiles as profiles
import luna_hook
from translation_panel import TranslationPanel
from test_luna_hook import packet, sfo
import universal_match as match


class Profiles(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(profiles,'ROOT',self.root))
        self.title,self.ver = 'PCSG99999','01.01'
        self.site = dict(guest_pc='0x81000004',register='R2',codec='utf-8',filter='format')
        self.profile = dict(schema=1,title=self.title,version=self.ver,base=0x81000000,
                            size=512,sites=[self.site])
        self.checks = {'a':'one','b':'two','c':'three'}
        self.events = [dict(event='launch',title=self.title,version=self.ver)]
        self.events += [dict(event='verified',name=k,seq=i,channel='trial1/utf-8/format')
                        for i,k in enumerate(self.checks,1)]
        self.events += [dict(event='done'),dict(event='exit',code=0)]
        self.args = SimpleNamespace(candidate=None,builtin=False,hook_alt=False)

    def save(self):
        (self.root/'events.jsonl').write_text('\n'.join(map(json.dumps,self.events)))
        profiles.save(self.profile,self.checks,self.root)

    def test_unknown_version_autoload(self):
        self.save()
        self.assertEqual(profiles.resolve(self.title,sfo(b'01.01'),self.args),
                         '2164260864 512 1 2164260868 2 4')
        with self.assertRaises(ValueError):
            profiles.resolve(self.title,sfo(b'01.00'),self.args)
        self.args.builtin=True
        with self.assertRaises(ValueError):
            profiles.resolve(self.title,sfo(b'01.01'),self.args)

    def test_luna_preset_without_local_file_and_temporary_override(self):
        title='PCSG00611'
        expected=f'2164260864 2008112 1 {0x810B5DEA} 3 0'
        self.assertEqual(profiles.resolve(title,sfo(b'01.00'),self.args),expected)
        src=panel.sources(title,'01.00')[0][0]
        self.assertEqual(src.defaults(),('R3','cp932','plain'))
        self.assertEqual(src.arguments(*src.defaults()),['--builtin'])
        self.args.register='R2'
        self.args.codec='utf-16le'
        self.args.hook_filter='brackets'
        self.assertEqual(profiles.resolve(title,sfo(b'01.00'),self.args),expected[:-3]+'2 8')
        for key,val in [('register','R5'),('hook_filter','kana')]:
            with patch.object(self.args,key,val),self.assertRaises(ValueError):
                profiles.resolve(title,sfo(b'01.00'),self.args)
        self.assertEqual(src.defaults(),('R3','cp932','plain'))
        self.assertFalse(profiles.path(title,'01.00').exists())
        with self.assertRaises(ValueError):
            profiles.resolve(title,sfo(b'01.01'),self.args)

    def test_preferences_are_versioned_and_do_not_promote_a_trial(self):
        self.save()
        saved=profiles.path(self.title,self.ver)
        before=saved.read_bytes()
        source=panel.sources(self.title,self.ver)[0][0]
        cfg=source.settings(('R3','utf-8','plain'))
        file=panel.preference(self.root,self.ver)
        file.write_text(json.dumps(cfg))
        with self.subTest('load saved preference'):
            flags,manual=panel.saved_launch(self.root,self.title,self.ver)
            self.assertEqual(flags,['--manual-hook',manual.key])
            self.assertFalse(manual.confirmed())
            self.assertEqual(manual.wire,'2164260864 512 1 2164260868 3 3')
            preview=panel.preview_args(self.title,source.arguments(*cfg['values']))
            self.assertIn('--inspect',preview)
            self.assertNotIn('--manual-hook',preview)
            self.assertNotIn('--auto-layout',preview)
            self.assertIsNone(panel.restore(self.root,self.title,'01.02'))
            self.assertEqual(before,saved.read_bytes())
            for key,val in [('values',['--endpoint','cp932','plain']),('sites',[]),('source','../bad#1')]:
                file.write_text(json.dumps(dict(cfg,**{key:val})))
                with self.assertRaises(ValueError):
                    panel.saved_launch(self.root,self.title,self.ver)
            file.write_text('{}')
            self.assertEqual(panel.saved_launch(self.root,self.title,self.ver),([],None))

    def test_saved_tuning_needs_confirmation_for_the_effective_settings(self):
        self.save()
        folder=self.root/'auto-layout'/self.title
        folder.mkdir(parents=True)
        source=panel.sources(self.title,self.ver)[0][0]
        def select(*values):
            panel.preference(folder,self.ver).write_text(json.dumps(source.settings(values)))
            return panel.saved_launch(folder,self.title,self.ver)[1]
        manual=select('R3','utf-8','format')
        self.args.manual_hook=manual.key
        def resolve():
            return profiles.resolve(self.title,sfo(b'01.01'),self.args)
        self.assertEqual(resolve(),manual.wire)
        self.assertEqual(self.args.hook_scope,manual.key)
        for mode in ('live','hybrid'):
            self.args.mode=mode
            with self.assertRaisesRegex(ValueError,'确认'):
                resolve()
        manual.confirm()
        for mode in ('live','hybrid','offline'):
            self.args.mode=mode
            self.assertEqual(resolve(),manual.wire)
        self.args.mode='live'
        for values in [('R1','utf-8','format'),('R3','utf-8','plain'),('R3','utf-16le','format')]:
            changed=select(*values)
            self.assertNotEqual(manual.key,changed.key)
            self.assertFalse(changed.confirmed())
            with self.assertRaisesRegex(ValueError,'变更'):
                resolve()
            with patch.object(self.args,'manual_hook','saved'),self.assertRaisesRegex(ValueError,'确认'):
                resolve()
        self.assertIsNone(select(*source.defaults()))
        with self.assertRaises(ValueError):
            resolve()

    def test_native_alternate_has_its_own_confirmation(self):
        title,ver=luna_hook.KENKA,'01.00'
        folder=self.root/'auto-layout'/title
        folder.mkdir(parents=True)
        primary,alt=panel.sources(title,ver)[0]
        self.args.manual_hook='saved'
        for source in (primary,alt):
            panel.preference(folder,ver).write_text(json.dumps(source.settings(('R1','',''))))
            _,manual=panel.saved_launch(folder,title,ver)
            self.assertFalse(manual.confirmed())
            manual.confirm()
            self.args.mode='hybrid'
            self.assertIsNone(profiles.resolve(title,sfo(b'01.00'),self.args))
            self.assertEqual(self.args.register,'R1')
            self.assertEqual(self.args.hook_alt,source==alt)

    def test_confirmation_only_on_online_submit_and_cancel_keeps_panel_open(self):
        self.save()
        source=panel.sources(self.title,self.ver)[0][0]
        cfg=source.settings(('R3','utf-8','plain'))
        panel.preference(self.root,self.ver).write_text(json.dumps(cfg))
        _,manual=panel.saved_launch(self.root,self.title,self.ver)
        settings=dict(endpoint='http://127.0.0.1:12345/api/translate',db='',engine='',timeout='8')
        def submit(mode):
            dialog=SimpleNamespace(file=self.root/'translation.json',win=Mock(),result=None,
                                   mode=Mock(),manual=manual,vars={k:Mock() for k in settings})
            dialog.mode.get.return_value=mode
            for k,v in settings.items():
                dialog.vars[k].get.return_value=v
            TranslationPanel.submit(dialog)
            return dialog
        with patch('translation_panel.messagebox.askyesno',side_effect=[False,True]) as confirm:
            self.assertEqual(submit('offline').result,['--mode','offline'])
            confirm.assert_not_called()
            cancelled=submit('live')
            self.assertIsNone(cancelled.result)
            cancelled.win.destroy.assert_not_called()
            self.assertFalse(manual.confirmed())
            self.assertEqual(submit('hybrid').result[:2],['--mode','hybrid'])
            self.assertTrue(manual.confirmed())
            self.assertEqual(submit('live').result[:2],['--mode','live'])
            self.assertEqual(confirm.call_count,2)

    def test_temporary_tuning_is_offline_and_not_a_candidate_reference(self):
        import argparse
        p=argparse.ArgumentParser()
        profiles.options(p,pilot=True)
        p.set_defaults(hook=True,hook_alt=False,mode='offline',inspect=True,check_hooks=True)
        args=p.parse_args(['--register','R1','--from-run','test','--candidate','1'])
        profiles.validate(args)
        for field,value in [('save_hook',True),('use_samples',True),('mode','live'),('saved_hook',True),
                            ('hook',False),('manual_hook','saved')]:
            with patch.object(args,field,value),self.assertRaises(ValueError):
                profiles.validate(args)
        args=p.parse_args(['--manual-hook'])
        args.inspect=False
        args.mode='live'
        profiles.validate(args)

    def test_builtin_bypasses_corrupt_file(self):
        path = profiles.path(luna_hook.KENKA,'01.00')
        path.parent.mkdir()
        path.write_text('invalid')
        with self.assertRaises(ValueError):
            profiles.resolve(luna_hook.KENKA,sfo(b'01.00'),self.args)
        self.args.builtin=True
        self.assertIsNone(profiles.resolve(luna_hook.KENKA,sfo(b'01.00'),self.args))

    def test_failed_or_stale_trial_never_overwrites(self):
        self.save()
        path = profiles.path(self.title,self.ver)
        before = path.read_bytes()
        self.site['register']='R3'
        for i,field,value in [(-1,'code',1),(2,'seq',1),(1,'channel','kenka'),(2,'name','a')]:
            with patch.dict(self.events[i],{field:value}),self.assertRaises(ValueError):
                self.save()
        with patch.dict(self.checks,{'a':'two'}),self.assertRaises(ValueError):
            self.save()
        self.profile['sites'].append(dict(self.site,guest_pc='0x81000020'))
        with self.assertRaises(ValueError):
            self.save()
        self.assertEqual(before,path.read_bytes())

    def test_only_observed_sites(self):
        name = self.title+'-20261230-012345-123456'
        folder = self.root/'pilot/runs'/name
        (folder/'work').mkdir(parents=True)
        path = folder/'work/samples.tsv'
        path.write_bytes(b'LV1\t2164260864\t512\n2164260868\t2\t0\t'+
                         '夏の空'.encode().hex().encode()+b'\n')
        events=[self.events[0],dict(event='matched',name='first',sample_end=path.stat().st_size),
                *self.events[-2:]]
        (folder/'events.jsonl').write_text('\n'.join(map(json.dumps,events)))
        (folder/'route.json').write_text('[{"name":"first","dialogue":true}]')
        (folder/'candidates.json').write_text('garbage')
        reviewed = {}
        result = profiles.trial(self.title,self.ver,name,'1',reviewed=reviewed)
        source=panel.candidates(self.title,self.ver,name)[0]
        self.assertEqual(source.arguments(*source.defaults()),['--from-run',name,'--candidate','1','--blind'])
        self.assertNotIn('夏',str(source.settings(source.defaults())))
        saved=self.root/'auto-layout'/self.title
        saved.mkdir(parents=True)
        panel.preference(saved,self.ver).write_text(json.dumps(source.settings(source.defaults())))
        _,manual=panel.saved_launch(saved,self.title,self.ver)
        self.assertEqual(manual.wire,profiles.encode(result,self.title,self.ver))
        self.assertNotIn('夏',manual.description)
        manual.confirm()
        self.args.manual_hook=manual.key
        self.args.mode='live'
        self.assertEqual(profiles.resolve(self.title,sfo(b'01.01'),self.args),manual.wire)
        self.assertEqual(len(reviewed['first']),1)
        self.assertEqual(result['sites'],[dict(self.site,filter='plain')])
        self.assertNotIn('夏',str(result))
        for ver,source,number in [('01.00',name,'1'),(self.ver,name,'3'),(self.ver,'../'+name,'1')]:
            with self.assertRaises(ValueError):
                profiles.trial(self.title,ver,source,number)

    def test_profile_bounds(self):
        for site in [dict(register='R4'),dict(filter='kana'),dict(codec='utf7'),
                     dict(guest_pc='0x81000200'),dict(guest_pc='0x81000003')]:
            with patch.dict(self.site,site),self.assertRaises(ValueError):
                profiles.encode(self.profile,self.title,self.ver)
        with self.assertRaises(ValueError):
            profiles.encode(self.profile,self.title,'01.00')
        self.profile['sites'] *= 2
        with self.assertRaises(ValueError):
            profiles.encode(self.profile,self.title,self.ver)

    def test_live_filters_match_discovery(self):
        for slot in (1,2):
            for i,(codec,label,channel) in enumerate(luna_hook.TRIAL):
                text = r'青ｿﾞﾗ\n[wait,3]風'
                _,block = luna_hook.decode_event(packet(text.encode(codec),slot*16+i))
                self.assertEqual(block.text,luna_hook.filter_text(text,channel))
                self.assertEqual(block.channel,f'trial{slot}/{codec}/{label}')
        for bad in (15,25,31,41):
            with self.assertRaises(ValueError):
                luna_hook.decode_event(packet(b'',bad))

    def test_duplicate_captions_get_new_sequence(self):
        reader = match.Recognizer(match.Index({'青空':'蓝天'}),None)
        ticks = iter([1,2,0])
        def running():
            seq=next(ticks)
            if seq:
                path=self.root/'frame.bin'
                path.write_bytes(packet('青空'.encode(),20,seq))
                import os
                os.utime(path,(seq,seq))
            return bool(seq)
        callback=Mock()
        match.watch(self.root,reader,False,running,hook=True,interactive=False,
                    on_hook=callback,overlay=True)
        self.assertEqual(callback.call_count,1)
        self.assertTrue((self.root/'reply.txt').read_text().startswith('2 2 2 '))

    def test_layout_uses_changing_lower_text_only(self):
        first = Image.new('RGB',(960,544),'#989898')
        second = first.copy()
        second.paste('black',(188,439,305,460))
        anchor = (.19,.8,.7,.98)
        self.assertIsNone(hook_layout.estimate([(first,anchor)]*2))
        self.assertIsNone(hook_layout.estimate([(first,anchor),(second,(.14,.15,.6,.2))]))
        rgb,x,y,w,h = hook_layout.estimate([(first,anchor),(second,anchor)])
        self.assertEqual(rgb,0x989898)
        self.assertTrue(x<=188 and y<=439 and 305<x+w<880 and 460<y+h<=544)
        path=self.root/'settings.txt'
        path.write_text('custom')
        hook_layout.initialize(self.root,luna_hook.KENKA,'01.00')
        self.assertEqual(path.read_text(),'custom')
