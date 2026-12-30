"""Run a VitaPilot route on the isolated LunaVita Universal test build."""
import argparse
from datetime import datetime
import hashlib
import json
import multiprocessing
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from launch_qr import ROOT, PORTABLE, UX, portable_lock
import luna_hook
import luna_registry
import hook_profiles
import universal
import universal_match
import live_translation

PILOT = Path(__file__).resolve().parent.parent / 'VitaPilot'
EXE = ROOT / 'bin/Vita3K-Universal-Pilot.exe'
LOG = PORTABLE / 'vita3k.log'
HOME = ROOT / 'pilot'
PROFILES = ROOT.parent / 'pilot/profiles'
if not (PILOT / 'vitapilot/runner.py').is_file():
    raise SystemExit('Pilot tests require the sibling VitaPilot project')
sys.path.insert(0, str(PILOT))
from vitapilot import runner, session
from vitapilot.__main__ import route
from vitapilot.capture import WindowCapture
from vitapilot.detect import Tail, distance
from vitapilot.bridge import BUTTONS


def steps_for(args):
    if getattr(args,'tsuki_test',None):
        goal='third' if args.tsuki_test=='chapter' else 'yes'
        if (args.title!=luna_hook.TSUKI or args.to!=goal or not args.hook or args.after is not None
                or args.check_overlay or args.profile or args.check_dialogue):
            raise ValueError(f'Use PCSG00648 --hook --to {goal} --tsuki-test {args.tsuki_test} with the built-in route')
    if args.min_hooks < 0 or (args.min_hooks and not args.hook):
        raise ValueError('--min-hooks requires --hook and a nonnegative count')
    if args.check_dialogue and (args.title != luna_hook.ANGELIQUE or not args.hook
                                or args.to != 'story' or args.inspect or args.after is not None):
        raise ValueError('--check-dialogue requires PCSG00696 --hook --to story without --inspect or --after')
    if args.to == 'open':
        if args.after is not None:
            raise ValueError('Use --settle with --to open')
        return []
    profile = args.profile or HOME / 'profiles' / (args.title + '.json')
    if getattr(args,'tsuki_test',None):
        profile=PROFILES / (args.title+'.json')
    if not args.profile and not profile.is_file():
        profile = PROFILES / (args.title + '.json')
    shared = not args.profile and not profile.is_file()
    if shared:
        profile = PILOT / 'profiles' / (args.title + '.json')
    if not profile.is_file():
        raise ValueError(f'No route for {args.title}. Start with --to open or specify --profile.')
    steps = route(args.title, args.to, profile)
    if not steps:
        raise ValueError('Use --to open or a named VitaPilot checkpoint')
    if args.after is not None:
        # VitaPilot deliberately removes the destination button. Only restore
        # it on explicit request, to sample one additional, unknown screen.
        last = json.loads(profile.read_text(encoding='utf-8-sig'))[len(steps)-1]
        if not last.get('press'):
            raise ValueError('--after needs a destination with a button')
        steps[-1]['press'] = last['press']
    slot = UX / 'user/00/savedata' / args.title / 'sce_sys/sdslot.dat'
    if shared and args.title == luna_hook.ANGELIQUE and not slot.is_file():
        prompt = ROOT.parent / 'pilot/PCSG00696-nosave.json'
        steps = json.loads(prompt.read_text(encoding='utf8')) + steps
    if shared and args.title == 'PCSG00481' and args.to == 'story':
        # The shared profile was recorded with Chinese text in this box.
        story = ROOT.parent / 'pilot/PCSG00481-story.json'
        steps[-1] = json.loads(story.read_text(encoding='utf8'))
    if len({step['name'] for step in steps}) != len(steps):
        raise ValueError('Duplicate route checkpoint')
    for step in steps:
        if ('path' in step and not step['path'].strip()) or not (step.get('path') or step.get('match')):
            raise ValueError(f"Missing route guard for {step['name']}")
        if 'press' in step and step['press'] != 'system' and step['press'] not in BUTTONS:
            raise ValueError(f"Unsupported button for {step['name']}")
    return steps


