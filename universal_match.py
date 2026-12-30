"""Group aligned GXM quads and match only complete, unambiguous text blocks."""
from collections import defaultdict
from dataclasses import dataclass, field
import math
import re
import sqlite3
import struct
import subprocess
import sys
import time
from pretranslation import Library, normalize

from PIL import Image, ImageOps, ImageStat
import luna_hook
import luna_registry
import hook_layout
import live_translation as live
from universal import EXE, JapaneseOCR, capture, database, read_frame


def position(d):
    # Sprite uniforms often carry a pixel rect (x, y, width, height).
    u=d.uniform
    for i in range(len(u)-3):
        x,y,w,h=u[i:i+4]
        if w==d.w and h==d.h and 0<=x<=960-w and 0<=y<=544-h:
            return round(x),round(y),d.w,d.h
    # Normalized screen-space quads. Require a horizontal edge from vertex 0.
    v=d.vertices
    x,y=v[0]*960,v[1]*544
    if not (math.isfinite(x) and math.isfinite(y) and 0<=x<960 and 0<=y<544):
        return None
    for stride in (9,4,5,6,8):
        w=(v[stride]-v[0])*960
        if .25*d.w<=w<=1.5*d.w and abs(v[stride+1]-v[1])<.0001:
            h=round(w*d.h/d.w)
            if x+w<=961 and y+h<=545:
                return round(x),round(y),round(w),h
    return None


@dataclass
class Glyph:
    x: int
    y: int
    w: int
    h: int
    draw: object
    slots: list = field(default_factory=list)

    @property
    def key(self):
        return self.draw.pipeline,self.draw.mask


@dataclass
class Block:
    rows: list
    ruby: list = field(default_factory=list)
    row_sources: tuple = ()

    @property
    def glyphs(self):
        return [g for row in self.rows for g in row]

    @property
    def slots(self):
        return sorted(s for g in self.glyphs+self.ruby for s in g.slots)

    @property
    def rect(self):
        gs=self.glyphs
        x,y=min(g.x for g in gs),min(g.y for g in gs)
        right=min(960,max(g.x+g.w for g in gs))
        bottom=min(544,max(g.y+g.h for g in gs))
        return x,y,right-x,bottom-y


def blocks(draws):
    groups=defaultdict(list)
    for d in draws:
        pos=position(d)
        if not pos or not any(d.mask):
            continue
        x,y,w,h=pos
        # Bitmap bounds may differ slightly across kanji and kana.
        family=d.pipeline[2:]
        group=next((a for (f,_,height),a in groups.items()
                    if f==family and abs(height-h)<=2),None)
        if group is None:
            group=groups[family,w,h]
        # A glyph may be drawn several times for an outline and a shadow.
        for g in reversed(group):
            if abs(x-g.x)<=3 and abs(y-g.y)<=3 and g.draw.mask==d.mask:
                g.x,g.y=min(x,g.x),min(y,g.y)
                g.slots.append(d.slot)
                break
        else:
            group.append(Glyph(*pos,d,[d.slot]))

    result=[]
    for (_,w,h),group in groups.items():
        rows=[]
        for g in sorted(group,key=lambda g:(g.y,g.x)):
            if not rows or g.y-rows[-1][0].y>max(2,h*.13):
                rows.append([])
            rows[-1].append(g)
        candidates=[]
        for row in rows:
            runs=[]
            for g in sorted(row,key=lambda g:g.x):
                if not runs or not .3*h<=g.x-runs[-1][-1].x<=2.55*h:
                    runs.append([])
                runs[-1].append(g)
            for run in runs:
                first=run[0]
                for b in reversed(candidates):
                    prev=b.rows[-1][0]
                    if (.72*h<=first.y-prev.y<=3.1*h and
                            abs(first.x-b.rows[0][0].x)<=1.6*h):
                        b.rows.append(run)
                        break
                else:
                    candidates.append(Block([run]))
        result.extend(b for b in candidates if len(b.glyphs)>=2 and h>=12)
    # Tiny reading aids just above the text belong to its suppression set,
    # never to the OCR line. Keep adjacent name plates independent.
    for b in result:
        for (_,w,h),group in groups.items():
            if w>.62*b.rows[0][0].w:
                continue
            for g in group:
                if any(g.draw.pipeline[2:]==r[0].draw.pipeline[2:] and
                       r[0].x<=g.x<=r[-1].x+r[-1].w and
                       .22*r[0].h<=r[0].y-g.y<=.75*r[0].h for r in b.rows):
                    b.ruby.append(g)
    return sorted(result,key=lambda b:-len(b.glyphs))


