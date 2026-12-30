"""Rank bounded player and VitaPilot observations offline. Never installs a Hook."""
import argparse
from bisect import bisect_left
from collections import defaultdict
import hashlib
from html import escape
import json
from pathlib import Path
import re
import sys

import luna_hook
from universal_match import normalize

KANA = re.compile(r'[ぁ-んァ-ヶｦ-ﾝ]')
JAPANESE = re.compile(r'[ぁ-んァ-ヶｦ-ﾝ一-鿿]')
PROFILES = luna_hook.PROFILES


def decode(raw, wide):
    for codec in (('utf-16le',) if wide else ('utf-8','cp932')):
        try:
            text = raw.decode(codec)
        except UnicodeDecodeError:
            continue
        if '\0' in text or len(JAPANESE.findall(text)) < 2:
            continue
        if any(not c.isprintable() and not c.isspace() for c in text):
            continue
        yield codec, text


def read_samples(path, boundaries):
    """Group each site by *new* events since the preceding screen."""
    groups = defaultdict(lambda: defaultdict(list))
    with path.open('rb') as stream:
        tag, base, size = stream.readline(100).split()
        base, size = int(base), int(size)
        if tag != b'LV1' or not (0 < base < base+size <= 0xffffffff):
            raise ValueError('Bad discovery header')
        if not boundaries or sorted(boundaries) != boundaries or boundaries[-1] > path.stat().st_size:
            raise ValueError('Invalid or incomplete checkpoint boundaries')
        count = 0
        limited = False
        while stream.tell() < boundaries[-1]:
            line = stream.readline(850)
            if line == b'LIMIT\n':
                limited = True
                break
            if not line.endswith(b'\n') or count >= 40000:
                raise ValueError('Invalid discovery record')
            pc, reg, flag, payload = line.split()
            pc, reg = int(pc), int(reg)
            if not (base <= pc < base+size and 0 <= reg < 4 and flag in (b'0',b'1')
                    and 0 < len(payload) < 768):
                raise ValueError('Invalid guest site or sample')
            count += 1
            index = bisect_left(boundaries, stream.tell())
            if index == len(boundaries):
                break
            for codec, text in decode(bytes.fromhex(payload.decode('ascii')), flag == b'1'):
                groups[pc,reg,codec][index].append(text)
    return groups, count, limited


def rank(groups, targets):
    rows = []
    for (pc, reg, codec), windows in groups.items():
        best = None
        for label, channel in PROFILES[codec]:
            samples = {}
            matches = []
            stale = []
            keys = set()
            clean = kana = artifacts = 0
            changes = 0
            for i, name, expected in targets:
                values = windows.get(i)
                if not values:
                    continue
                latest = luna_hook.filter_text(values[-1],channel)
                key = normalize(latest)
                if not key:
                    continue
                samples[name] = latest
                keys.add(key)
                changes += len(values)
                clean += len(values)==1
                kana += bool(KANA.search(latest))
                artifacts += len(re.findall(r'\\[nkx]|[ｦ-ﾝ]',latest))
                if expected:
                    if hashlib.sha256(key.encode()).hexdigest() == expected:
                        matches.append(name)
                    elif any(hashlib.sha256(normalize(luna_hook.filter_text(v,channel)).encode()).hexdigest()
                             == expected for v in values[:-1]):
                        stale.append(name)
            if not samples:
                continue
            # Prioritize current lines over early or overwritten values. Penalize
            # bursts (script preloads) and unrelated menu traffic at equal coverage.
            noise = sum(len(v) for v in windows.values()) - changes
            # With no reference, prefer readable variants on the same site.
            # Do not let generic filters win by deleting arbitrary tags.
            score = (len(matches),len(keys),len(samples),clean,kana,-changes,-noise,-artifacts)
            if best is None or score > best[0]:
                row = dict(guest_pc=f'0x{pc:08X}', luna_pc=f'0x{pc-0xffc000:08X}',
                           register=f'R{reg}', codec=codec, filter=label, matches=matches,
                           overwritten=stale, distinct=len(keys), changes=changes,
                           other_events=noise, samples=samples)
                best = score,row
        if best:
            rows.append(best)
    return [row for _,row in sorted(rows,key=lambda item:item[0],reverse=True)]


