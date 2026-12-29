"""PCSG01183 MPK v2 / MES v2 proof of concept. No source game assets are bundled."""
from contextlib import closing
from dataclasses import dataclass
import hashlib
import re
import sqlite3
import struct
import zlib

from PIL import Image, ImageDraw, ImageFont
import font_menu

SCRIPT = '4a3cbd1e19d8471950669d0962c393757b8703f02df4dcdd1041e7b327fbc0ca'
SYSTEM = '6545b77bc3efc7b8e2a3d943c3c97338da5cf6b4209d2509abce4ce43497054b'
OPENING = 'mem8_aky01.msb'
STARTUP = '_startup_psv.msb'


def check(cond, message):
    if not cond:
        raise ValueError(message)


@dataclass(frozen=True)
class Member:
    name: str
    index: int
    start: int
    packed: bytes
    size: int
    compressed: bool

    def unpack(self):
        data = zlib.decompress(self.packed) if self.compressed else self.packed
        check(len(data) == self.size, 'Invalid size: '+self.name)
        return data


def archive(data):
    check(data[:8] == b'MPK\0\0\0\2\0', 'Expected MPK v2')
    count, = struct.unpack_from('<I', data, 8)
    end = 64 + 256*count
    check(0 < count <= 4096 and end <= len(data), 'Invalid MPK directory')
    files = {}
    for i in range(count):
        index = 64 + 256*i
        flag, _, start, length, size, raw = struct.unpack_from('<IIQQQ224s', data, index)
        name = raw.split(b'\0', 1)[0].decode('cp932')
        check(name not in files and flag in (0, 1) and end <= start <= len(data)-length
              and size <= 32*1024**2 and (flag or size == length), 'Invalid MPK member: '+name)
        files[name] = Member(name, index, start, data[start:start+length], size, bool(flag))
        end = start+length
    return files


def repack(data, files, changed):
    # Keep every original offset when possible, including the script offsets
    # used in the original read trace. Only relocate members that need room.
    result = bytearray(data[:64+256*len(files)])
    for name, entry in files.items():
        start = max(entry.start, (len(result)+2047) & ~2047)
        result.extend(bytes(start-len(result)))
        payload, size = entry.packed, entry.size
        if name in changed:
            size = len(changed[name])
            payload = zlib.compress(changed[name], 9) if entry.compressed else changed[name]
        struct.pack_into('<QQQ', result, entry.index+8, start, len(payload), size)
        result.extend(payload)
    verified = archive(result)
    for name, old in files.items():
        if name in changed:
            check(verified[name].unpack() == changed[name], 'Repack mismatch: '+name)
        else:
            check(verified[name].packed == old.packed, 'Unexpected edit: '+name)
    return result


def charset():
    # Positions from this title's 64-column font.gxt, not a generic SJIS codec.
    table = {}
    def add(code, text):
        table.update((code+i, ch) for i, ch in enumerate(text))

    add(0x8000, ' 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz')
    add(0x803f, ' /:-;!?\'.@#%~*/\x60()')
    add(0x8080, '０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ、。')
    add(0x80c0, '，．：；？！゛゜‘’“”（）〔〕［］｛｝〈〉《》「」『』【】＜＞')
    add(0x80e2, '・…～ー♪―ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ♥')
    add(0x8113, '―')
    add(0x8186, '仝々')
    add(0x81a5, '☆★○●◎◇◆□■△▲▽▼※〒→←↑↓')
    add(0x81dd, 'あいうえおかがきぎくぐけげこごさざしじすずせぜそぞただちぢつづてでとどなにぬねのはばぱひびぴふぶぷへべぺほぼぽまみむめもやゆよらりるれろわゐゑをん')
    add(0x8226, 'アイウエオカガキギクグケゲコゴサザシジスズセゼソゾタダチヂツヅテデトドナニヌネノハバパヒビピフブプヘベペホボポマミムメモヤユヨラリルレロヮワヰヱヲンヴ')
    jis = ''.join(bytes((x+160, y+160)).decode('euc_jp', 'ignore')
                  for x in range(16, 85) for y in range(1, 95))
    # Several blocks were moved or omitted by the game. Uncertain cells are
    # intentionally left unmapped so they cannot become wrong lookup keys.
    for start, first, last in [(0x8297,'亜','囲'), (0x82c7,'夷','迂'), (0x8300,'渦','壇'),
                                (0x89b0,'倭','椀'), (0x89c0,'弾','論'), (0x8e23,'湾','腕'),
                                (0x8e40,'弌','熙')]:
        add(start, jis[jis.index(first):jis.index(last)+1])
    return table


