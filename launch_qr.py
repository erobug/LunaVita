"""QR launchers. Release builds use the selected library, including its saves."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import font_menu
import vita_library

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT / 'local'
PATCHER = PROJECT / 'translator'
sys.path.insert(0, str(PATCHER))
import qr_runtime as qr
from qr_psv_patcher import TITLE_RE, load_builtin_profiles
from runtime.plan import check

EXE = ROOT / 'bin/Vita3K-Luna.exe'
PORTABLE = EXE.parent / 'portable'
LIBRARY = vita_library.selected() if vita_library.PACKAGED else None
UX = (LIBRARY.root if LIBRARY else PORTABLE/'fs')/'ux0'
ALICE = 'PCSG00614'
GAMES = {
    'PCSG00481': ('CrimsonEmpire', 'a4d2d5b62b49042e401feaf3'),
    'PCSG00526': ('PeterPan', '91555a2aceb344613d0b1d90'),
    'PCSG00561': ('12ji', '3a593817e6b5600b31d9af33'),
    'PCSG00580': ('MahouTsukai', '484eedcc8c14af69e4ba6256'),
}
ORIGINALS = (*qr.FILES, 'CSV.QPI', 'CSV.QPK')


def check_storage():
    if vita_library.PACKAGED:
        check(LIBRARY is not None and LIBRARY == vita_library.selected(),
              '请用 LunaVita.cmd 选择并确认游戏库。')
        LIBRARY.check(ROOT)
        return
    config = (PORTABLE / 'config.yml').read_text(encoding='utf-8-sig')
    prefs = [line.split(':', 1)[1].strip().strip('"\'') for line in config.splitlines()
             if line.startswith('pref-path:')]
    check(len(prefs) == 1 and Path(prefs[0]).resolve() == UX.parent,
          f'请检查 portable/config.yml 中的 pref-path，应指向 {UX.parent.as_posix()}')


def check_portable(title, exe=EXE):
    check(exe.is_file(), f'Missing {exe}')
    check_storage()
    for path in (UX, UX/'user', UX/'app', UX/'license', UX/'app'/title, UX/'license'/title):
        check(path.resolve() == path, f'Redirected portable path: {path}')
    check(not (UX/'patch'/title).exists(), '发现独立更新目录，暂不支持此版本。请保留原文件。')
    if LIBRARY:
        check_app(UX/'app'/title, title)


def check_app(app, title):
    check((app/'eboot.bin').is_file() and title.encode() in (app/'sce_sys/param.sfo').read_bytes(),
          f'Missing or mismatched game: {app}')


def check_originals(data, hashes):
    check(set(hashes) == set(ORIGINALS), 'Unexpected session resource list')
    for name in ORIGINALS:
        check(qr.digest(data/name) == hashes[name], f'Original resource mismatch: {data/name}')


def provision(title, check_only, inferred=None):
    check(not vita_library.PACKAGED, '共享库不执行游戏或许可复制。')
    if inferred is None:
        game, key = GAMES[title]
        session = ROOT/'sessions'/title/key
        check(title in load_builtin_profiles(), 'Unknown built-in title')
    else:
        game, session = title, inferred
    meta = qr.verify(session)
    inputs = meta['inputs']
    check(inputs['title'] == title and (inferred is None or meta['profile'] == 'auto'), 'Session title mismatch')
    app, license_dir = UX/'app'/title, UX/'license'/title
    regular = Path(os.environ['APPDATA'])/'Vita3K/Vita3K/ux0'
    source = app if app.exists() else regular/'app'/title
    license_source = license_dir if license_dir.exists() else regular/'license'/title
    data = source/'DATA' if app.exists() or inferred is not None else ROOT/'originals'/title
    check_app(source, title)
    check_originals(data, inputs['source'])
    check(license_source.is_dir() and any(p.is_file() for p in license_source.iterdir()),
          f'{title}: missing local license')
    if not app.exists():
        size = sum(p.stat().st_size for p in source.rglob('*') if p.is_file())
        print(f'{game}: first run needs about {size/1e9:.2f} GB on {UX.drive}', flush=True)
        check(shutil.disk_usage(UX).free > size + 128*1024**2, 'Insufficient disk space')
    if check_only or (app.exists() and license_dir.exists()):
        return session

    # Publish only complete directories. Windows rename refuses existing destinations.
    with TemporaryDirectory(dir=UX, prefix='qr-stage-') as tmp:
        stage = Path(tmp)
        if not app.exists():
            print(f'{game}: preparing portable copy, please wait...', flush=True)
            def copy_file(src, dst):
                path = Path(src)
                if path.parent == source/'DATA' and path.name.upper() in ORIGINALS:
                    path = data/path.name
                return shutil.copy2(path, dst)
            shutil.copytree(source, stage/'game', copy_function=copy_file)
            check_app(stage/'game', title)
            check_originals(stage/'game/DATA', inputs['source'])
        if not license_dir.exists():
            shutil.copytree(license_source, stage/'license')
            (stage/'license').rename(license_dir)
        if (stage/'game').exists():
            (stage/'game').rename(app)
    return session


def prepare_font_session(args, source, db, selected):
    if selected.path:
        print(f'正文字体 · {selected.label}   首次生成字库需等待约 1–2 分钟。', flush=True)
    return qr.prepare(argparse.Namespace(psv=source, title=args.title, cache=ROOT/'sessions',
        pretrans=db, auto_profile=args.auto, engine=args.engine if args.auto else None,
        endpoint=None, font=selected.path))


def start_session(args, session, items, active):
    meta = qr.verify(session)
    check(meta['inputs']['title'] == args.title, 'Unexpected session title')
    check(meta['inputs']['font'] == (qr.digest(active.path) if active.path else 'auto'),
          'Font changed during preparation')
    folder = ROOT/'menu'/args.title
    font_menu.render(folder, args.title, items, active)
    print(args.title, 'verified', session.name, '·', active.label, flush=True)
    if args.prepare:
        return 0
    print('按 F8 打开 LunaVita 字体菜单，保存后下次启动生效。', flush=True)
    env = dict(os.environ, VITA3K_QR_SESSION=str(session.resolve()), LUNAVITA_MENU=str(folder))
    env.update(font_menu.panel_env(args.title,'menu'))
    return subprocess.call([str(EXE), '--frontend', 'sdl', '-r', args.title], cwd=EXE.parent, env=env)


def auto_game(args, items, active):
    """Infer an unprofiled QR title in the selected library or the developer sandbox."""
    title = args.title
    check(title not in load_builtin_profiles(), 'Use a built-in launcher for this game')
    regular = Path(os.environ['APPDATA'])/'Vita3K/Vita3K/ux0'
    app = UX/'app'/title
    source = app if LIBRARY or app.exists() else regular/'app'/title
    check_app(source, title)
    check(app.exists() or not (regular/'patch'/title).exists(), 'Separate update detected. Check the applicable DATA version first.')
    db = args.pretrans or Path((ROOT/(title+'.source.txt')).read_text(encoding='utf-8-sig').strip())
    check(db.is_file(), 'Missing translation database')
    if args.check:
        from probe_qr import probe
        print(title, probe(source))
        folders = [UX/'license'/title] if LIBRARY else [UX/'license'/title, regular/'license'/title]
        check(any(p.is_file() for folder in folders
                  if folder.is_dir() for p in folder.iterdir()), 'Missing local license')
        return 0
    session = prepare_font_session(args, source, db, active)
    if not LIBRARY:
        provision(title, False, inferred=session)
    return start_session(args, session, items, active)


def run(args):
    title = args.title
    check(TITLE_RE.fullmatch(title), 'Invalid Title ID')
    check_portable(title)
    items = font_menu.catalogue(ROOT/'menu'/title)
    active = font_menu.preference(ROOT/'menu'/title, items)
    if args.auto:
        return auto_game(args, items, active)
    check(title in GAMES or title == ALICE, 'Unknown title. Use --auto for a new QR game.')
    app = UX/'app'/title
    # New installations have no developer snapshot. Build from the player's own inputs.
    legacy = not LIBRARY and title in GAMES and (ROOT/'sessions'/title/GAMES[title][1]/'session.json').is_file()
    if not legacy or args.pretrans:
        check_app(app, title)
        setting = ROOT/('alice-db.txt' if title == ALICE else title+'.db.txt')
        override = os.getenv('LUNAVITA_ALICE_DB') if title == ALICE else None
        db = args.pretrans or Path(override or setting.read_text(encoding='utf-8-sig').strip())
        check(db.is_file(), f'{title}: missing translation database')
        if args.check:
            print(title, 'game and database OK')
            return 0
        session = prepare_font_session(args, app, db, active)
        return start_session(args, session, items, active)

    session = provision(title, args.check)
    if args.check:
        print(title, 'verified', session.name, '·', active.label, flush=True)
        return 0
    if active.path:
        snapshot = Path((ROOT/(title+'.db.txt')).read_text(encoding='utf-8-sig').strip())
        check(qr.digest(snapshot) == qr.verify(session)['inputs']['db'], 'Translation snapshot changed')
        session = prepare_font_session(args, UX/'app'/title, snapshot, active)
    return start_session(args, session, items, active)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('title')
    parser.add_argument('--auto', action='store_true', help='Infer an offline profile for a Japanese installation')
    parser.add_argument('--pretrans', type=Path, help='SQLite path for the installed game')
    parser.add_argument('--engine', help='Offline machineTrans field for --auto')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='Read-only preflight')
    mode.add_argument('--prepare', action='store_true', help='Prepare without opening Vita3K')
    args = parser.parse_args()
    if args.check:
        return run(args)
    with portable_lock():
        return run(args)


def portable_lock():
    return vita_library.launch_lock(ROOT)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        print('QR test failed:', error, file=sys.stderr)
        sys.exit(1)
