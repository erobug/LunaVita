"""Isolated Memories Off IF test. All generated data is private to local/."""
import argparse
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import sys

from launch_qr import ROOT, UX, check, check_app, check_portable, portable_lock, qr
import vita_library

TITLE = 'PCSG01183'
EXE = ROOT/'bin/Vita3K-MPK.exe'
HOME = ROOT/'mpk'/TITLE
GAME = UX/'app'/TITLE
DB = HOME/'captured.sqlite'


def provision(exe=EXE):
    check_portable(TITLE, exe)
    license_dir = UX/'license'/TITLE
    if GAME.is_dir() and license_dir.is_dir() and any(p.is_file() for p in license_dir.iterdir()):
        check_app(GAME, TITLE)
        import mages
        for name, expected in (('script.mpk', mages.SCRIPT), ('system.mpk', mages.SYSTEM)):
            check(qr.digest(GAME/name) == expected, f'Unsupported portable revision: {name}')
        return
    check(not vita_library.PACKAGED, '所选游戏库缺少本作或许可，请先在原版 Vita3K 中确认。')
    regular = Path(os.environ['APPDATA'])/'Vita3K/Vita3K/ux0'
    check(not (regular/'patch'/TITLE).exists(), 'Separate update detected')
    source = regular/'app'/TITLE
    check_app(source, TITLE)
    with tempfile.TemporaryDirectory(dir=UX, prefix='mpk-stage-') as tmp:
        for kind in ('app', 'license'):
            dest = UX/kind/TITLE
            if dest.exists():
                continue
            src = regular/kind/TITLE
            check(src.is_dir() and any(src.iterdir()), f'Missing local {kind}')
            check(not any(p.resolve() != p.absolute() for p in src.rglob('*')), 'Redirected source')
            stage = Path(tmp)/kind
            shutil.copytree(src, stage)
            if kind == 'app':
                check_app(stage, TITLE)
            stage.rename(dest)
    check_app(GAME, TITLE)
    for name in ('script.mpk', 'system.mpk', 'eboot.bin'):
        check(qr.digest(GAME/name) == qr.digest(source/name), f'Portable copy mismatch: {name}')


def start(session, ocr):
    env = dict(os.environ, LUNAVITA_MPK=str(session))
    for key in ('VITA3K_QR_SESSION', 'LUNAVITA_MENU', 'LUNAVITA_TRACE', 'LUNAVITA_OCR'):
        env.pop(key, None)
    if ocr:
        import capture
        trace = tempfile.NamedTemporaryFile(dir=HOME, prefix='capture-', suffix='.tsv', delete=False)
        trace.close()
        env.update(LUNAVITA_OCR='full', LUNAVITA_TRACE=trace.name)
        print('Local trace:', trace.name, flush=True)
    with subprocess.Popen([EXE, '--frontend', 'sdl', '-r', TITLE], cwd=EXE.parent, env=env) as child:
        if not ocr:
            return child.wait()
        lookup = capture.Lookup(capture.translations(DB) if DB.exists() else {})
        def show(event):
            print(f'[{event.api}] {event.text}', flush=True)
            if hit := lookup.get(event.text):
                print('  →', hit, flush=True)
        streams = capture.Streams(show)
        rc = capture.follow(Path(trace.name), child, streams)
        print(streams.stats, streams.apis)
        if session.parent.name == 'original':
            import mages
            mages.import_trace(DB, Path(trace.name))
        return rc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original', action='store_true')
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--ocr', action='store_true')
    parser.add_argument('--extract', action='store_true', help='Build the source database only')
    args = parser.parse_args()
    with portable_lock():
        provision()
        HOME.mkdir(parents=True, exist_ok=True)
        if args.extract or (args.original and args.ocr):
            import mages
            mages.extract_game(GAME, DB)
            if args.extract:
                return 0
        session = HOME/('original' if args.original else 'translated')/TITLE
        session.mkdir(parents=True, exist_ok=True)
        if args.original:
            shutil.copyfile(GAME/'script.mpk', session/'script.mpk')
            check(not (session/'system.mpk').exists(), 'Unexpected original font overlay')
        else:
            import mages
            mages.prepare(GAME, session, DB)
        print(TITLE, session, flush=True)
        return 0 if args.prepare else start(session, args.ocr)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
        sys.exit(f'MPK test failed: {exc}')