def references(steps,args):
    checks = {}
    for step in steps:
        name = step['name']
        if 'text_sha256' in step:
            checks[name] = step['text_sha256']
        elif args.use_samples and step.get('dialogue'):
            values = args.reviewed.get(name,set())
            if len(values)!=1:
                raise ValueError(f'{name} 的候选样本缺失或有歧义，请提供原文摘要')
            checks[name] = next(iter(values))
    if not args.hook or not checks or args.to not in checks:
        raise ValueError('--check-hooks requires --hook and a checkpoint with a text reference')
    return checks


def check_text(folder, expected):
    seq, block = luna_hook.decode_event((folder/'frame.bin').read_bytes())
    text = universal_match.normalize(block.text)
    if not text or hashlib.sha256(text.encode('utf8')).hexdigest() != expected:
        raise RuntimeError(f'Hook text differs from the reference at #{seq} ({block.channel})')
    return seq, block.channel


class PilotRun(runner.Run):
    """Check the text at the matched frame, before VitaPilot sends a button."""
    checks = None
    discover = False

    def event(self, action, **info):
        # The route worker and the text watcher append to the same JSONL.
        # Simultaneous appends can overwrite part of a record on Windows.
        if hasattr(self,'event_lock'):
            with self.event_lock:
                return self.record_event(action,**info)
        return self.record_event(action,**info)

    def record_event(self, action, **info):
        if self.discover and action in ('matched', 'snapshot'):
            # Save the stream boundary before the next button can change text.
            try:
                with (self.out/'work/samples.tsv').open('rb') as samples:
                    info['sample_end'] = samples.seek(0, 2)
            except FileNotFoundError:
                raise RuntimeError('No discovery stream. Rebuild with --universal --pilot.') from None
        super().event(action, **info)
        if action == 'matched' and self.checks and info['name'] in self.checks:
            seq, channel = check_text(self.out / 'work', self.checks[info['name']])
            super().event('verified', name=info['name'], seq=seq, channel=channel)
            if hasattr(self,'translated'):
                hit = self.checks[info['name']] in self.translated
                super().event('subtitle' if hit else 'original', name=info['name'], seq=seq)


def timing(lines, seq):
    reply = visible = None
    for line in lines:
        match = re.search(r'Universal: (?:hook|auto) group (\d+) (reply|visible true elapsed|visible false elapsed) (\d+) ms', line)
        if not match:
            continue
        group, action, ms = match.groups()
        if action == 'reply':
            if int(group) == seq:
                reply = int(ms)
        else:
            visible = (int(group), int(ms)) if action == 'visible true elapsed' else False
    if seq == 7:
        return {} if visible is False else None
    if reply is not None and visible and visible[0] == seq:
        return dict(reply_ms=reply, visible_ms=visible[1])


def cover_state(image, rect):
    # PCSG00696 default F8 cover. Require both the fill and text outlines.
    x, y, w, h = rect
    sx, sy = image.width / 960, image.height / 544
    region = image.crop((round((x+2)*sx), round((y+2)*sy),
                         round((x+w-2)*sx), round((y+h-2)*sy)))
    colors = region.getcolors(region.width * region.height)
    fill = sum(n for n, rgb in colors if rgb == (246, 235, 240))
    ink = sum(region.convert('L').histogram()[:125])
    return fill > region.width * region.height * .4, ink > 30


def measured_rect(lines,seq):
    for line in reversed(lines):
        hit=re.search(rf'Universal: auto group {seq} rect (\d+) (\d+) (\d+) (\d+) blocks',line)
        if hit:
            x,y,w,h=map(int,hit.groups())
            if 0<w<=960-x and 0<h<=544-y:
                return x,y,w,h


def audit_auto(folder):
    """Inspect the actual render path, independently of route screen anchors."""
    _,line=luna_hook.decode_event((folder/'work/frame.bin').read_bytes())
    if not line.automatic or line.rect!=(0,0,960,544):
        raise ValueError('Auto layout was not active. Rebuild the Pilot executable.')
    log=(folder/'vita3k.log').read_text(encoding='utf8',errors='replace')
    if re.search(r'Universal: hook group \d+ visible true',log):
        raise ValueError('Unexpected cover or manual layout')
    whole={int(i) for i in re.findall(r'glyph group (\d+) hidden \d+ letters \d+ complete true',log)}
    lines=[s for s in log.splitlines() if 'Universal: auto group' in s and ' rect ' in s]
    measured={i:measured_rect(lines,i) for i in sorted(whole)}
    if not measured or not all(measured.values()):
        raise ValueError('No complete automatically positioned text or missing bounds')
    return measured


