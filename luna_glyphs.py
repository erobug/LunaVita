# SPDX-License-Identifier: GPL-3.0-only
"""Decode bounded snapshots of Vita GlyphLog pages and PCSG00366 strings."""
import struct
from luna_charsets import TABLES


GLYPHS=(
    ('Storm_Lover_V',0xE01,0xFF08),
    ('Storm_Lover_2nd_V',0xE28,0xFF0F),
    ('BAD_Apple_Wars',0xDE1,None),
    ('Prince_of_Stride',0xDC3,None),
    ('Fortissimo',0xDB8,None),
)


def glyphs(reader,data):
    if not data or len(data)%2:
        return ''
    suffix,limit,name2=GLYPHS[int(reader[-2])]
    table=TABLES['common']+TABLES[suffix]
    codes=struct.unpack(f'<{len(data)//2}H',data)
    if reader.startswith('TGlyphLog_char'):
        return ''.join(table[x] for x in codes if 0<x<limit)
    if not 24<len(codes)<=152:
        return ''
    names,log=codes[:24],codes[24:]
    def letter(x):
        if x in (0xffe6,0xffe7,name2):
            start=(0xffe6,0xffe7,name2).index(x)*8
            name=''
            for unit in names[start:start+8]:
                if unit>=len(table):
                    break
                name+=table[unit]
            return name
        return table[x] if 0<x<limit else ''
    speaker=''
    start=0
    if 0xfff0 in log:
        voice=len(log)-1-log[::-1].index(0xfff0)
        try:
            end=log.index(0xffff,voice+2)
        except ValueError:
            return ''
        speaker=''.join(letter(x) for x in log[voice+2:end])
        start=end+1
    out='【'+speaker+'】' if speaker else ''
    for x in log[start:]:
        if x in (0xfffb,0xfffd):
            break
        if x==0xffff:
            if out:
                out+='\n'
        else:
            out+=letter(x)
    return out.rstrip('\n ')


def manimani(data):
    """Read normalized tokens from catalog::read_mages, not arbitrary scripts."""
    table=TABLES['charset_Hanasaku_Manimani']
    out=[]
    name=None
    reading=False
    i=0
    while i<len(data):
        code=data[i]
        i+=1
        if code>=128:
            if i==len(data):
                return ''
            key=(code-128)*256+data[i]
            i+=1
            if not reading:
                if key>=len(table):
                    return ''
                (name if name is not None else out).append(table[key])
        elif code==1:
            name=[]
        elif code==2:
            if name:
                out.extend(['【',*name,'】'])
            name=None
        elif code==10:
            reading=True
        elif code==11:
            reading=False
        elif code==0 and name is None and not reading:
            out.append(' ')
    return '' if name is not None or reading else ''.join(out)
