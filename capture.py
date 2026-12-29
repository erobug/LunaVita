"""Launch a portable game in opt-in capture mode or analyze a saved trace offline."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import time

from text_core import Streams

LOCAL = Path(__file__).resolve().parent/'local'
TITLE = re.compile('[A-Z]{4}[0-9]{5}')
PUNCT = str.maketrans('！？：；，（）', '!?:;,()')


class Lookup:
    def __init__(self, mapping):
        self.exact = mapping
        self.normalized = {}
        for source, translation in mapping.items():
            if not isinstance(source, str):
                continue
            key = source.translate(PUNCT)
            if self.normalized.setdefault(key, translation) != translation:
                self.normalized[key] = None  # Ambiguous. Never guess which variant was intended.

    def get(self, source):
        return self.exact.get(source) or self.normalized.get(source.translate(PUNCT))


def translations(path):
    if not path:
        return {}
    mapping = {}
    uri = path.resolve(strict=True).as_uri()+'?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as db:
        for source, value in db.execute('SELECT source, machineTrans FROM artificialtrans ORDER BY id'):
            try:
                row = json.loads(value)
            except (ValueError, TypeError):
                continue
            if isinstance(row, dict) and isinstance(row.get('rengong'), str) and row['rengong'].strip():
                mapping.setdefault(source, row['rengong'])
    return mapping


def follow(trace, child, streams):
    # Read only complete records. If the process exits, do one final drain.
    with trace.open('rb') as src:
        pending = b''
        last = time.monotonic()
        while True:
            done = child.poll() is not None
            chunk = src.read(65536)
            if chunk:
                lines = (pending+chunk).split(b'\n')
                pending = lines.pop()
                for line in lines:
                    streams.feed(line.decode('ascii', 'replace'))
                last = time.monotonic()
            elif done:
                if pending:
                    streams.stats['incomplete'] += 1
                streams.flush()
                return child.returncode
            else:
                streams.flush(streams.now + (time.monotonic()-last)*1000)
                time.sleep(.05)


def select_title(title):
    from launch_qr import UX
    if not title:
        titles = sorted(p.name for p in (UX/'app').iterdir()
                        if TITLE.fullmatch(p.name) and (p/'eboot.bin').is_file())
        if not titles:
            raise ValueError('No games in portable environment')
        for i, name in enumerate(titles, 1):
            print(i, name)
        index = int(input('请选择便携环境里的游戏编号，回车开始离线取词测试\n'))
        if index not in range(1, len(titles)+1):
            raise ValueError('Invalid selection')
        title = titles[index-1]
    if not TITLE.fullmatch(title):
        raise ValueError('Invalid title ID')
    return title


def live(title, streams, ocr):
    from launch_qr import UX, check_app, check_portable, portable_lock
    exe = LOCAL/'bin/Vita3K-Capture.exe'
    with portable_lock():
        check_portable(title, exe)
        check_app(UX/'app'/title, title)
        folder = LOCAL/'traces'
        folder.mkdir(exist_ok=True)
        if folder.resolve() != folder:
            raise ValueError('Redirected trace folder')
        with tempfile.NamedTemporaryFile(dir=folder, prefix=title+'-', suffix='.tsv', delete=False) as f:
            trace = Path(f.name)
        print('本次仅取词，未加载汉化会话。原始记录只保存在本机，请勿公开。', trace, flush=True)
        env = dict(os.environ, LUNAVITA_TRACE=str(trace))
        env.pop('VITA3K_QR_SESSION', None)
        env.pop('LUNAVITA_OCR', None)
        if ocr:
            env['LUNAVITA_OCR'] = ocr
            print('已启用本机日语 OCR，区域', ocr, flush=True)
        with subprocess.Popen([exe, '--frontend', 'sdl', '-r', title], cwd=exe.parent, env=env) as child:
            return follow(trace, child, streams)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--title', help='Installed portable title, independent of QR profiles')
    mode.add_argument('--replay', type=Path, help='Read a trace without starting Vita3K')
    parser.add_argument('--ocr', choices=('dialogue', 'full'), help='Use local Japanese OCR on the game frame')
    parser.add_argument('--db', type=Path, help='Optional read-only artificialtrans database')
    parser.add_argument('--stats-only', action='store_true', help='Do not print text')
    args = parser.parse_args()
    if not args.replay:
        args.title = select_title(args.title)
        config = LOCAL/(args.title+'.db.txt')
        if args.title == 'PCSG00614' and not config.exists():
            config = LOCAL/'alice-db.txt'
        if args.db is None and config.is_file():
            args.db = Path(config.read_text(encoding='utf-8-sig').strip())
    lookup = Lookup(translations(args.db))
    if not args.replay:
        print('已加载离线译文', len(lookup.exact), '条', flush=True)

    def show(event):
        hit = lookup.get(event.text)
        if hit:
            streams.stats['translated'] += 1
        if not args.stats_only:
            if args.replay:
                print(json.dumps(dict(**vars(event), translation=hit), ensure_ascii=False), flush=True)
            else:
                print(f'[{event.api}] {event.text}', flush=True)
                if hit:
                    print('  →', ''.join(c for c in hit if c.isprintable()), flush=True)

    streams = Streams(show)
    code = 0
    if args.replay:
        with args.replay.open(encoding='ascii', errors='replace') as src:
            for line in src:
                streams.feed(line)
        streams.flush()
    else:
        code = live(args.title, streams, args.ocr)
    print(json.dumps(dict(stats=streams.stats, apis=streams.apis)))
    if not streams.stats['candidates']:
        print('没有检测到候选句。此游戏可能未经过这些系统接口，或只产生了短字符串。')
    return code


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        print('Capture failed:', exc, file=sys.stderr)
        sys.exit(1)