def check_dialogue(run, timeout):
    work = run.out / 'work'
    log = Tail(LOG)
    lines = []
    with WindowCapture(run.hwnd) as cap:
        for seq in range(1, 8):
            deadline = min(run.t0 + timeout, time.monotonic() + 15)
            while time.monotonic() < deadline:
                time.sleep(.08)
                lines.extend(s for s in log.read() if 'Universal:' in s)
                try:
                    current, block = luna_hook.decode_event((work/'frame.bin').read_bytes())
                    if current < seq:
                        continue
                    if current != seq or not block.text or block.channel != ('text2' if seq == 7 else 'text1'):
                        raise RuntimeError(f'Unexpected Hook event #{current} {block.channel}')
                    stats = timing(lines, seq)
                    if stats is None:
                        continue
                    if seq < 7:
                        reply = (work/'reply.txt').read_text(encoding='ascii').split()
                        if int(reply[0]) != seq or reply[2] != '2':
                            continue
                except (FileNotFoundError, PermissionError):
                    continue
                # Let text finish printing before advancing the dialogue.
                time.sleep(1.45 if seq < 7 else .45)
                frame = cap.grab()
                frame.save(run.out / f'dialogue-{seq}.png')
                rect=measured_rect(lines,seq) if run.auto_layout and seq<7 else block.rect
                if not rect or run.auto_layout!=block.automatic:
                    raise RuntimeError('Missing or mismatched layout event')
                fill, ink = cover_state(frame, rect)
                if seq < 7 and run.hide:
                    lines.extend(log.read())
                    if not any(f'Universal: glyph group {seq} ' in s and 'complete true' in s for s in lines):
                        raise RuntimeError(f'No complete transparent group at #{seq}')
                if fill != (seq < 7 and not run.hide) or (seq < 7 and not ink):
                    raise RuntimeError(f'Unexpected cover or subtitle at #{seq}')
                if luna_hook.decode_event((work/'frame.bin').read_bytes())[0] != seq:
                    raise RuntimeError('Dialogue changed during capture')
                run.event('subtitle' if seq < 7 else 'cleared', seq=seq, **stats)
                if seq < 7:
                    run.tap('circle', f'dialogue-{seq}')
                break
            else:
                cap.grab().save(run.out/'stopped.png')
                raise TimeoutError(f'No confirmed subtitle state for #{seq}')


class OverlayCheck:
    def __init__(self,run):
        self.hidden = set() if run.hide else None
        self.run = run
        self.tail = Tail(LOG)
        self.visible = None
        self.rects={}

    def __call__(self,image,step):
        for line in self.tail.read():
            if self.hidden is not None:
                glyph = re.search(r'Universal: glyph group (\d+) hidden \d+ letters \d+ complete true',line)
                if glyph:
                    self.hidden.add(int(glyph[1]))
            match = re.search(r'Universal: (?:hook|auto) group (\d+) visible (true|false)',line)
            if match:
                self.visible = int(match[1]) if match[2]=='true' else None
            if self.visible and self.run.auto_layout and (rect:=measured_rect([line],self.visible)):
                self.rects[self.visible]=rect
        return overlay_distance(image,step,self.run.out/'work',self.run.translated,
                                self.run.rgb,self.visible,self.hidden,self.rects if self.run.auto_layout else None)


