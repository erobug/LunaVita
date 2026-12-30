"""VitaPilot guards for the transition from full-page text to the lower panel."""
import hashlib
import json
from pathlib import Path
import time

from PIL import Image

import luna_hook
import universal_match


def event(folder):
    # Atomic replacement can briefly deny a Windows reader access.
    for _ in range(25):
        try:
            return luna_hook.decode_event((folder/'frame.bin').read_bytes())
        except (PermissionError, FileNotFoundError):
            time.sleep(.005)
    raise RuntimeError('Pilot could not read the current text event')


def novel_screen(frame):
    # The prologue has a tinted full-screen panel. Name and first paragraph
    # are at the top, even on the white flash between two dark scenes.
    im=frame.convert('L').resize((960,544))
    ink=sum(im.crop((88,26,880,100)).histogram()[195:])
    edges=[sum(im.crop(rect).histogram()[162:]) for rect in
           [(66,0,790,4),(66,540,790,544)]]
    return ink>=35 and max(edges)<240 and sum(im.histogram()[:165])>255000


def lower_panel(frame):
    im=frame.convert('RGB').resize((960,544))
    for y,rgb in [(390,(243,234,154)),(541,(205,175,43))]:
        for x in [365,484,650]:
            if any(abs(a-b)>15 for a,b in zip(im.getpixel((x,y)),rgb)):
                return False
    return True


def digest(block):
    return hashlib.sha256(universal_match.normalize(block.text).encode()).hexdigest()


def chapter(run,cap,deadline):
    """Use hook text for identity, two frames of the panel for the transition."""
    refs=list(json.loads((Path(__file__).parent/'pilot/PCSG00648-dialogue.json').read_text()).values())
    work=run.out/'work'
    retries=last=streak=0
    checkpoint=0
    changed=time.monotonic()
    while time.monotonic()<deadline:
        seq,block=event(work)
        now=time.monotonic()
        if seq!=last:
            last,changed,retries,streak=seq,now,0,0
        if block.channel!='tsuki' or not block.text.strip() or now-changed>16:
            break
        frame=cap.grab()
        if digest(block)==refs[checkpoint]:
            streak=streak+1 if lower_panel(frame) else 0
            if streak>=2 and now-changed>=1.8:
                name=f'chapter-{checkpoint+1:02d}'
                frame.save(run.out/f'{name}.png')
                run.event('verified',name=name,seq=seq,channel=block.channel)
                checkpoint+=1
                if checkpoint==len(refs):
                    return
                run.tap('circle',name)
                time.sleep(.22)
        elif not checkpoint and seq<810 and retries<5:
            streak=streak+1 if novel_screen(frame) else 0
            if streak>=2:
                run.tap('circle','prologue',52)
                streak=0
                retries+=1
                time.sleep(.08)
        time.sleep(.035)
    cap.grab().save(run.out/'stopped.png')
    raise RuntimeError(f'Unexpected screen or deadline after chapter checkpoint {checkpoint}, event #{last}')


def pages(run,cap,deadline,rapid):
    refs=json.loads((Path(__file__).parent/'pilot/PCSG00648-pages.json').read_text())
    work=run.out/'work'
    top=last=streak=taps=0
    started=time.monotonic()
    while time.monotonic()<deadline:
        if not (work/'frame.bin').exists():
            time.sleep(.035)
            continue
        seq,block=event(work)
        if not 1<=seq<=len(refs) or seq>last+1 or block.channel!='tsuki' or digest(block)!=refs[seq-1]:
            break
        if last!=seq:
            started=time.monotonic()
            last,streak,taps=seq,0,0
        im=cap.grab()
        streak=streak+1 if novel_screen(im) else 0
        elapsed=time.monotonic()-started
        if streak>=2 and elapsed>=(.08 if rapid and seq<len(refs) else 2.3):
            if seq!=top:
                im.save(run.out/f'page-{seq:02d}.png',compress_level=1)
                run.event('verified',name=f'page-{seq:02d}',seq=seq,channel=block.channel)
                top=seq
            if seq==len(refs):
                return
            if taps>=4:
                break
            run.tap('circle','paragraph',55)
            taps+=1
            streak=0
            time.sleep(.09)
        if elapsed>8:
            break
        time.sleep(.035)
    cap.grab().save(run.out/'stopped.png')
    raise RuntimeError(f'Unexpected novel page or deadline after #{last}')


def skip_chapter(run,cap,deadline):
    """Skip stops at each scene boundary. Send R only at a known, stable page."""
    root=Path(__file__).parent/'pilot'
    first=json.loads((root/'PCSG00648-pages.json').read_text())[0]
    target=json.loads((root/'PCSG00648-dialogue.json').read_text())['796']
    stops=[first,'a57d60c90bbbf98b57aa37f230a1a8374e73d38c28ab10d3c4819706bde73fa6',
           '6f92b695a65d10e34c33cd134fd0406df84ea0df7cdde6bb9d1a8e64f2ee59b2',target]
    work=run.out/'work'
    for i,expected in enumerate(stops):
        last=None
        started=time.monotonic()
        while time.monotonic()<deadline and time.monotonic()-started<12:
            time.sleep(.05)
            if not (work/'frame.bin').exists():
                continue
            seq,b=event(work)
            if seq!=last:
                last,started=seq,time.monotonic()
                continue
            if time.monotonic()-started<1.3 or b.channel!='tsuki' or digest(b)!=expected:
                continue
            test=lower_panel if expected==target else novel_screen
            im=cap.grab()
            if not test(im) or not test(cap.grab()) or event(work)[0]!=seq:
                continue
            if expected==target:
                return chapter(run,cap,deadline)
            im.save(run.out/f'scene-{i}.png')
            run.tap('r','skip_scene',65)
            break
        else:
            cap.grab().save(run.out/'stopped.png')
            raise RuntimeError(f'Unexpected skip boundary {i}, check skip-all on the isolated profile')


