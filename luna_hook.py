"""Bounded, read-only LunaHook events for the pinned Vita3K build."""
from dataclasses import dataclass
import re
import struct
import unicodedata
import luna_registry

ANGELIQUE = 'PCSG00696'
QR = frozenset(('PCSG00614', 'PCSG00619', 'PCSG00481', 'PCSG00526', 'PCSG00561', 'PCSG00580'))
TSUKI = 'PCSG00648'
KENKA = 'PCSG00829'
FLOWERS = 'PCSG00459'
SUPPORTED = QR | {ANGELIQUE, TSUKI, KENKA, FLOWERS}
HEADER = struct.Struct('<8I')
TAG = 0xfffffffe
CHANNELS = {1: 'text1', 2: 'text2', 3: 'choice', 4: 'qr', 5: 'tsuki',
            6: 'kenka', 7: 'kenka_alt', 8: 'flowers'}


# Shared by offline discovery and live trials. The wire order is fixed by
# lunavita_hook.h, with three filters per codec and two independent sites.
PROFILES = {'cp932': [('plain',0),('kana',8),('symbols',1)],
            'utf-8': [('plain',0),('format',6),('brackets',7)],
            'utf-16le': [('plain',0),('format',6),('brackets',7)]}
TRIAL = [(codec, label, channel) for codec, profiles in PROFILES.items()
         for label, channel in profiles]
for slot in (1, 2):
    for i, (codec, label, _) in enumerate(TRIAL):
        CHANNELS[16*slot+i] = f'trial{slot}/{codec}/{label}'


for site in luna_registry.SITES.values():
    if site.available:
        CHANNELS[site.channel]=site.key


def flowers_text(text):
    # Only halfwidth kana stand for hiragana. Real katakana must stay intact.
    def kana(match):
        chars = unicodedata.normalize('NFKC', match.group())
        return ''.join(chr(ord(c)-0x60) if 'ァ' <= c <= 'ヶ' else c for c in chars)
    return re.sub(r'[｡-ﾟ]+', kana, text)


def sfo_string(sfo, field):
    """Read one UTF-8 PARAM.SFO entry, bounded by its key and data tables."""
    field = field + b'\0'
    if len(sfo) < 20 or not sfo.startswith(b'\0PSF'):
        return None
    keys, data, count = struct.unpack_from('<3I', sfo, 8)
    if not 20 + count * 16 <= keys <= data <= len(sfo):
        return None
    for i in range(count):
        key, kind, size, capacity, offset = struct.unpack_from('<HHIII', sfo, 20 + 16 * i)
        if keys + key + len(field) <= data and sfo.startswith(field, keys + key):
            if kind == 0x204 and 0 < size <= capacity and data + offset + size <= len(sfo):
                return sfo[data + offset:data + offset + size].rstrip(b'\0')
    return None


def version(sfo):
    return sfo_string(sfo, b'APP_VER')


def check_version(title, sfo):
    if title not in SUPPORTED:
        raise ValueError('该游戏没有内置取词规则，请使用普通 Universal 或 --screen。')
    if version(sfo) != b'01.00':
        raise ValueError('当前直接取词仅适用于 1.00 版，未启动游戏。')


def needs_cover(folder):
    # A first save from the font window can precede layout initialization.
    # Never override an existing cover, including a deliberately disabled one.
    path = folder/'settings.txt'
    if not path.exists():
        return True
    if not (folder/'effects.txt').exists():
        return False
    try:
        rows = path.read_text(encoding='ascii').splitlines()
    except (OSError, UnicodeError):
        return False
    return len(rows)==1 and len(rows[0].split())==6


def initial_cover(folder, layout=(16182256,224,415,494,100)):
    path = folder/'settings.txt'
    extra = 'cover-v1 1 '+' '.join(map(str,layout))+'\nwait-ms 110\n'
    try:
        with path.open('x', encoding='ascii') as out:
            out.write('default 24 0 0 0 0\n'+extra)
    except FileExistsError:
        if needs_cover(folder):
            from font_menu import write_setting
            write_setting(path,path.read_text(encoding='ascii').strip()+'\n'+extra.rstrip())


@dataclass(frozen=True)
class HookLine:
    rect: tuple
    channel: str
    text: str
    slots: tuple = ()
    prior: tuple = ()
    automatic: bool = False


def decode_event(data):
    if len(data) < HEADER.size:
        raise ValueError('Missing Hook header')
    seq, tag, x, y, w, h, channel, length = HEADER.unpack_from(data)
    end=HEADER.size+length
    if not (seq and tag == TAG and channel in CHANNELS and length < 1024
            and len(data) >= end and 32 <= w <= 960-x and 24 <= h <= 544-y):
        raise ValueError('Invalid Hook event')
    def decode(raw):
        if channel in luna_registry.SITES:
            return filter_text(luna_registry.decode(luna_registry.SITES[channel],raw),0)
        codec = {4:'utf8', 6:'utf-16le', 7:'utf-16le'}.get(channel, 'cp932')
        if channel >= 16:
            codec = TRIAL[channel % 16][0]
        try:
            return filter_text(raw.decode(codec),TRIAL[channel%16][2] if channel>=16 else channel)
        except UnicodeDecodeError:
            return ''
    text=decode(data[HEADER.size:end])
    prior=[]
    automatic=data[end:end+4]==b'AUTO'
    if automatic:
        end+=4
    while end<len(data):
        if (channel!=5 and not automatic) or len(prior)>=11 or end+4>len(data):
            raise ValueError('Invalid page history')
        n,=struct.unpack_from('<I',data,end)
        end+=4
        if not 0<n<1024 or end+n>len(data):
            raise ValueError('Invalid paragraph size')
        prior.append(decode(data[end:end+n]))
        end+=n
    return seq, HookLine((x, y, w, h), CHANNELS[channel], text,prior=tuple(prior),automatic=automatic)


def filter_text(text, channel):
    # FPCSG00696 drops these two CP932 symbols. Filter decoded characters
    # so that a double-byte boundary cannot accidentally be split.
    if channel in (1, 2, 3):
        text = text.replace(b'\x87\x60'.decode('cp932'), '').replace(b'\x87\x5f'.decode('cp932'), '')
    elif channel == 6:
        # FPCSG00839: strip formatting and waits while keeping colored text.
        text = re.sub(r'\[[^\]]+\]|\\[kx]|%[CB]|%p-1;', '', text)
        text = re.sub(r'#[0-9a-fA-F]+;([^%#]+)(?:%r)?', r'\1', text).replace(r'\n', '')
    elif channel == 7:
        text = re.sub(r'\[[^\]]*?,\d\]', '', text.replace(r'\n　', '').replace(r'\n', ''))
    elif channel == 8:
        text = flowers_text(text)
    if any(not c.isprintable() and not c.isspace() for c in text):
        text = ''
    return text