def overlay_distance(image,step,work,expected,rgb,visible,hidden=None,rects=None):
    """For translated checkpoints require the current text, reply and visible pixels.
    On an untranslated checkpoint the *original* visual anchor still has to match.
    """
    digest = step.get('text_sha256')
    if not digest:
        return distance(image,step)
    try:
        seq,block = luna_hook.decode_event((work/'frame.bin').read_bytes())
        if hashlib.sha256(universal_match.normalize(block.text).encode()).hexdigest()!=digest:
            return 255
        if digest not in expected:
            # A sampled solid panel can be exactly the cover color, even
            # when uncovered. Require an original frame and no active layer.
            return distance(image,step) if visible is None else 255
        if visible!=seq:
            return 255
        if rects is not None and (not block.automatic or seq not in rects):
            return 255
        x,y,w,h = block.rect if rects is None else rects[seq]
        sx,sy = image.width/960,image.height/544
        region = image.crop((round((x+2)*sx),round((y+2)*sy),round((x+w-2)*sx),round((y+h-2)*sy)))
        colors = dict((col,n) for n,col in region.convert('RGB').getcolors(region.width*region.height))
        covered = colors.get(rgb,0)>.6*region.width*region.height
        # Captions can finish before the game's typewriter. A premature
        # confirm would only finish printing, leaving the same page open.
        if time.time()-(work/'frame.bin').stat().st_mtime < 1.6:
            return 255
        reply = list(map(int,(work/'reply.txt').read_text(encoding='ascii').split()))
        body = expected[digest]
        payload = [2,*block.rect,0,len(body),*map(ord,body)]
        if hidden is not None:
            if seq not in hidden:
                return 255
            payload.extend(universal_match.auto_pattern(block.text) if block.automatic else universal_match.glyph_pattern(block.text))
        body_fields=reply[2:2+len(payload)] if block.automatic else reply[2:]
        if ((hidden is None and not covered) or not reply or reply[0]!=seq or body_fields!=payload
                or sum(region.convert('L').histogram()[:85])<30
                or sum(region.convert('L').histogram()[231:])<30):
            return 255
        return 0
    except (FileNotFoundError,PermissionError):
        return 255


def drive(run, steps, args):
    # VitaPilot binds the original portable paths at import time. Override
    # only the worker's module globals; no modification of the sibling app.
    runner.LOG, runner.CONFIG = LOG, PORTABLE / 'config.yml'
    if not steps:
        time.sleep(args.settle)
        with WindowCapture(run.hwnd) as cap:
            cap.grab().save(run.out/'open.png')
        run.event('snapshot')
        return
    with runner.controller(run.pid, run.hwnd, 'bridge') as run.pad:
        # Some games never unload SceAvPlayer. Their profiles already
        # anchor the movie button to the file-open event.
        explicit = any(s.get('path', '').lower().endswith('.mp4') for s in steps)
        if args.check_overlay:
            # This module override is local to the disposable child process.
            runner.distance = OverlayCheck(run)
        run.drive(steps, 'off' if args.no_media or explicit else 'intro', args.timeout)
        if args.tsuki_test:
            import pilot_tsuki
            with WindowCapture(run.hwnd) as cap:
                deadline=run.t0+args.timeout
                if args.tsuki_test=='chapter':
                    pilot_tsuki.chapter(run,cap,deadline)
                else:
                    run.tap('circle','yes')
                    if args.tsuki_test=='skip':
                        pilot_tsuki.skip(run,cap,deadline)
                    elif args.tsuki_test=='skip-chapter':
                        pilot_tsuki.skip_chapter(run,cap,deadline)
                    else:
                        pilot_tsuki.pages(run,cap,deadline,args.tsuki_test=='rapid')
        if args.after is not None:
            time.sleep(args.after)
            with WindowCapture(run.hwnd) as cap:
                cap.grab().save(run.out/'after.png')
            run.event('snapshot')
        if args.check_dialogue:
            check_dialogue(run, args.timeout)