def dialogue_score(row):
    """Unscripted sessions also include logos, menus and loading activity."""
    sentences=set()
    readable=set()
    for text in row['samples'].values():
        if len(text)<6 or len(JAPANESE.findall(text)) < len(text)*.6:
            continue
        if not re.search('[ぁ-んァ-ヶ]',text) or text==text[:len(text)//2]*2:
            continue
        readable.add(text)
        if re.search('[。、！？…「」]',text):
            sentences.add(text)
    return (len(sentences),len(readable),len(readable)/row['changes'])


def comparison(result, images):
    """Local, script-free comparison with the unchanged VitaPilot screenshots."""
    grouped = defaultdict(list)
    names = result['checkpoints']
    for number,row in enumerate(result['candidates'],1):
        grouped[tuple(row['samples'].get(n,'') for n in names)].append(dict(row,number=number))
    title = escape(result['title'])
    parts = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>候选取词位置</title><style>
body{background:#101820;color:#e4edf3;font:16px/1.6 "Segoe UI","Microsoft YaHei",sans-serif;margin:2vw}
h1{font-size:22px;margin:0}small,summary{color:#abc1d5}summary{cursor:pointer}
table{border-spacing:0;width:100%;table-layout:fixed}
th,td{text-align:left;vertical-align:top;padding:10px;overflow-wrap:anywhere;border-bottom:1px solid #415566}
th{position:sticky;top:0;background:#152432;z-index:1}img{width:100%;max-height:26vh;object-fit:contain;display:block}
tr:nth-child(even){background:#192732}code{display:block;font-size:13px}b{color:#65e2c1}
td[lang]{white-space:pre-wrap;font-family:"Yu Gothic UI",sans-serif}strong{color:#ffbb83}
</style><body>''', f'<h1>{title} · 候选取词位置</h1>',
             f'<p>{len(result["candidates"])} 组候选，按显示文本合并为 {len(grouped)} 行。'
             '点击截图查看原图。绿色表示与参考原文一致，空格表示该步没有新文本。</p>']
    if not result['references']:
        parts.append('<p><strong>未使用原文参考，请逐屏核对候选。</strong></p>')
    if result['limited']:
        parts.append('<p><strong>采样已达到上限，后续可能缺失。</strong></p>')
    parts.append(f'<table style="min-width:{220+265*len(names)}px"><thead><tr><th style="width:200px">客体 PC / 参数<br>编码 / 过滤方式</th>')
    for name in names:
        image = escape(images.get(name,''))
        label = escape(name)
        parts.append(f'<th>{label}<a href="{image}"><img alt="{label}" src="{image}"></a></th>')
    parts.append('</tr></thead><tbody>')
    for texts,rows in grouped.items():
        def site(r):
            return f'<code>#{r["number"]} {r["guest_pc"]} {r["register"]}<br>{r["codec"]} · {r["filter"]}</code>'
        parts.append(f'<tr><td>{site(rows[0])}')
        if len(rows)>1:
            parts.append(f'<details><summary>另有 {len(rows)-1} 组同文</summary>')
            parts.extend(site(r) for r in rows[1:])
            parts.append('</details>')
        parts.append('</td>')
        for name,value in zip(names,texts):
            text = escape(value)
            if name in rows[0]['matches']:
                text = f'<b>{text}</b>'
            parts.append(f'<td lang="ja">{text}</td>')
        parts.append('</tr>')
    return ''.join(parts)+'</tbody></table></body></html>'


def analyze(folder, *, blind=False, names=None):
    route = json.loads((folder/'route.json').read_text(encoding='utf8'))
    events = [json.loads(line) for line in (folder/'events.jsonl').read_text(encoding='utf8').splitlines()]
    if not events or events[-1].get('event') != 'exit' or events[-1].get('code') != 0 or not any(
            e['event']=='done' for e in events):
        raise ValueError('Incomplete route. No successful run to analyze.')
    checkpoints = [e for e in events if 'sample_end' in e]
    images = {s['name']:f"{i:02d}-{s['name']}.png" for i,s in enumerate(route)
              if re.fullmatch('[a-zA-Z0-9_-]+',s['name'])}
    images.setdefault('snapshot','after.png' if route else 'open.png')
    refs = {s['name']:s.get('text_sha256') for s in route}
    selected = names or [s['name'] for s in route if s.get('dialogue') or s.get('text_sha256')]
    if not selected:
        selected = [e.get('name','snapshot') for e in checkpoints][-3:]
    targets = []
    for i,event in enumerate(checkpoints):
        name = event.get('name','snapshot')
        if name in selected:
            targets.append((i,name,None if blind else refs.get(name)))
    if not targets or len(targets)!=len(selected):
        raise ValueError('Missing or duplicate discovery checkpoint')
    groups,count,limited = read_samples(folder/'work/samples.tsv', [e['sample_end'] for e in checkpoints])
    rows = rank(groups,targets)
    # Keep historical Pilot candidate numbers and explicit reference rankings.
    if events[0].get('player') and not any(refs.values()):
        rows.sort(key=dialogue_score,reverse=True)
    expected = [name for _,name,digest in targets if digest]
    result = dict(title=events[0]['title'], version=events[0].get('version'), observations=count,limited=limited,
                  checkpoints=[name for _,name,_ in targets], references=expected,
                  candidates=rows)
    return result,images


def report(folder, *, blind=False, names=None):
    result,images = analyze(folder, blind=blind, names=names)
    rows,targets,expected,limited = (result[k] for k in ('candidates','checkpoints','references','limited'))
    stem = 'blind' if blind else 'candidates'
    dest = folder / (stem+('-selection' if names else '')+'.json')
    dest.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n',encoding='utf8')
    page = dest.with_suffix('.html')
    page.write_text(comparison(result,images),encoding='utf8')
    print('对照截图与日文',page)
    print(f'{len(rows)} 组候选，{len(targets)} 个检查点，{len(expected)} 条原文参考。{dest}')
    if limited:
        print('采样达到上限，后续可能缺失。')
    if not rows:
        print('未找到候选。请核对目标画面和游戏版本，或更换场景。')
    for num,row in enumerate(rows[:8],1):
        print(f"#{num}",row['guest_pc'],row['register'],row['codec'],row['filter'],
              '有新文本',len(row['samples']),'原文一致',','.join(row['matches']) or '—')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--blind',action='store_true', help='ignore text reference hashes')
    p.add_argument('--at',nargs='+',help='only rank these checkpoint names')
    args = p.parse_args()
    try:
        report(args.folder,blind=args.blind,names=args.at)
    except (OSError,ValueError,KeyError) as error:
        sys.exit(str(error))
