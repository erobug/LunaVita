"""QuinRose on-demand scene subtitles. Only virtual KS/GOF files are changed."""
import argparse
import hashlib
import json
import struct
from collections import Counter
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

import launch_qr as qr
import subtitle_controls
from subtitle_mode import SIGNATURE
from probe_qr import archive, ce_akb, ce_native, qpk_codec, write_plan
from engine import ce_gof, ce_pretrans as pt
from runtime.plan import check

EXE = qr.ROOT/'bin/Vita3K-QR-Subtitles.exe'
WINDOW = re.compile(r'\bwindow="(?:heroine|kyara|togaki|monologue)"',re.I)
BREAK = re.compile(r'(\[br\])',re.I)
RADIX = 512
MAX_SUBTITLES = RADIX**2
OUTPUTS = ('KS.QPI','KS.QPK','GOF.QPI','GOF.QPK','scenes.bin','qr-lines.bin')


class Markers:
    def __init__(self, codes):
        self.codes = codes

    def render_bytes_for_gof(self, ch, family, px, advance, bottom):
        tag = self.codes[ch]
        bits = SIGNATURE[:12] + bytes((tag >> i) & 1 for i in range(12))
        data = bytes((a*240+b*15) for a,b in zip(bits[::2],bits[1::2]))*4
        return None, data, (24,4,0,2,'QR tag')


def carriers(scripts, csv):
    occupied = set()
    for item in [*scripts,*csv]:
        occupied.update(item['raw'].decode('cp932',errors='ignore'))
    return [c for c in ce_native.StandardCp932().carrier_candidates() if c not in occupied]


def save_archive(ref, name, index, blob, replacements):
    qpi, qpk, _ = qpk_codec.build(index,blob,replacements)
    (ref/(name+'.QPI')).write_bytes(qpi)
    (ref/(name+'.QPK')).write_bytes(qpk)


def translated(msg, row):
    if not row['match'] or not WINDOW.search(msg[1]):
        return
    # Retain dynamic name substitutions and unknown inline commands in Japanese.
    plain = BREAK.sub('',msg[2])
    if any(c in plain for c in '[];') or not plain.strip():
        return
    text = row['match'].get('cn')
    if not isinstance(text,str):
        return
    text = text.replace('\r','').replace('\n','').strip()
    if text and text.isprintable() and '[' not in text and ']' not in text:
        return text


def marker_pair(tag):
    check(1<=tag<=MAX_SUBTITLES,'QR subtitle capacity exceeded')
    high,low = divmod(tag-1,RADIX)
    return low+1,RADIX+high+1


def marked_body(body, pair):
    # Preserve timing, line breaks and the source character count where possible.
    # Repeat the pair so partial typewriter redraws also identify the line.
    n = 0
    def token(m):
        nonlocal n
        ch = pair[n%2]
        n += 1
        return ch
    parts = BREAK.split(body)
    out = [part if BREAK.fullmatch(part) else re.sub(r'\S',token,part) for part in parts]
    check(n>0,'Empty QR message')
    if n==1:
        out = [part if BREAK.fullmatch(part) else re.sub(r'\S',lambda m: pair,part) for part in out]
    return ''.join(out).encode('cp932')


def line_table(blocks):
    total = sum(len(lines) for _,lines in blocks)
    check(0<total<=MAX_SUBTITLES,'No eligible QR subtitles or too many messages')
    index = bytearray(struct.pack('<4sII',b'LVS2',len(blocks),total))
    content = bytearray()
    first = 1
    for scene,lines in blocks:
        check(lines and all(0<len(t)<=96 and '\0' not in t for t in lines),'Invalid QR text')
        block = ('\0'.join(lines)+'\0').encode('utf-32-le')
        index.extend(struct.pack('<4I',scene,first,len(lines),len(block)))
        content.extend(block)
        first += len(lines)
    return index+content


