"""Group aligned GXM quads and match only complete, unambiguous text blocks."""
from collections import defaultdict
from dataclasses import dataclass, field
import math
import re
import struct
import subprocess
import sys
import time
import unicodedata

from PIL import Image, ImageOps, ImageStat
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


def normalize(text):
    return ''.join(unicodedata.normalize('NFKC',text).split()).replace('...', '…')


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
    if len(data)>=24 and struct.unpack_from('<I',data,4)[0]==0xffffffff:
        seq,_,x,y,w,h=struct.unpack_from('<6I',data)
        if not (32<=w<=960-x and 24<=h<=544-y and len(data)==24+w*h):
            raise ValueError('Invalid screen region')
        return seq,[ScreenRegion((x,y,w,h),Image.frombytes('L',(w,h),data[24:]))]
    seq,draws=read_frame(data)
    return seq,blocks(draws)


class Index:
    def __init__(self,mapping):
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
            if zh and 8<=len(src)<=100:
                self.by_pattern[pattern(src)].append(src)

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
    def __init__(self,index,ocr):
        self.index=index
        self.ocr=ocr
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

    def recognize(self,block):
        if isinstance(block,ScreenRegion):
            return self.screen_text(block.image)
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
        text=' '.join(zh for _,zh in parts)
        complete=all(zh for _,zh in parts) and len(text)<=96
        return ' '.join(src for src,_ in parts),text if complete else ''

    def screen_text(self,image):
        # No individual glyph IDs here, so do not guess by repetition pattern.
        low,high=image.getextrema()
        if high-low<32:
            return '',''
        if ImageStat.Stat(image).median[0]<(high+low)/2:
            image=ImageOps.invert(image)
        image=ImageOps.autocontrast(image)
        best=''
        for factor in (2,1):
            work=image.resize((factor*image.width,factor*image.height))
            raw=self.ocr.recognize(ImageOps.expand(work,12,255))
            if len(raw)>len(best):
                best=raw
            src=screen_key(raw)
            zh=self.index.screen.get(src)
            if zh and len(src)>=2 and any(c.isalpha() for c in src):
                return raw,zh
        return best,''


def respond(folder,seq,serial,block,zh):
    slots=block.slots
    values=[seq,serial,2 if zh else 1,*block.rect,len(slots),*slots,len(zh),*map(ord,zh)]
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


def watch(folder,reader,inspect,running,selected=0):
    path=folder/'frame.bin'
    last=None
    serial=seq=0
    previous=None
    next_send=0
    candidates=[]
    reply=None
    while running():
        time.sleep(.005)
        choice=selection() if inspect else None
        try:
            stamp=path.stat().st_mtime_ns
            if stamp!=last:
                seq,candidates=decode_candidates(path.read_bytes())
                last=stamp
                reply=None
                if choice is None:
                    choice=selected
            if choice is not None and candidates:
                selected=choice
                if selected>=len(candidates):
                    reply=None
                    continue
                block=candidates[selected]
                reply=None
                if inspect:
                    print(f'#{seq} 区域 {selected+1}/{len(candidates)}  {block.rect}',flush=True)
                    reply=block,''
                if reader:
                    try:
                        src,zh=reader.recognize(block)
                    except (OSError,RuntimeError) as error:
                        print(f'日语 OCR 不可用，仅高亮候选区域。{error}',file=sys.stderr)
                        reader=None
                        inspect=True
                        reply=block,''
                        continue
                    if (src,zh)!=previous or inspect:
                        print(f'#{seq} {src}  →  {zh or "保留原文"}',flush=True)
                        previous=src,zh
                    if zh and not inspect:
                        reply=block,zh
                next_send=0
            if reply and time.monotonic()>=next_send:
                serial+=1
                respond(folder,seq,serial,*reply)
                next_send=time.monotonic()+.45
        except (FileNotFoundError,PermissionError):
            # A Windows reader may briefly prevent atomic replacement.
            continue


def run(title,folder,env,args):
    mapping=capture.translations(args.db or database(title))
    inspect=args.inspect or not mapping
    if args.screen:
        print('画面识别模式，F8 调整遮罩范围。' + ('观察模式，仅高亮。' if inspect else '命中时请开启随字幕遮罩。'))
    elif inspect:
        print('观察模式，只高亮，不隐藏原文。切回控制台按 1–9 选择区域。')
    print(f'Universal  {title}  译文 {len(mapping)} 条  F8 微调字幕',flush=True)
    ocr=JapaneseOCR()
    reader=Recognizer(Index(mapping),ocr)
    child=subprocess.Popen([EXE,'--frontend','sdl','-r',title],cwd=EXE.parent,env=env)
    try:
        # Start the language engine during boot, before the first line of dialogue.
        try:
            ocr.recognize(Image.new('L',(96,48),255))
        except (OSError,RuntimeError) as error:
            print(f'日语 OCR 不可用，仅高亮候选区域。{error}',file=sys.stderr)
            reader=None
            inspect=True
        watch(folder,reader,inspect,lambda: child.poll() is None,args.region-1)
    except (OSError,RuntimeError,ValueError) as error:
        print(f'识别停止，保留原文。{error}',file=sys.stderr)
    finally:
        ocr.close()
        child.wait()
    return child.returncode
