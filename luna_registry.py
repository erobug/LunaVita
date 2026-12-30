# SPDX-License-Identifier: GPL-3.0-only
"""Selectable entries for the pinned Vita3K fork. No executable profiles."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json

TABLE=Path(__file__).with_name('emulator')/'vita3k/cpu/src/lunavita_sites.inc'
READERS={'0','ReadU16TextAndLenDW','TPCSG00903','PCSG01046','PCSG01235','PCSG00914',
         'PCSG00992','PCSG01124','PCSG00912','PCSG01011','PCSB00985','PCSG00769','TPCSG00291',
         'TPCSG00366','TPCSG00397_char','unit16','PCSG00595'} | {
         f'TGlyphLog_{mode}<{i}>' for i in range(5) for mode in ('char','page')}
ENCODINGS={932:'cp932',8:'utf-8',16:'utf-16le',32:'utf-32le'}

# The collection's eboot only selects a game. Never read an executable path
# from a saved preference or the translation database.
MAIN_PROGRAMS={
    ('PCSG00921',0x80129BE0): ('下天の華 本篇','Geten_Vita_Release.self'),
    ('PCSG00921',0x8014C56C): ('夢灯り','GetenPK_Vita_Release.self'),
}


def program_args(title,args):
    site=getattr(args,'catalog_site',None)
    if not site or site.title!=title or getattr(args,'app_version',None)!='01.00':
        return []
    program=MAIN_PROGRAMS.get((title,site.pc))
    return ['--self',program[1]] if program else []


@dataclass(frozen=True)
class Site:
    channel: int
    title: str
    pc: int
    register: int
    padding: int
    encoding: int
    reader: str
    cleaner: str
    version: str

    @property
    def codec(self):
        return ENCODINGS[self.encoding]

    @property
    def key(self):
        # Reordering the catalogue doesn't silently change the selected site.
        values=(self.title,self.pc,self.register,self.padding,self.encoding,self.reader,self.cleaner,self.version)
        return 'luna-'+hashlib.sha256(json.dumps(values).encode()).hexdigest()[:16]

    @property
    def label(self):
        reg=1 if self.reader=='PCSG00912' else self.register
        pad=f'+{self.padding}' if self.padding else ''
        program=MAIN_PROGRAMS.get((self.title,self.pc))
        label=f'Luna 登记  ·  {program[0]}' if program else 'Luna 登记'
        return f'{label}  ·  {self.pc:#010x}  R{reg}{pad}  {self.codec}  ·  {self.version or "版本未注"}'

    @property
    def available(self):
        return self.reader in READERS


def catalogue():
    channel=1024
    for line in TABLE.read_text(encoding='utf-8-sig').splitlines():
        if line.startswith('//'):
            continue
        fields=line.strip('{},').replace('"','').split(',')
        yield Site(channel,fields[0],*(int(x,0) for x in fields[1:5]),*fields[5:])
        channel+=1


SITES={s.channel:s for s in catalogue()}


def entries(title,version):
    return sorted((s for s in SITES.values() if s.title==title and s.available
                  and (not s.version or version==s.version)),key=lambda s:not s.version)


def select(title,version,key):
    for s in entries(title,version):
        if s.key==key:
            return s
    raise ValueError('没有匹配本游戏和版本的 Luna 登记入口，请重新试跑。')


def decode(site,data):
    from luna_filters import clean
    if site.reader.startswith('TGlyphLog_'):
        from luna_glyphs import glyphs
        return glyphs(site.reader,data)
    if site.reader=='TPCSG00366':
        from luna_glyphs import manimani
        return manimani(data)
    if site.reader=='PCSG00595':
        data=data.replace(b'\x87\x6e',b'')
    elif site.reader=='TPCSG00291':
        if len(data)%2:
            return ''
        raw=bytearray()
        for i in range(0,len(data),2):
            lo,hi=data[i:i+2]
            if hi:
                raw+=b' ' if (hi,lo)==(0x81,0x5e) else bytes((hi,lo))
            elif lo==0x4e:
                raw+=b'PLAYER'
        data=bytes(raw)
    elif site.reader=='PCSG00914':
        data=data.replace(b'\x87\x6e',b'').replace(b'\x87\x6c',b'\x8e\xb5\x8a\x43').replace(b'\x87\x6d',b'\x8f\x74\x89\xcc')
    elif site.reader=='PCSG00769':
        for byte in (0x85,0x86,0x87):
            data=data.replace(bytes((0x87,byte)),b'\x81\x5c')
    elif site.reader=='PCSG01124':
        data=data.replace(b'\x1b\xb4',b'').replace(b'\x1b\xb5',b'')
    try:
        text=data.decode(site.codec)
    except UnicodeDecodeError:
        return ''
    return clean(site,text)