TABLE = charset()


def messages(data):
    check(data[:8] == b'MES\0\2\0\0\0' and len(data) >= 16, 'Expected MES v2')
    count, base = struct.unpack_from('<II', data, 8)
    check(base == 16+count*12 and base <= len(data), 'Invalid MES directory')
    rows = list(struct.iter_unpack('<III', data[16:base]))
    offsets = [base+row[1] for row in rows]+[len(data)]
    check(offsets[0] == base and all(a < b for a,b in zip(offsets,offsets[1:])), 'Invalid MES offsets')
    return rows, [data[a:b] for a,b in zip(offsets, offsets[1:])]


@dataclass(frozen=True)
class Line:
    prefix: bytes
    source: str
    suffix: bytes


def parse(raw):
    # Preserve speaker IDs, coordinate commands and page/wait flags. Only
    # accept known complete patterns. Ruby is read as its base text in Chinese.
    m = re.match(rb'(?:\x01(?:[\x80-\x9c].)*\x02)?(?:[\x11\x12]..)*', raw, re.S)
    i = start = m.end()
    end = len(raw)-1
    if end < 0 or raw[end] != 255:
        return None
    text = []
    ruby = 0
    while i < end:
        code = raw[i]
        if 0x80 <= code <= 0x9c and i+1 < end:
            char = TABLE.get((code << 8) + raw[i+1])
            if char is None:
                return None
            if ruby != 2:
                text.append(char)
            i += 2
        elif code == (9, 10, 11)[ruby]:
            ruby = (ruby+1) % 3
            i += 1
        elif code in (3, 8) and i+1 == end:
            break
        else:
            return None
    if ruby or not ''.join(text).strip():
        return None
    return Line(raw[:start], ''.join(text), raw[i:])


def extract(files):
    lines = {}
    total = 0
    for name, member in files.items():
        if not name.endswith('.msb') or not (name.startswith('mem8_') or name == STARTUP):
            continue
        rows, records = messages(member.unpack())
        total += len(rows)
        if any(a != b for _, a, b in rows):
            # The two offset columns can represent alternate text streams.
            continue
        for i, raw in enumerate(records):
            line = parse(raw)
            if line:
                lines[name, i] = line
    print(f'MES: {len(lines)}/{total} parsed, {total-len(lines)} skipped')
    return lines


def collect(db_path, lines):
    """Build a Luna-compatible source database, retaining existing user edits."""
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS artificialtrans(id INTEGER PRIMARY KEY, '
                   'source TEXT UNIQUE, machineTrans TEXT NOT NULL, origin TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS locations(scene TEXT, ordinal INTEGER, '
                   'source TEXT, PRIMARY KEY(scene,ordinal))')
        db.executemany("INSERT OR IGNORE INTO artificialtrans(source,machineTrans,origin) VALUES(?, '{}', ?)",
                       ((line.source, line.source) for line in lines.values()))
        db.executemany('INSERT OR REPLACE INTO locations VALUES(?,?,?)',
                       ((name,i,line.source) for (name,i),line in lines.items()))
        print('SQLite:', db.execute('SELECT count(*) FROM artificialtrans').fetchone()[0], 'sources', db_path)


def import_trace(db_path, trace):
    """Keep OCR evidence, including partial lines, separate from clean source keys."""
    from text_core import Streams
    events = []
    stream = Streams(events.append)
    with trace.open(encoding='ascii', errors='replace') as f:
        for line in f:
            stream.feed(line)
    stream.flush()
    identity = hashlib.sha256(trace.read_bytes()).hexdigest()
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS observations(trace TEXT, ordinal INTEGER, '
                   'ms INTEGER, api TEXT, text TEXT, source_id INTEGER, PRIMARY KEY(trace,ordinal))')
        sources = dict(db.execute('SELECT source,id FROM artificialtrans'))
        db.executemany('INSERT OR REPLACE INTO observations VALUES(?,?,?,?,?,?)',
                       ((identity,i,e.ms,e.api,e.text,sources.get(e.text)) for i,e in enumerate(events)))
        print('Trace candidates:',len(events),'exact source hits:',sum(e.text in sources for e in events))


def extract_game(game, db_path):
    script = (game/'script.mpk').read_bytes()
    check(hashlib.sha256(script).hexdigest() == SCRIPT, 'Unsupported PCSG01183 script revision')
    scripts = archive(script)
    lines = extract(scripts)
    collect(db_path, lines)
    return script, scripts, lines