def skip(run,cap,deadline):
    """The caller supplies a skip-all test profile. Never change game settings."""
    root=Path(__file__).parent/'pilot'
    opening=json.loads((root/'PCSG00648-pages.json').read_text())[0]
    refs={v:int(k) for k,v in json.loads((root/'PCSG00648-skip.json').read_text()).items()}
    work=run.out/'work'
    def stop(reason):
        cap.grab().save(run.out/'stopped.png')
        raise RuntimeError(reason)
    def stable():
        return novel_screen(cap.grab()) and novel_screen(cap.grab())
    while time.monotonic()<deadline:
        if (work/'frame.bin').exists() and digest(event(work)[1])==opening and stable():
            break
        time.sleep(.04)
    else:
        stop('Missing opening page')
    time.sleep(1)
    run.tap('r','skip',65)
    limit=min(deadline,time.monotonic()+4)
    while time.monotonic()<limit:
        seq,b=event(work)
        if refs.get(digest(b),0)>=24:
            run.tap('cross','cancel_skip',52)
            break
        time.sleep(.005)
    else:
        stop('Did not reach the skip target. Check skip-all on the isolated profile.')
    previous=None
    while time.monotonic()<deadline:
        time.sleep(2.3)
        seq,b=event(work)
        n=refs.get(digest(b),0)
        if (not stable() or b.channel!='tsuki' or
                (not 24<=n<=27 if previous is None else n!=previous+1)):
            stop('Unexpected stop after R skip')
        cap.grab().save(run.out/f'skip-{n:02d}.png')
        run.event('verified',name=f'skip-{n:02d}',seq=seq,channel=b.channel)
        if n==28:
            return
        previous=n
        run.tap('circle','after_skip',55)
    stop('Skip route timeout')


def audit_skip(records,log):
    import re
    # Group numbers may diverge from paragraph numbers under native skip.
    stops=[(int(r['name'][5:]),r['seq']) for r in records
           if r['event']=='verified' and r['name'].startswith('skip-')]
    if (not stops or not 24<=stops[0][0]<=27 or
            [n for n,_ in stops]!=list(range(stops[0][0],29))):
        raise ValueError('Incomplete R skip route')
    hits={r['seq']:r['hit'] for r in records if r['event']=='hook'}
    timings={}
    for n,seq in stops:
        if hits.get(seq)!=(n!=28) or re.search(rf'hook group {seq} visible true',log):
            raise ValueError(f'Unexpected lookup or solid cover at #{seq}')
        visible=re.findall(rf'page group {seq} visible (\d+) blocks (\d+) elapsed (\d+) ms',log)
        wanted=(str(seq),str(n-22)) if n<28 else ('0','0')
        if not visible or visible[-1][:2]!=wanted:
            raise ValueError(f'Unexpected page after skip at #{seq}')
        if n<28:
            if not re.search(rf'glyph group {seq} hidden \d+ letters \d+ complete true',log):
                raise ValueError(f'Incomplete hiding after skip at #{seq}')
            timings[seq]=int(next(ms for v,c,ms in visible if (v,c)==wanted))
    return timings


def audit(folder,kind):
    """Compare the trace to the controlled test databases, independently of the route."""
    import re
    chapter_mode=kind in ('chapter','skip-chapter')
    count=15 if chapter_mode else 12
    records=[json.loads(s) for s in (folder/'events.jsonl').read_text(encoding='utf8').splitlines()]
    if kind=='skip':
        return audit_skip(records,(folder/'vita3k.log').read_text(encoding='utf8',errors='replace'))
    ids=[r['seq'] for r in records if r['event']=='verified' and
         r['name'].startswith('chapter-' if chapter_mode else 'page-')]
    if len(set(ids))!=count:
        raise ValueError('Incomplete text checks')
    hit={r['seq'] for r in records if r['event']=='hook' and r['hit']}
    expected={s for i,s in enumerate(ids,1) if i not in ((3,6,13,15) if chapter_mode else (12,))}
    if hit!=expected:
        raise ValueError(f'Unexpected translation keys at groups {sorted(hit^expected)}')
    log=(folder/'vita3k.log').read_text(encoding='utf8',errors='replace')
    complete=set(map(int,re.findall(r'glyph group (\d+) hidden \d+ letters \d+ complete true',log)))
    if complete!=expected:
        raise ValueError(f'Incomplete glyph checks at groups {sorted(complete^expected)}')
    if re.search(r'hook group \d+ visible true',log):
        raise ValueError('Unexpected solid cover fallback')
    timings={}
    for match in re.finditer(r'page group (\d+) visible (\d+) blocks (\d+) elapsed (\d+) ms',log):
        seq,visible,blocks,elapsed=map(int,match.groups())
        if not visible:
            continue
        if visible!=seq or seq not in expected:
            raise ValueError(f'Unexpected visible group {visible} at #{seq}')
        index=ids.index(seq)
        wanted=1 if chapter_mode else index+1 if index<4 else index-3 if index<9 else index-8
        if blocks!=wanted:
            raise ValueError(f'Expected {wanted} paragraphs at #{seq}, got {blocks}')
        timings.setdefault(seq,elapsed)
    if set(timings)!=expected:
        raise ValueError('Missing page display record')
    return timings
