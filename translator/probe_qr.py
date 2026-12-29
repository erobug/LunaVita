"""Offline format and runtime probe. No installed title, profile or translation database needed."""
import argparse
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

from engine import ce_akb, ce_native, qpk_codec
from runtime.plan import FILES, check, write_plan

ROOT = Path(__file__).resolve().parents[1]
TEST_ID = 'LVTEST000'  # only for the native replay container, never a launchable session
MIB = 1024 * 1024


def archive(folder, name):
    idx = (folder/(name+'.QPI')).read_bytes()
    data = (folder/(name+'.QPK')).read_bytes()
    check(idx[:4] == b'QPI\0' and data[:4] == b'QPK\0', 'Unknown container')
    count = struct.unpack_from('<I', idx, 4)[0] + 1
    check(count <= 65536 and len(idx) == 20+8*count, 'Invalid QPI length')
    # Bound decompression before passing new archives to the existing strict codec.
    total = 0
    for offset, flags in struct.iter_unpack('<II', idx[20:]):
        if flags == 0 or flags & 0x80000000:
            continue
        size = flags & 0x3fffffff
        total += size
        check(size <= 32*MIB and total <= 160*MIB, 'Probe size limit exceeded')
        if flags & 0x40000000:
            packed, declared = struct.unpack_from('<II', data, offset+4)
            check(declared == size and offset+12+packed <= len(data), 'Invalid CZL size')
            stream = zlib.decompressobj()
            raw = stream.decompress(data[offset+12:offset+12+packed], size+1)
            check(stream.eof and len(raw) == size, 'Invalid CZL stream')
    live = [e for e in qpk_codec.parse(idx, data) if e['live']]
    check(live, 'Empty resource')
    return idx, data, live


def inspect_fonts(folder):
    _, _, fonts = archive(folder, 'GOF')
    sizes = []
    for e in fonts:
        b = e['raw']
        h = struct.unpack_from('<16I', b)
        check(b[:4] == b'GOF\0' and h[6] == len(b) and h[7] == 64 and h[8] > 0
              and 64+24*h[8] <= h[10] <= h[12] < h[13] <= h[14] <= len(b)
              and h[12]+4*h[11] <= h[13], 'Incompatible GOF layout')
        sizes.append(h[4])
    return sizes


def probe(source, replay=None):
    check(__debug__, 'Run without Python optimization')
    source = Path(source).resolve(strict=True)
    data = source/'DATA' if (source/'DATA').is_dir() else source
    with tempfile.TemporaryDirectory(prefix='lv-qr-') as temp:
        work = Path(temp)
        base = work/'input'
        base.mkdir()
        for name in FILES:
            path = data/name
            check(path.is_file(), 'Missing '+name)
            check(path.stat().st_size <= (MIB if name.endswith('I') else 128*MIB), 'Input too large')
            shutil.copyfile(path, base/name)
        sizes = inspect_fonts(base)
        idx, blob, live = archive(base, 'KS')
        akb, *scripts = live
        names = ce_akb.read_akb(akb['raw'])['files']
        check(len(names) == len(scripts), 'Script count mismatch')
        edits, changes, messages = {}, {}, 0
        # One synthetic variable-length prefix per eligible script. Keep tags untouched.
        marker = '【試験】'.encode('cp932')
        for ordinal, e in enumerate(scripts):
            text = e['raw'].decode('cp932')
            matches = list(ce_akb.MSG_RE.finditer(text))
            messages += len(matches)
            for m in matches:
                if not m[2].strip() or ';' in text[text.rfind('\n', 0, m.start())+1:m.start()]:
                    continue
                prefix = text[:m.start(2)].encode('cp932')
                if not e['raw'].startswith(prefix):
                    continue
                pos = len(prefix)
                edits[e['index']] = [(pos, pos, marker)]
                changes[ordinal] = prefix + marker + e['raw'][pos:]
                break
        check(changes, 'No eligible CP932 messages')
        result = dict(format='QPI/AKB/GOF', scripts=len(scripts), message_tags=messages,
                      font_sizes=sizes, test_scenes=len(edits), native_replay=False)
        if not replay:
            return result
        rebuilt, _ = ce_akb.rebuild(akb['raw'], changes, [e['raw'] for e in scripts],
                                    list(range(len(scripts))), nc=ce_native.StandardCp932())
        replacements = {scripts[i]['index']: b for i, b in changes.items()}
        replacements[akb['index']] = rebuilt
        new_idx, new_blob, _ = qpk_codec.build(idx, blob, replacements)
        ref, session = work/'reference', work/'session'
        ref.mkdir()
        session.mkdir()
        (ref/'KS.QPI').write_bytes(new_idx)
        (ref/'KS.QPK').write_bytes(new_blob)
        for name in FILES[2:]:
            shutil.copyfile(base/name, ref/name)
        stats = write_plan(base, ref, session, TEST_ID, edits)
        check(stats['longer'] == len(changes), 'Not all test scenes were prepared')
        run = subprocess.run([Path(replay).resolve(strict=True), 'session', 'input', TEST_ID],
                             cwd=work, capture_output=True, timeout=120, check=True)
        result['native_replay'] = run.stdout.decode('ascii').strip()
        check(f'composed={len(changes)} ' in result['native_replay']
              and 'split_reads=OK' in result['native_replay'], 'Unexpected replay result')
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', help='Game directory or DATA directory')
    parser.add_argument('--inspect-only', action='store_true')
    parser.add_argument('--replay', type=Path, default=ROOT/'build/qr_replay.exe')
    args = parser.parse_args()
    try:
        folder = args.folder
        if folder is None:
            folder = Path(input('请拖入日版游戏目录或 DATA 文件夹，按回车开始检测\n').strip().strip('"'))
        print(json.dumps(probe(folder, None if args.inspect_only else args.replay), indent=2))
        return 0
    except (AssertionError, ValueError, OSError, struct.error, zlib.error, subprocess.SubprocessError) as exc:
        # Avoid dumping any source fragments from the parsers.
        reason = str(exc) if type(exc) is ValueError or isinstance(exc, FileNotFoundError) else type(exc).__name__
        print('QR probe failed:', reason, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