def rewrite(data, changes, encode):
    rows, records = messages(data)
    check(all(a == b for _,a,b in rows), 'Alternate text stream')
    base = 16+12*len(rows)
    out = bytearray(data[:base])
    for i, raw in enumerate(records):
        struct.pack_into('<II', out, 20+i*12, len(out)-base, len(out)-base)
        if i in changes:
            line = parse(raw)
            check(line is not None, 'Unsupported message')
            raw = line.prefix + b''.join(encode[ch].to_bytes(2, 'big') for ch in changes[i]) + line.suffix
        out.extend(raw)
    _, result = messages(out)
    check(all(result[i] == r for i,r in enumerate(records) if i not in changes), 'Unrelated line changed')
    return out


def render_fonts(files, glyphs):
    # Independent 24px atlas cells, two weights. The second texture starts at
    # row 85 of the full atlas (y=2040). Only unused cells in that half are used.
    changes = {}
    for number, full, choices in [('1', 'font.gxt', ('SourceHanSerifSC-Medium.otf','simsun.ttc','msyh.ttc')),
                                  ('2', 'font2.gxt', ('SourceHanSansSC-Bold.otf','msyhbd.ttc','simhei.ttf'))]:
        font = ImageFont.truetype(str(font_menu.first_font(choices)), 22)
        split = 'font'+number+'_2.gxt'
        for name, top in [(full,0), (split,2040)]:
            buf = bytearray(files[name].unpack())
            check(buf[:4] == b'GXT\0' and struct.unpack_from('<HH',buf,56) == (1536,2784-top)
                  and len(buf) == 64+1536*(2784-top), 'Unexpected font geometry')
            for ch, code in glyphs.items():
                row, col = divmod(code-0x8000, 64)
                offset = 64+(row*24-top)*1536+col*24
                check(64 <= offset and offset+23*1536+24 <= len(buf), 'Invalid glyph cell')
                mask = Image.new('L', (24,24))
                draw = ImageDraw.Draw(mask)
                l,t,r,b = font.getbbox(ch)
                draw.text(((24-r-l)//2, (24-b-t)//2), ch, font=font, fill=255)
                pixels = mask.tobytes()
                check(any(pixels) and bytes(font.getmask(ch)) != bytes(font.getmask(chr(0x10ffff))), 'Missing glyph: '+ch)
                for y in range(24):
                    pos = offset+y*1536
                    buf[pos:pos+24] = pixels[y*24:y*24+24]
            changes[name] = buf
    return changes


def prepare(game, session, db_path):
    system = (game/'system.mpk').read_bytes()
    check(hashlib.sha256(system).hexdigest() == SYSTEM,
          'This experimental character map requires the tested Japanese PCSG01183 archives')
    assets = archive(system)
    script, scripts, lines = extract_game(game, db_path)
    from capture import translations
    lookup = translations(db_path)
    check(lookup, 'Captured sources. Add rengong translations to the local SQLite before launching.')
    # Keep short, context-sensitive lines within the two scenes being tested.
    changes = {}
    for (name, i), line in lines.items():
        if name not in (OPENING, STARTUP) or line.source not in lookup:
            continue
        value = lookup[line.source].strip()
        check(all(ch.isprintable() for ch in value) and len(value) <= max(12, len(line.source)),
              f'Unsupported text or length at {name}:{i}')
        changes.setdefault(name, {})[i] = value
    check(changes, 'No translations for the opening or startup messages')
    chars = sorted(set(''.join(text for values in changes.values() for text in values.values())))
    used = set(zip(script, script[1:]))
    slots = [i for i in range(0x9800, 0x9b70) if divmod(i, 256) not in used]
    check(len(chars) <= len(slots), f'Need {len(chars)} free glyphs, only {len(slots)} available')
    glyphs = dict(zip(chars, slots))
    replaced = {name: rewrite(scripts[name].unpack(), edits, glyphs) for name, edits in changes.items()}
    fonts = render_fonts(assets, glyphs)
    outputs = {'script.mpk': repack(script, scripts, replaced), 'system.mpk': repack(system, assets, fonts)}
    for name, data in outputs.items():
        tmp = session/(name+'.tmp')
        tmp.write_bytes(data)
        tmp.replace(session/name)
    print('Native MPK replacements:', {k:len(v) for k,v in changes.items()}, 'glyphs:',len(glyphs))