def strip(glyphs,scale=2):
    # Keep bitmap resolution independent of the source window's zoom level.
    w,h=max(g.draw.w for g in glyphs),max(g.draw.h for g in glyphs)
    image=Image.new('L',(w*len(glyphs)+32,h+32),255)
    peak=max(max(g.draw.mask) for g in glyphs) or 1
    lut=[255-min(255,i*255//peak) for i in range(256)]
    for i,g in enumerate(glyphs):
        image.paste(g.draw.image().point(lut),(16+i*w,16))
    if scale>1 and image.width*scale<=4000:
        image=image.resize((image.width*scale,image.height*scale))
    return image


def screen_key(text):
    # Japanese OCR commonly splits a single ellipsis into two or three dots.
    return re.sub(r'[.…・]{2,}|・$', '…', normalize(text))


def pattern(items):
    ids={}
    return tuple(ids.setdefault(k,len(ids)) for k in items)


@dataclass
class ScreenRegion:
    rect: tuple
    image: Image.Image
    slots: tuple = ()


def decode_candidates(data):
    if len(data)>=8 and struct.unpack_from('<I',data,4)[0]==luna_hook.TAG:
        seq,line=luna_hook.decode_event(data)
        return seq,[line]
    if len(data)>=24 and struct.unpack_from('<I',data,4)[0]==0xffffffff:
        seq,_,x,y,w,h=struct.unpack_from('<6I',data)
        if not (32<=w<=960-x and 24<=h<=544-y and len(data)==24+w*h):
            raise ValueError('Invalid screen region')
        return seq,[ScreenRegion((x,y,w,h),Image.frombytes('L',(w,h),data[24:]))]
    seq,draws=read_frame(data)
    return seq,blocks(draws)


class Index:
    def __init__(self,mapping,*,glyphs=True):
        self.exact={}
        self.by_pattern=defaultdict(list)
        self.screen={}
        for source,translation in mapping.items():
            if not isinstance(source,str):
                continue
            src=normalize(source)
            zh=' '.join(translation.split())
            if not src or not zh or len(zh)>96 or not zh.isprintable():
                continue
            if self.exact.setdefault(src,zh)!=zh:
                self.exact[src]=None
        for src,zh in self.exact.items():
            key=screen_key(src)
            if self.screen.setdefault(key,zh)!=zh:
                self.screen[key]=None
            if glyphs and zh and 8<=len(src)<=100:
                self.by_pattern[pattern(src)].append(src)

    def fallback(self,mapping):
        # Never resolve a conflicting human key using a machine translation.
        if not mapping:
            return
        lower=Index(mapping,glyphs=False)
        for src,zh in lower.exact.items():
            if src in self.exact:
                continue
            self.exact[src]=zh
            key=screen_key(src)
            self.screen.setdefault(key,lower.screen[key])

    def match(self,keys,ocr,known):
        text=normalize(ocr)
        p=pattern(keys)
        if not text or not any(c.isalpha() for c in text):
            return None
        if self.exact.get(text) and p==pattern(text) and all(
                known.get(k,c)==c for k,c in zip(keys,text)):
            return text,self.exact[text]
        if text in self.exact:
            return None
        n=len(keys)
        if n<8:
            return None
        # OCR can drop a whole run of punctuation. Accept only when the
        # complete repetition pattern is unique and all letters agree.
        bucket=self.by_pattern.get(p,())
        if len(bucket)==1 and n-len(set(p))>=2:
            src=bucket[0]
            letters=''.join(c for c in text if c.isalnum())
            if (len(letters)>=3 and letters==''.join(c for c in src if c.isalnum())
                    and all(known.get(k,c)==c for k,c in zip(keys,src))):
                return src,self.exact[src]
        if abs(n-len(text))>2:
            return None
        # The database must agree with the actual repeated glyphs as well
        # as the OCR. An almost equally good alternative vetoes a correction.
        from difflib import SequenceMatcher
        best=runner=0
        winner=None
        for src in bucket:
            if any(known.get(k,c)!=c for k,c in zip(keys,src)):
                continue
            if len(set(src).intersection(text))<len(set(text))-(n//7+1):
                continue
            if n==len(text):
                score=sum(a==b for a,b in zip(src,text))/n
                if score<.7 and n>=12:
                    score=SequenceMatcher(None,src,text,autojunk=False).ratio()
            else:
                score=SequenceMatcher(None,src,text,autojunk=False).ratio()
            if score>best:
                runner,best,winner=best,score,src
            else:
                runner=max(score,runner)
        if best>=.86 and best-runner>=.08:
            return winner,self.exact[winner]
        return None


class Recognizer:
    """One game per process. Learn only confirmed, position-aligned glyphs."""
    def __init__(self,index,ocr,client=None,library=None):
        self.index=index
        self.library=library
        self.fragment=None
        self.previous_row=None
        self.match_kind=''
        self.ocr=ocr
        self.client=client
        self.known={}
        self.cache={}

    def line(self,glyphs):
        keys=tuple(g.key for g in glyphs)
        if keys in self.cache:
            return self.cache[keys]
        raw=''.join(self.known.get(k,'') for k in keys)
        hit=None
        if len(raw)==len(keys) and self.index.exact.get(raw):
            hit=(raw,self.index.exact[raw])
        if not hit:
            for scale in ((3,2,1) if len(keys)<=6 else (2,1)):
                raw=self.ocr.recognize(strip(glyphs,scale))
                hit=self.index.match(keys,raw,self.known)
                if hit:
                    break
        if hit and normalize(raw)==hit[0]:
            self.known.update(zip(keys,hit[0]))
            if len(self.cache)>=256:
                self.cache.pop(next(iter(self.cache)))
            self.cache[keys]=hit
        return hit or (raw,'')

    def direct(self,text):
        if self.library:
            hit=self.library.lookup(text)
            return hit.text if hit else ''
        return self.index.exact.get(normalize(text)) or ''

    def recognize(self,block):
        self.match_kind=''
        if isinstance(block,luna_hook.HookLine):
            if not self.library:
                return block.text,self.direct(block.text)
            hit=self.library.lookup(block.text)
            prior,self.fragment=self.fragment,None
            now=time.monotonic()
            if not hit and block.text and normalize(block.text) not in self.index.exact:
                if (prior and prior[0]==block.channel and now-prior[1]<.8 and
                        not block.text.startswith(prior[2]) and len(normalize(block.text))>=2):
                    joined=self.library.one(normalize(prior[2]+block.text))
                    if joined:
                        self.match_kind='合句'
                        return block.text,joined.text
                if len(block.text)<=256 and not block.text.rstrip().endswith(('。','！','？','」','』')):
                    self.fragment=block.channel,now,block.text
            if hit:
                self.match_kind=hit.kind
            return block.text,hit.text if hit else ''
        if isinstance(block,ScreenRegion):
            return self.screen_text(block.image)
        block.row_sources=()
        gs=block.glyphs
        if len(gs)>110:
            return '',''
        # Try the complete paragraph, then individually translated lines.
        if max(g.draw.w for g in gs)*len(gs)<=3968:
            src,zh=self.line(gs)
            if zh or len(block.rows)==1:
                return src,zh
        parts=[]
        for row in block.rows:
            if max(g.draw.w for g in row)*len(row)>3968:
                return '',''
            parts.append(self.line(row))
        block.row_sources=tuple(normalize(src) for src,_ in parts)
        text=' '.join(zh for _,zh in parts)
        complete=all(zh for _,zh in parts) and len(text)<=96
        return ' '.join(src for src,_ in parts),text if complete else ''

    def screen_text(self,image):
        # No individual glyph IDs here, so do not guess by repetition pattern.
        self.match_kind=''
        previous,self.previous_row=self.previous_row,None
        low,high=image.getextrema()
        if high-low<32:
            return '',''
        if ImageStat.Stat(image).median[0]<(high+low)/2:
            image=ImageOps.invert(image)
        image=ImageOps.autocontrast(image)
        best=''
        readings=[]
        for factor in (2,1):
            work=image.resize((factor*image.width,factor*image.height))
            raw=self.ocr.recognize(ImageOps.expand(work,12,255))
            readings.append(raw)
            if len(raw)>len(best):
                best=raw
            src=screen_key(raw)
            zh=self.index.screen.get(src)
            if zh and len(src)>=2 and any(c.isalpha() for c in src):
                if self.library:
                    self.previous_row=self.library.locations.get(normalize(raw))
                return raw,zh
        if self.library and all(screen_key(raw) not in self.index.screen for raw in readings):
            for correct in (False,True):
                hits={}
                for raw in readings:
                    hit=self.library.correct_block(raw,previous) if correct else self.library.lookup(raw)
                    if hit:
                        hits[hit.text]=(raw,hit)
                if len(hits)>1:
                    break
                if hits:
                    raw,hit=next(iter(hits.values()))
                    self.match_kind=hit.kind
                    if not correct:
                        self.previous_row=hit.position
                    return raw,hit.text
        return best,''


def glyph_pattern(text,paired=False):
    # Use the original code points. NFKC would split ellipses and other
    # compatibility characters that games draw as a single atlas tile.
    if paired:
        # The paired layout draws the full-width indent, plus small ruby
        # tiles above the base text. Keep the lookup string unmodified.
        text=re.sub(r'<([^<>,]+),[^<>,]+>',r'\1',text)
    first={}
    result=[]
    for c in text:
        if c.isspace() and not (paired and c=='　'):
            continue
        result.append(first.setdefault(c,len(result)))
        if len(result)>256:
            return [0]
    return [len(result),*result]


def auto_pattern(text):
    normal=glyph_pattern(text)
    indented=glyph_pattern(text,True)
    return normal+([0] if normal==indented else indented)


def respond(folder,seq,serial,block,zh,hide=False,paired=False,history=()):
    slots=block.slots
    values=[seq,serial,2 if zh else 1,*block.rect,len(slots),*slots,len(zh),*map(ord,zh)]
    if hide:
        auto=getattr(block,'automatic',False)
        values.extend(auto_pattern(block.text) if auto else glyph_pattern(block.text,paired))
        if paired or auto:
            values.append(len(history))
            for src,translation in history:
                values.extend([len(translation),*map(ord,translation)])
                values.extend(auto_pattern(src) if auto else glyph_pattern(src,True))
    temp=folder/'reply.tmp'
    temp.write_text(' '.join(map(str,values)),encoding='ascii')
    temp.replace(folder/'reply.txt')


def selection():
    if sys.stdin and sys.stdin.isatty():
        import msvcrt
        if msvcrt.kbhit():
            key=msvcrt.getwch()
            if key in '123456789':
                return int(key)-1
    return None


def request_key(reader,block,src):
    if not live.translatable(src):
        return None
    key=normalize(src)
    if key in reader.index.exact:
        return None
    if isinstance(block,ScreenRegion):
        if len(key)<2 or screen_key(src) in reader.index.screen:
            return None
    elif isinstance(block,Block):
        # A translation cannot authorize suppression if OCR got the glyphs wrong.
        tiles=[g.key for g in block.glyphs]
        if (len(key)<2 or pattern(tiles)!=pattern(key) or
                any(reader.known.get(k,c)!=c for k,c in zip(tiles,key))):
            return None
        # Never submit a paragraph containing a translated or ambiguous line.
        if len(block.rows)>1 and (len(block.row_sources)!=len(block.rows) or
                any(len(line)!=len(row) or line in reader.index.exact
                    for line,row in zip(block.row_sources,block.rows))):
            return None
    return key


def watch(folder,reader,inspect,running,selected=0,hook=False,interactive=True,on_hook=None,overlay=False,hide=False,paired=False):
    client=reader.client if not inspect and isinstance(reader,Recognizer) else None
    try:
        return _watch(folder,reader,inspect,running,selected,hook,interactive,on_hook,overlay,hide,paired,client)
    finally:
        if client:
            client.close()


def _watch(folder,reader,inspect,running,selected,hook,interactive,on_hook,overlay,hide,paired,client):
    path=folder/'frame.bin'
    last=None
    serial=seq=0
    previous=None
    previous_time=0
    next_send=0
    candidates=[]
    reply=None
    history=[]
    pending=None
    while running():
        time.sleep(.005)
        choice=selection() if interactive and inspect and not hook else None
        try:
            stamp=path.stat().st_mtime_ns
            if stamp!=last:
                seq,candidates=decode_candidates(path.read_bytes())
                if hook!=bool(candidates and isinstance(candidates[0],luna_hook.HookLine)):
                    raise ValueError('取词模式与模拟器不一致，请检查 Universal 构建版本。')
                last=stamp
                reply=None
                pending=None
                history=[]
                if client and not candidates:
                    client.select()
                if choice is None:
                    choice=selected
            if choice is not None and candidates:
                selected=choice
                if selected>=len(candidates):
                    reply=None
                    if client:
                        client.select()
                    continue
                block=candidates[selected]
                reply=None
                history=[]
                if inspect and not hook:
                    print(f'#{seq} 区域 {selected+1}/{len(candidates)}  {block.rect}',flush=True)
                    reply=block,''
                if reader:
                    try:
                        src,zh=reader.recognize(block)
                    except (OSError,RuntimeError) as error:
                        print(f'日语 OCR 不可用，停止识别。{error}',file=sys.stderr)
                        reader=None
                        if client:
                            client.select()
                            client.close()
                            client=None
                        # Only explicit --inspect may have queued a green preview.
                        continue
                    eligible=not inspect and (not hook or block.channel=='text1' or
                                               (overlay and block.channel not in ('text2','choice')))
                    key=request_key(reader,block,src) if client and eligible and not zh else None
                    status=zh or ('等待 Luna' if key else '保留原文')
                    if zh and getattr(reader,'match_kind',''):
                        status=f'[{reader.match_kind}] '+status
                    if hook:
                        now=time.monotonic()
                        duplicate=False
                        if previous and src:
                            channel, prior=previous
                            duplicate=channel==block.channel and (
                                (channel=='kenka' and src in prior) or
                                (src==prior and (channel=='kenka_alt' or now-previous_time<.5)))
                        previous=block.channel,src
                        previous_time=now
                        # Suppress duplicate console lines only. The renderer needs
                        # a fresh sequence even if the same sentence occurs twice.
                        if not duplicate:
                            if on_hook:
                                on_hook(seq,block.channel,bool(src.strip()),bool(zh))
                            message=' '.join(src.split()) or '（空白或解码失败）'
                            print(f'#{seq} {block.channel} {message}  →  {status}',flush=True)
                    elif (src,zh)!=previous or inspect:
                        print(f'#{seq} {src}  →  {status}',flush=True)
                        previous=src,zh
                    if zh and eligible:
                        reply=block,zh
                    if client:
                        client.select(key,src)
                        if key:
                            pending=(seq,block,key)
                            # Supply the source pattern early for typewriter detection.
                            # An empty automatic reply never hides the current text.
                            if hook and hide and block.automatic:
                                reply=block,''
                    if (not inspect and hook and overlay and block.channel not in ('text2','choice')
                            and (block.automatic or (paired and block.channel=='tsuki'))):
                        history=[(s,reader.direct(s)) for s in block.prior]
                        if any(v for _,v in history):
                            reply=block,zh
                next_send=0
            if client:
                for key,source,translated in client.drain():
                    if translated:
                        reader.index.fallback({source:translated})
                        # Only refresh a previous paragraph if this frame listed
                        # it explicitly. The renderer still checks its geometry.
                        if any(normalize(s)==key and not v for s,v in history):
                            history=[(s,reader.direct(s)) for s,_ in history]
                            if not reply:
                                reply=block,''
                            next_send=0
                    # A completed request may populate the cache after a page turn.
                    # Only the currently selected block may publish its caption.
                    if pending and pending[0]==seq and key==pending[2]:
                        current=pending[1]
                        pending=None
                        if translated:
                            zh=reader.index.exact.get(key)
                            if zh:
                                reply=current,zh
                                next_send=0
                                if hook and on_hook:
                                    on_hook(seq,current.channel,True,True)
                                print(f'#{seq} Luna → {zh}',flush=True)
                        elif not any(v for _,v in history):
                            reply=None
            if reply and time.monotonic()>=next_send:
                serial+=1
                respond(folder,seq,serial,*reply,hide=hide,paired=paired,history=history)
                next_send=time.monotonic()+.45
        except (FileNotFoundError,PermissionError):
            # A Windows reader may briefly prevent atomic replacement.
            continue


def setup_reader(title,folder,env,args):
    config=live.Config.from_args(args)
    seed=None if config.mode=='live' else args.db or database(title)
    scope=getattr(args,'hook_scope',None)
    if getattr(args,'manual_hook',None) and not scope:
        raise ValueError('未加载已保存的手调入口，取消启动')
    cache=config.path(getattr(args,'translation_root',capture.LOCAL),title,scope)
    positions={}
    try:
        if seed:
            mapping,machine=live.seed_rows(seed,config.engine,positions)
        else:
            mapping,machine={},{}
    except (OSError,sqlite3.Error) as exc:
        raise ValueError(f'无法读取原译文库 {seed}，请检查文件和表结构。') from exc
    try:
        if config.endpoint:
            live.prepare_cache(cache,seed)
        manual,cached=live.rows(cache,config.engine,own=True)
    except (OSError,sqlite3.Error) as exc:
        print('实时缓存不可用，跳过该缓存。',type(exc).__name__,file=sys.stderr)
        manual,cached={},{}
        cache=None
    screen=getattr(args,'screen',False)
    index=Index(mapping,glyphs=not (args.hook or screen))
    for tier in (manual,machine,cached):
        index.fallback(tier)
    # Empty non-Hook replies draw the green diagnostic rectangle, independently
    # of the F8 cover. An empty library must not enable that diagnostic.
    no_source=not (index.exact or config.endpoint)
    inspect=args.inspect
    auto=getattr(args,'auto_layout',False)
    if auto and (inspect or no_source):
        raise ValueError('--auto-layout 需要可用的本地译文或显式启用 Luna 服务')
    if args.hook:
        generic=getattr(args,'hook_overlay',False)
        inspect=inspect or no_source or (not generic and (title!=luna_hook.ANGELIQUE or 'LUNAVITA_TRIAL' in env or 'LUNAVITA_SITE' in env))
        if inspect:
            env['LUNAVITA_OBSERVE']='1'
        elif generic:
            if not auto:
                hook_layout.initialize(folder,title,args.app_version)
            env['LUNAVITA_HOOK_OVERLAY']='1'
            if getattr(args,'hide_glyphs',False):
                env['LUNAVITA_HIDE_GLYPHS']='1'
                if auto:
                    env['LUNAVITA_AUTO_LAYOUT']='1'
                    print('自动定位与隐字，忽略游戏显示预设、历史框选和纯色遮罩。')
                elif title==luna_hook.TSUKI:
                    env['LUNAVITA_PAIRED_PAGES']='1'
                if not auto:
                    print('优先隐藏 F8 范围内的原文字形，无法确认时按遮罩设置显示。')
        else:
            luna_hook.initial_cover(folder)
        print('LunaHook 直接取词，不启动 OCR。' + ('仅在控制台观察。' if inspect else
              'F8 可调字体与位置偏移。' if auto else '正文命中时显示，F8 调整随字幕遮罩。'))
    elif no_source and not inspect:
        print('没有可用译文，仅记录识别结果。使用 --inspect 可高亮识别区域。')
    elif screen:
        print('画面识别模式，F8 调整遮罩范围。' + ('观察模式，仅高亮。' if inspect else '命中时请开启随字幕遮罩。'))
    elif inspect:
        print('观察模式，只高亮，不隐藏原文。切回控制台按 1–9 选择区域。')
    if config.endpoint and inspect:
        raise ValueError('此入口只观察原文。直接取词翻译请加 --auto-layout 或 --hook-overlay')
    client=live.Client(config,cache) if config.endpoint else None
    if client:
        print('缺译正文将发送至本机 Luna，所选翻译器可能联网。引擎',config.engine or '默认','缓存',cache or '仅内存')
    print(f'Universal  {title}  本地译文 {len(index.exact)} 条  F8 微调字幕',flush=True)
    ocr=None if args.hook else JapaneseOCR()
    library=None
    if positions and not getattr(args,'exact_db',False) and (args.hook or screen):
        library=Library(index.exact,positions,ocr=screen)
        print(f'预翻译辅助匹配  {len(library.locations)} 条  姓名 / 控制码 / 分合句'+
              (' / 画面纠错' if screen else ''),flush=True)
    return Recognizer(index,ocr,client,library),inspect


def run(title,folder,env,args):
    reader,inspect=setup_reader(title,folder,env,args)
    ocr=reader.ocr
    cmd=[EXE,'--frontend','sdl','-r',title,*luna_registry.program_args(title,args)]
    child=subprocess.Popen(cmd,cwd=EXE.parent,env=env)
    try:
        # Start the language engine during boot, before the first line of dialogue.
        try:
            if ocr:
                ocr.recognize(Image.new('L',(96,48),255))
        except (OSError,RuntimeError) as error:
            print(f'日语 OCR 不可用，停止识别。{error}',file=sys.stderr)
            if reader.client:
                reader.client.close()
            reader=None
        watch(folder,reader,inspect,lambda: child.poll() is None,args.region-1,args.hook,overlay=bool(env.get("LUNAVITA_HOOK_OVERLAY")),
              hide=bool(env.get("LUNAVITA_HIDE_GLYPHS")),paired=bool(env.get("LUNAVITA_PAIRED_PAGES")))
    except (OSError,RuntimeError,ValueError) as error:
        print(f'识别停止，保留原文。{error}',file=sys.stderr)
    finally:
        if ocr:
            ocr.close()
        child.wait()
    return child.returncode