def compile_scene(raw, sc, codes, base, stats):
    text = sc['text']
    check(raw==text.encode('cp932'),'Non-roundtripping script')
    ops,lines = [],[]
    output = bytearray()
    prev = cursor = 0
    for m,row in zip(pt.MSG_RE.finditer(text),sc['messages'],strict=True):
        stats['messages']+=1
        if ';' in text[text.rfind('\n',0,m.start())+1:m.start()]:
            stats['comment']+=1
            continue
        cn = translated(m,row)
        if not cn or len(cn)>96:
            if '[' in BREAK.sub('',m[2]):
                stats['inline']+=1
            elif not row['match']:
                stats['unmatched']+=1
            else:
                stats['other']+=1
            continue
        low,high = marker_pair(base+len(lines))
        check(high<=len(codes),'Insufficient unused CP932 characters')
        start = cursor+len(text[prev:m.start(2)].encode('cp932'))
        end = start+len(m[2].encode('cp932'))
        insert = marked_body(m[2],codes[low-1]+codes[high-1])
        output.extend(raw[cursor:start])
        output.extend(insert)
        ops.append((start,end,insert))
        prev,cursor=m.end(2),end
        lines.append(cn)
    output.extend(raw[cursor:])
    return bytes(output),ops,lines


def match_options(scripts, keys):
    """Infer key conventions using actual plain dialogue, without a title profile."""
    prefixes = Counter(m[1] for k in keys if (m:=pt.PREFIX_LIKE_RE.match(k)))
    speaker = sum(prefixes.values())>len(keys)*0.2
    player = ''
    if speaker:
        # Require a dominant prefix in the DB and evidence in the protagonist's lines.
        prefix,frequency = prefixes.most_common(1)[0]
        if frequency>=max(5,len(keys)//10):
            player=prefix
    folded = {pt._norm_src(k,True) for k in keys}
    exact = normalized = player_hits = 0
    for sc in scripts:
        for m in pt.MSG_RE.finditer(sc['text']):
            body = BREAK.sub('',m[2])
            if '[' in body or not WINDOW.search(m[1]):
                continue
            key=pt._norm_src(body)
            name=pt.NAME_ATTR_RE.search(m[1])
            if speaker and name:
                key=name[1]+key
            elif player and 'window="heroine"' in m[1] and key.startswith(('「','（','(')):
                if key not in keys and player+key in keys:
                    player_hits+=1
                    key=player+key
            exact+=key in keys
            normalized+=pt._norm_src(key,True) in folded
    return dict(player_src=player if player_hits>=3 else '',family_src='',
                prefix_mode='speaker' if speaker else 'none',
                normalize_punct=normalized>exact+max(3,exact//100))


def build_table(title,data,folder,db,scene):
    idx,blob,(akb,*scripts) = archive(data,'KS')
    names = ce_akb.read_akb(akb['raw'])['files']
    check(len(scripts)==len(names),'AKB script count mismatch')
    selected = {i:dict(name=n['name']+'.ks',text=scripts[i]['raw'].decode('cp932'))
                for i,n in enumerate(names) if not scene or n['name']==scene}
    check(selected,'No matching QR scene. Specify an AKB script with --scene.')
    gi,gb,fonts = archive(data,'GOF')
    check([e['raw'][7] if e['raw'][:4]==b'GOF\0' and len(e['raw'])>=64 else 0
           for e in fonts]==ce_gof.GOF_SIZES,'Unexpected QR font layout')
    options=match_options(selected.values(),pt.load_rows(db)[1])
    mapping, report = pt.build_mapping(list(selected.values()),db,**options)
    codes = carriers(scripts,archive(data,'CSV')[2])
    changes, edits, blocks, stats = {}, {}, [], Counter()
    first = 1
    for i,sc in zip(selected,mapping['scripts'],strict=True):
        output,ops,lines = compile_scene(scripts[i]['raw'],sc,codes,first,stats)
        if ops:
            scene_id = scripts[i]['index']
            edits[scene_id] = ops
            changes[i]=output
            blocks.append((scene_id,lines))
            first+=len(lines)
    (folder/'qr-lines.bin').write_bytes(line_table(blocks))
    n = first-1
    markers = {codes[k-1]:k for k in range(1,marker_pair(n)[1]+1) if k<=n or k>RADIX}
    print(title,'·',n,'条字幕 ·',len(blocks),'个场景 · 正在打包虚拟资源',flush=True)
    rebuilt,_ = ce_akb.rebuild(akb['raw'],changes,[s['raw'] for s in scripts],list(range(len(scripts))))
    with TemporaryDirectory(dir=folder) as tmp:
        ref = Path(tmp)
        replace = {scripts[i]['index']:r for i,r in changes.items()}
        replace[akb['index']]=rebuilt
        save_archive(ref,'KS',idx,blob,replace)
        renderer = Markers(markers)
        updates = {entry['index']:ce_gof.build_font(entry['raw'],j,markers,{},renderer)[0]
                   for j,entry in enumerate(fonts) if ce_gof.GOF_SIZES[j]==28}
        save_archive(ref,'GOF',gi,gb,updates)
        plan = write_plan(data,ref,folder,title,edits)
    check(n==plan['replacements'],'Subtitle count mismatch')
    return dict(**stats,**plan,mode=report['prefix_mode'],markers=len(markers),
                normalized=options['normalize_punct'],player_prefix=bool(options['player_src']),
                largest=max(len(lines) for _,lines in blocks))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(title, data, folder, db, font=None, size=None, scene=None):
    check(__debug__, 'QR verification requires Python without -O')
    check(db.is_file(),'Missing QR translation database')
    inputs = [data/name for name in qr.ORIGINALS]+[db, Path(__file__),Path(pt.__file__),
              Path(ce_akb.__file__),Path(ce_gof.__file__),Path(qpk_codec.__file__),
              Path(ce_native.__file__),qr.PATCHER/'runtime/plan.py',qr.PATCHER/'probe_qr.py']
    wal = db.with_name(db.name+'-wal')
    def fingerprint():
        return [title,scene,SIGNATURE.hex(),*[digest(p) for p in inputs],digest(wal) if wal.is_file() else None]
    folder.mkdir(parents=True,exist_ok=True)
    key = fingerprint()
    stamp = folder/'qr-cache.json'
    cached = None
    try:
        meta = json.loads(stamp.read_text(encoding='utf8'))
        if meta['inputs']==key and all(digest(folder/name)==meta['files'][name] for name in OUTPUTS):
            cached = meta['stats']
    except (OSError,TypeError,KeyError,ValueError):
        pass
    if cached is None:
        print('正在匹配离线译文，首次准备需要一些时间。',flush=True)
        with TemporaryDirectory(dir=folder) as tmp:
            work=Path(tmp)
            cached=build_table(title,data,work,db,scene)
            check(fingerprint()==key,'Game data or translation database changed during preparation')
            meta=dict(inputs=key,stats=cached,files={n:digest(work/n) for n in OUTPUTS})
            (work/stamp.name).write_text(json.dumps(meta,indent=2),encoding='utf8')
            for name in (*OUTPUTS,stamp.name):
                (work/name).replace(folder/name)
    else:
        print('复用已校验的字幕索引。',flush=True)
    faces = subtitle_controls.font_choices(folder,font,reserve=True)
    subtitle_controls.menu(folder,faces,font,size)
    (folder/'qr-fonts.txt').write_text(''.join(str(f.path)+'\n' for f in faces),encoding='utf8')
    print(title,cached,flush=True)
    print('按场景加载 · F8 调整字幕 · 改名变量和图片保留日文',flush=True)
    return cached


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('title')
    p.add_argument('dropped_font',nargs='?',type=Path)
    p.add_argument('--scene',help='Single AKB script name without .ks')
    p.add_argument('--prepare',action='store_true')
    p.add_argument('--db',type=Path)
    p.add_argument('--font',type=Path)
    p.add_argument('--size',type=int,choices=range(18,31))
    args = p.parse_args()
    title = args.title
    check(qr.TITLE_RE.fullmatch(title),'Invalid title ID')
    with qr.portable_lock():
        qr.check_portable(title,EXE)
        app = qr.UX/'app'/title
        qr.check_app(app,title)
        folder = qr.ROOT/'subtitles'/title
        source = qr.ROOT/('alice-db.txt' if title==qr.ALICE else title+'.db.txt')
        db = args.db or Path(source.read_text(encoding='utf-8-sig').strip())
        prepare(title,app/'DATA',folder,db,args.font or args.dropped_font,args.size,args.scene)
        if args.prepare:
            return 0
        env = dict(os.environ,VITA3K_QR_SESSION=str(folder),LUNAVITA_SUBTITLES=str(folder),LUNAVITA_MENU=str(folder))
        env.update(subtitle_controls.fonts.panel_env(title,'subtitles'))
        for k in ('LUNAVITA_TRACE','LUNAVITA_MPK','LUNAVITA_OCR'):
            env.pop(k,None)
        return subprocess.call([EXE,'--frontend','sdl','-r',title],cwd=EXE.parent,env=env)


if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,ValueError,RuntimeError,sqlite3.Error) as exc:
        sys.exit(f'QR subtitles: {exc}')