def launch(args):
    if not re.fullmatch('[A-Z]{4}[0-9]{5}', args.title):
        raise ValueError('Invalid title ID')
    if HOME.resolve() != HOME:
        raise ValueError('Redirected test folder')
    steps = steps_for(args)
    out = HOME / 'runs' / (args.title + '-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    if out.resolve() != out:
        raise ValueError('Redirected output path')
    run = PilotRun(out)
    run.event_lock=multiprocessing.get_context('spawn').Lock()
    if args.discover or (args.hook and args.inspect):
        run.discover = args.discover
        (out/'route.json').write_text(json.dumps(steps, indent=2), encoding='utf8')
    folder = out / 'work'
    args.translation_root=out
    settings = ROOT / 'universal' / args.title / 'settings.txt'
    run.auto_layout=args.auto_layout
    if not args.auto_layout and (args.screen or args.hook_overlay) and settings.is_file():
        folder.mkdir()
        shutil.copyfile(settings, folder/'settings.txt')
    env = universal.prepare(args.title, EXE, folder, args)
    if args.check_hooks:
        run.checks = references(steps,args)
    env.update(SDL_WINDOW_ACTIVATE_WHEN_SHOWN='0', SDL_WINDOW_ACTIVATE_WHEN_RAISED='0')
    if args.route_only or args.discover:
        # Calibrate against the original game screen without OCR or overlays.
        for key in ('LUNAVITA_UNIVERSAL', 'LUNAVITA_MENU', 'LUNAVITA_SUBTITLES'):
            env.pop(key, None)
        if args.discover:
            env['LUNAVITA_DISCOVER'] = str(folder)
        reader, inspect = None, True
    else:
        reader, inspect = universal_match.setup_reader(args.title, folder, env, args)
    if args.check_dialogue and (inspect or (args.hook_overlay and not args.hide_glyphs) or 'LUNAVITA_TRIAL' in env):
        raise ValueError('--check-dialogue needs the built-in PCSG00696 rule and a translation database')
    run.hide = args.hide_glyphs
    if args.check_overlay:
        if inspect or not args.hook_overlay or not args.check_hooks:
            raise ValueError('--check-overlay needs --hook-overlay --check-hooks and translations')
        if not all('match' in s for s in steps if s['name'] in run.checks):
            raise ValueError('Overlay verification requires a visual anchor at each text checkpoint')
        targets = set(run.checks.values())
        expected=reader.index
        if args.expect_db:
            # Test oracle only. Never give these rows to the live recognizer.
            expected=universal_match.Index(universal.capture.translations(args.expect_db))
        run.translated = {digest:v for k,v in expected.exact.items()
                          if v and (digest:=hashlib.sha256(k.encode()).hexdigest()) in targets}
        if not run.translated or list(run.checks.values())[-1] in run.translated:
            raise ValueError('Need a translated checkpoint and a final untranslated one')
        run.rgb=None
        if not run.auto_layout:
            lines = (folder/'settings.txt').read_text(encoding='ascii').splitlines()
            fields = lines[1].split() if len(lines)>1 else []
            if len(fields)!=7 or fields[:2]!=['cover-v1','1']:
                raise ValueError('Expected a caption-linked cover')
            run.rgb = tuple(int(fields[2]).to_bytes(3,'big'))
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 4  # SW_SHOWNOACTIVATE
    if LOG.exists():
        LOG.replace(out/'previous.log')
    run.t0 = time.monotonic()
    with (out/'console.txt').open('wb') as console:
        child = subprocess.Popen([EXE, '--frontend', 'sdl', '-r', args.title, '--keep-config',
                                  *luna_registry.program_args(args.title,args)],
                                 cwd=EXE.parent, env=env, startupinfo=info,
                                 stdout=console, stderr=subprocess.STDOUT)
    run.pid = child.pid
    worker = None
    try:
        sfo = (UX/'app'/args.title/'sce_sys/param.sfo').read_bytes()
        version = (luna_hook.version(sfo) or b'unknown').decode('ascii', errors='replace')
        run.event('launch', title=args.title, goal=args.to, pid=child.pid, backend='bridge', version=version)
        run.hwnd = session.window(child)
        worker = multiprocessing.get_context('spawn').Process(target=drive, args=(run,steps,args))
        worker.start()
        def running():
            if time.monotonic() - run.t0 > args.timeout + 5:
                raise TimeoutError('Pilot worker timeout')
            if child.poll() is not None:
                raise RuntimeError('Emulator closed during route')
            return worker.is_alive()
        hooks = {}

        def record(seq, channel, valid, hit):
            if valid:
                hooks[seq] = hit
            run.event('hook', seq=seq, channel=channel, valid=valid, hit=hit)

        if args.route_only or args.discover:
            while running():
                worker.join(.1)
        else:
            universal_match.watch(folder, reader, inspect, running, hook=args.hook,
                                  interactive=False, on_hook=record, overlay=args.hook_overlay, hide=args.hide_glyphs,
                                  paired=bool(env.get('LUNAVITA_PAIRED_PAGES')))
        worker.join()
        if worker.exitcode:
            raise RuntimeError(f'Route stopped ({worker.exitcode}). See {out}')
        if args.hook:
            run.event('lookup', captured=len(hooks), hits=sum(hooks.values()))
            if len(hooks) < args.min_hooks:
                raise RuntimeError(f'Expected at least {args.min_hooks} nonempty Hook events')
        run.event('done', target=args.to)
    except BaseException as error:
        run.event('stopped', reason=str(error))
        raise
    finally:
        if worker and worker.pid and worker.is_alive():
            worker.terminate()
            worker.join()
        try:
            if hasattr(run,'hwnd'):
                session.stop(child,run.hwnd)
            elif child.poll() is None:
                child.terminate()
                child.wait(timeout=10)
            run.event('exit', code=child.returncode)
        finally:
            if LOG.exists():
                shutil.copyfile(LOG,out/'vita3k.log')
            if reader and reader.ocr:
                reader.ocr.close()
    if args.tsuki_test and args.hide_glyphs and not inspect:
        import pilot_tsuki
        try:
            times=pilot_tsuki.audit(out,args.tsuki_test)
            run.event('display_checked',groups=len(times),first_ms=times)
        except ValueError as error:
            run.event('stopped',reason=str(error))
            raise
    if args.auto_layout and (args.tsuki_test or args.check_overlay or args.check_dialogue):
        try:
            run.event('layout_checked',rects=audit_auto(out))
        except ValueError as error:
            run.event('stopped',reason=str(error))
            raise
    if args.save_hook:
        hook_profiles.save(args.trial_profile,run.checks,out)
    if args.discover:
        from discover import report
        report(out, blind=args.blind)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('title', type=str.upper)
    p.add_argument('--profile', type=Path)
    p.add_argument('--to', default='open', help='open captures the startup screen without pressing buttons')
    p.add_argument('--settle', type=float, default=8)
    p.add_argument('--after', type=float, help='also press the destination button and capture after N seconds')
    p.add_argument('--check-dialogue', action='store_true', help='verify six translated lines and clearing on PCSG00696')
    p.add_argument('--check-overlay', action='store_true', help='verify caption pixels and a final untranslated checkpoint')
    p.add_argument('--check-hooks', action='store_true', help='compare normalized Hook text at reference checkpoints')
    p.add_argument('--tsuki-test', choices=['chapter','pages','rapid','skip','skip-chapter'], help='PCSG00648 dialogue or page tests. Native R skip requires skip-all in the test profile')
    p.add_argument('--blind', action='store_true', help='ignore reference text when ranking discovery samples')
    p.add_argument('--min-hooks', type=int, default=0, help='require N nonempty direct text events')
    p.add_argument('--hook-alt', action='store_true', help='PCSG00829 alternate Hook')
    p.add_argument('--no-media', action='store_true', help='disable automatic intro skipping')
    p.add_argument('--timeout', type=int)
    p.add_argument('--inspect', action='store_true')
    source = p.add_mutually_exclusive_group()
    source.add_argument('--discover', action='store_true', help='rank Japanese text sources without known hooks or OCR')
    source.add_argument('--route-only', action='store_true', help='calibrate the route without OCR or subtitles')
    source.add_argument('--hook', action='store_true')
    source.add_argument('--screen', action='store_true')
    p.add_argument('--db', type=Path)
    p.add_argument('--expect-db', type=Path, help='仅供字幕画面核对，不参与实时查库')
    live_translation.options(p)
    p.add_argument('--font', type=Path)
    hook_profiles.options(p,pilot=True)
    args = p.parse_args()
    hook_profiles.validate(args)
    live_translation.Config.from_args(args)
    if args.expect_db and not args.check_overlay:
        p.error('--expect-db requires --check-overlay')
    if args.blind and not (args.discover or args.candidate):
        p.error('--blind requires --discover or --candidate')
    if args.tsuki_test=='chapter' and args.timeout is None:
        args.timeout=900
    if args.tsuki_test=='skip-chapter' and args.timeout is None:
        args.timeout=180
    if args.timeout is None:
        args.timeout = 165 if args.title == luna_hook.FLOWERS else 70
    maximum=1200 if args.tsuki_test=='chapter' else 600
    if (not 0 <= args.settle <= args.timeout or not 1 <= args.timeout <= maximum
            or args.after is not None and not 0 <= args.after <= args.timeout):
        p.error('Check timeout and settle times')
    with portable_lock():
        launch(args)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
