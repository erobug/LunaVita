"""Prepare and run an immutable QuinRose translation session with Vita3K."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import qr_psv_patcher as qr
from runtime.plan import FILES, check, write_plan
from runtime.luna_fill import fill_missing


def digest(path):
    return qr.sha256(path)


def fingerprints(folder):
    return {n: digest(folder / n) for n in FILES}


def prepare(args):
    check(__debug__, 'QR verification needs normal Python, without -O')
    root = args.psv.resolve(strict=True)
    data = root / 'DATA' if (root / 'DATA').is_dir() else root
    detected = qr.detect_title_id(root)
    title = args.title or detected
    profiles = qr.load_builtin_profiles()
    check(title and qr.TITLE_RE.fullmatch(title) and (not detected or detected == title), 'Invalid or mismatched Title ID')
    profile = profiles.get(title)
    if profile is None:
        check(args.auto_profile, 'Unknown title. Use --auto-profile to probe QuinRose resources first.')
        check(not args.endpoint, 'Automatic profiles support offline databases only')
        profile = {'_name': 'auto'}
    cache = args.cache.resolve()
    check(not cache.is_relative_to(data), 'Keep session cache outside the original DATA directory')
    cache.mkdir(parents=True, exist_ok=True)
    seed = args.pretrans.resolve(strict=True)
    kwargs = dict(engine=args.engine, namespace=title+'-zh', normalize_punct=bool(profile.get('normalize_punct')))
    # Never touch the seed DB. Reuse cached translations even with the service offline.
    local = fill_missing([], seed, cache/'luna', **kwargs)
    if args.endpoint:
        from runtime.missing import collect
        sources = collect(data, local.db_path, profile, args.scene)
        local = fill_missing(sources, seed, cache/'luna', endpoint=args.endpoint,
                             limit=args.limit, timeout=args.timeout, **kwargs)
        print('Luna', local.stats, flush=True)
    inputs = fingerprints(data)
    for n in ('CSV.QPI','CSV.QPK'):
        if (data / n).exists():
            inputs[n] = digest(data / n)
    files = [Path(__file__).resolve(), qr.HERE/'qr_psv_patcher.py', *qr.ENGINE.glob('*.py'),
             *(qr.HERE/'profiles').glob('*.json'),
             *(p for p in (qr.HERE/'runtime').glob('*.py') if not p.name.startswith('test_'))]
    info = dict(title=title, source=inputs, db=digest(local.db_path),
                code={str(p.relative_to(qr.HERE)): digest(p) for p in files},
                font=digest(args.font) if args.font else 'auto')
    key = hashlib.sha256(json.dumps(info, sort_keys=True).encode()).hexdigest()[:24]
    session = cache / title / key
    session.parent.mkdir(parents=True, exist_ok=True)
    if session.exists():
        meta = verify(session)
        check(meta['inputs'] == info, 'Mismatched cache')
        print('Reusing verified session:', session, flush=True)
        return session
    if profile['_name'] == 'auto':
        from probe_qr import probe
        print('QR format probe:', probe(data), flush=True)
    with tempfile.TemporaryDirectory(dir=session.parent) as tmp:
        work = Path(tmp)
        reference = work / 'reference'
        dest = work / 'session'
        dest.mkdir()
        args_qr = ['--psv', str(data), '--profile', profile['_name'], '--title-id', title,
                   '--out', str(reference), '--pretrans', str(local.db_path)]
        if args.font:
            args_qr.extend(['--font', str(args.font.resolve())])
        edits = {}
        check(qr.main(args_qr, scene_writer=edits.__setitem__) == 0, 'QR build failed')
        manifest = json.loads((reference/'patch-manifest.json').read_text(encoding='utf8'))
        check(manifest['mapping']['matched'] > 0, 'No translated messages')
        check(json.loads((reference/'reports/verify-report.json').read_text(encoding='utf8'))['checks_passed'],
              'QR verification failed')
        stats = write_plan(data, reference/'DATA', dest, title, edits)
        check(fingerprints(data) == {n: inputs[n] for n in FILES} and digest(local.db_path)==info['db'],
              'Inputs changed during build')
        meta = dict(inputs=info, runtime=stats, mapping=manifest['mapping'], transport=manifest['transport'],
                    layout_failures=manifest['layout_failures'], profile=profile['_name'],
                    files={n: digest(dest/n) for n in (*FILES,'scenes.bin')})
        (dest/'session.json').write_text(json.dumps(meta, ensure_ascii=False,indent=2),encoding='utf8')
        verify(dest)
        dest.rename(session)
    print('Prepared:', session, stats, flush=True)
    return session


def verify(session):
    meta = json.loads((session/'session.json').read_text(encoding='utf8'))
    for name in (*FILES, 'scenes.bin'):
        check(digest(session/name) == meta['files'][name], f'Damaged session file: {name}')
    return meta


def launch(session, exe):
    meta = verify(session)
    title = meta['inputs']['title']
    check(qr.TITLE_RE.fullmatch(title) and (title in qr.load_builtin_profiles() or meta.get('profile') == 'auto'),
          'Invalid Title ID')
    exe = exe.resolve(strict=True)
    env = dict(os.environ, VITA3K_QR_SESSION=str(session.resolve()))
    return subprocess.call([str(exe), '--frontend','sdl','-r',title], cwd=exe.parent, env=env)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    for action in ('prepare','run','launch'):
        cmd = sub.add_parser(action)
        if action=='launch':
            cmd.add_argument('--session', type=Path, required=True)
        else:
            cmd.add_argument('--psv', type=Path, required=True)
            cmd.add_argument('--title')
            cmd.add_argument('--auto-profile', action='store_true', help='Allow offline inference for a new QR title')
            cmd.add_argument('--pretrans', type=Path, required=True)
            cmd.add_argument('--cache', type=Path, required=True)
            cmd.add_argument('--font', type=Path)
            cmd.add_argument('--endpoint', help='Explicit opt-in to a local Luna service. The selected engine may send text online.')
            cmd.add_argument('--engine', help='Fallback machineTrans key and Luna translator ID')
            cmd.add_argument('--scene', action='append', default=[], help='Limit new Luna requests to an AKB script or QPI index')
            cmd.add_argument('--limit', type=int, default=32)
            cmd.add_argument('--timeout', type=float, default=5)
        if action!='prepare':
            cmd.add_argument('--exe', type=Path, required=True)
    args = p.parse_args()
    session = args.session if args.command=='launch' else prepare(args)
    return launch(session,args.exe) if args.command!='prepare' else 0


if __name__ == '__main__':
    sys.exit(main())
