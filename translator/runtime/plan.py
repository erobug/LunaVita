"""Write a pinned, read-only Vita3K session. No file in the game is updated."""
from pathlib import Path
import shutil
import struct
import zlib

from engine import qpk_codec

FILES = ('KS.QPI', 'KS.QPK', 'GOF.QPI', 'GOF.QPK')


def check(ok, message):
    if not ok:
        raise ValueError(message)


def crc(blob):
    return zlib.crc32(blob)


def entries(folder):
    return qpk_codec.parse(*(Path(folder, f).read_bytes() for f in FILES[:2]))


def write_plan(source, reference, dest, title, edits):
    """Reserve nonoverlapping CZL slots. At launch they still contain Japanese.

    Only AKB, QPI, fonts and replacements are final. Vita3K uses the original
    decompressed byte offsets to compose each scene on its first actual read.
    """
    check(len(title) == 9 and title.isascii(), 'Invalid title ID')
    orig, built = entries(source), entries(reference)
    check(len(orig) == len(built), 'Entry count changed')
    akb = next(e['index'] for e in orig if e['live'])
    idx = bytearray((reference / 'KS.QPI').read_bytes()[:20])
    packed = bytearray((reference / 'KS.QPK').read_bytes()[:20])
    records = bytearray()
    count = longer = replacements = 0
    for jp, cn in zip(orig, built):
        i, flags = jp['index'], cn['flags']
        check(jp['live'] == cn['live'], 'Changed placeholder')
        if not jp['live']:
            idx.extend(struct.pack('<II', len(packed), flags))
            continue
        packed.extend(bytes(-len(packed) % 2048))
        pos = len(packed)
        idx.extend(struct.pack('<II', pos, flags))
        if i == akb or jp['raw'] == cn['raw']:
            packed.extend(cn['stored'])
            continue
        check((jp['flags'] ^ flags) & 0xc0000000 == 0, 'Entry type changed')
        raw, expected, ops = jp['raw'], cn['raw'], edits[i]
        # miniz's bound is max(128+1.10*n, 128+n+5*(1+n//31744)).
        capacity = max(len(jp['stored']), 256 + 12 * len(expected) // 10)
        records.extend(struct.pack('<6I', i, pos, capacity, len(raw), crc(expected), len(ops)))
        rebuilt = bytearray()
        cursor = 0
        for a, b, insert in ops:
            check(cursor <= a <= b <= len(raw), 'Overlapping edits')
            records.extend(struct.pack('<3I', a, b, len(insert)))
            records.extend(insert)
            rebuilt.extend(raw[cursor:a])
            rebuilt.extend(insert)
            cursor = b
            longer += len(insert) > b-a
        rebuilt.extend(raw[cursor:])
        check(rebuilt == expected, f'Scene {i} differs from QR reference')
        packed.extend(jp['stored'])
        packed.extend(bytes(capacity - len(jp['stored'])))
        replacements += len(ops)
        count += 1
    check(count > 0, 'No translated scenes. Check your database and profile.')
    (dest / 'KS.QPI').write_bytes(idx)
    (dest / 'KS.QPK').write_bytes(packed)
    for name in FILES[2:]:
        shutil.copyfile(reference / name, dest / name)
    checksums = [crc((p / n).read_bytes()) for p in (source, dest) for n in FILES]
    plan = b'QRL1' + title.encode('ascii') + struct.pack('<9I', *checksums, count) + records
    (dest / 'scenes.bin').write_bytes(plan + struct.pack('<I', crc(plan)))
    return dict(scenes=count, replacements=replacements, longer=longer, virtual_bytes=len(packed))
