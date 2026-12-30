"""Read-only, game-local dialogue lookup shared by discovery and playback."""
from dataclasses import dataclass
import re
import unicodedata

import live_translation as live


def normalize(text):
    return ''.join(unicodedata.normalize('NFKC',text).split()).replace('...', '…')


# Only remove known formatting. Unknown commands and variables are meaningful.
RUBY=re.compile(r'<([^<>,\n]{1,32}),[ぁ-ヿー]{1,40}>')
FORMAT=re.compile(r'\\[nkx](?![a-zA-Z])|\[(?:/?(?:r|br|wait|color|font)(?:=[#\w]+)?)\]',re.I)
QUOTE=re.compile(r'(?P<name>[\w々ヶ・ー]{1,12})?(?P<line>「[^「」]+」|『[^『』]+』|“[^“”]+”)')
BREAK=re.compile(r'(?<=[。!?」』])|[\r\n]+')
JP=re.compile('[ぁ-ヿ一-鿿々]')
LOOKALIKES=('力カ','口ロ','夕タ','工エ','一ー','二ニ','八ハ','人入','日曰','未末','土士','己已','アァ','ツッ')


def parts(text):
    clean=FORMAT.sub('',RUBY.sub(r'\1',text))
    m=QUOTE.fullmatch(clean)
    if m:
        return m['name'] or '',m['line'][1:-1]
    return '',clean


@dataclass(frozen=True,slots=True)
class Hit:
    text: str
    kind: str
    position: int | None = None


class Library:
    """Only the selected seed participates. Never learn approximate cache keys."""
    def __init__(self,exact,positions,*,ocr=False):
        self.exact=exact
        self.locations={}
        self.aliases={}
        self.endings={}
        self.halves={} if ocr else None
        for raw,pos in positions.items():
            key=normalize(raw)
            if key in exact:
                self.locations[key]=pos if key not in self.locations else None
        for key,pos in self.locations.items():
            speaker,body=parts(key)
            if len(body)<4 or not JP.search(body):
                continue
            if body!=key:
                # Ambiguous aliases never pick a speaker by insertion order.
                self.aliases[body]=key if body not in self.aliases else None
            if ocr and body.endswith(('――','——','。','!','?')) and len(JP.findall(body))>=7:
                stem=body.rstrip('―—。!?')
                self.endings[stem]=body if stem not in self.endings else None
            if ocr and 14<=len(body)<=180:
                for signature in self.signatures(body):
                    bucket=self.halves.setdefault(signature,[])
                    if len(bucket)<33:
                        bucket.append(body)

    @classmethod
    def open(cls,path,engine=''):
        positions={}
        human,machine=live.seed_rows(path,engine,positions)
        from universal_match import Index
        index=Index(human,glyphs=False)
        index.fallback(machine)
        if not any(index.exact.values()):
            raise ValueError('没有可用译文。请检查库格式或翻译器 ID。')
        return cls(index.exact,positions)

    @staticmethod
    def signatures(body):
        half=len(body)//2
        return (len(body),0,body[:half]),(len(body),1,body[half:])

    def one(self,key):
        speaker,body=parts(key)
        # A speakerless quoted line may be a separate database entry as
        # well as the body of several different speakers' translations.
        if not speaker and body in self.aliases and self.aliases[body] is None:
            return None
        if key in self.exact:
            zh=self.exact[key]
            return Hit(zh,'精确',self.locations.get(key)) if zh else None
        if len(body)<4 or not JP.search(body):
            return None
        if body in self.aliases and body in self.exact:
            return None
        source=self.aliases.get(body,body)
        zh=self.exact.get(source)
        if not zh or source not in self.locations:
            return None
        name,_=parts(source)
        if name and speaker and name!=speaker:
            return None
        if name and not speaker:
            m=QUOTE.fullmatch(zh)
            if m and m['name']:
                zh=m['line']
        return Hit(zh,'清洗',self.locations[source])

    def lookup(self,raw):
        key=normalize(raw)
        hit=self.one(key)
        if hit or key in self.exact or not 6<=len(key)<=512:
            return hit
        return self.segment(raw)

    def segment(self,raw,*,ocr=False,previous=None):
        # A single row may span several sentences. Enumerate only punctuation
        # and line boundaries, refusing partial or differently translated paths.
        pieces=[normalize(x) for x in BREAK.split(unicodedata.normalize('NFKC',raw)) if x.strip()]
        if not 2<=len(pieces)<=12:
            return None
        results=set()
        budget=128
        def walk(start,prior,corrected,lines):
            nonlocal budget
            if start==len(pieces):
                if len(lines)>1 and corrected==ocr:
                    results.add(' '.join(lines))
                return
            if len(lines)>=6 or budget<=0 or len(results)>1:
                return
            for end in range(start+1,len(pieces)+1):
                if start==0 and end==len(pieces):
                    continue
                budget-=1
                if budget<=0:
                    return
                part=''.join(pieces[start:end])
                if not JP.search(part):
                    continue
                hit=self.one(part)
                repair=not hit and ocr and not corrected and part not in self.exact
                if repair:
                    hit=self.correct(part,prior)
                if hit:
                    walk(end,hit.position,corrected or repair,lines+[hit.text])
        walk(0,previous,False,[])
        if budget>0 and len(results)==1 and (zh:=live.caption(results.pop())):
            return Hit(zh,'分句纠错' if ocr else '分句')
        return None

    def correct(self,raw,previous=None):
        """Screen OCR only. One confusable character, never a whole-library scan."""
        speaker,body=parts(normalize(raw))
        if self.halves is not None and not speaker and body in self.endings:
            if body in self.exact or body in self.aliases:
                return None
            original=self.endings[body]
            if not original or not (original.endswith(('――','——')) or
                                    (original==body+'。' and len(body)>=14)):
                return None
            hit=self.one(original)
            return Hit(hit.text,'句尾纠错',hit.position) if hit else None
        if self.halves is None or speaker or not 14<=len(body)<=180:
            return None
        options=set()
        for signature in self.signatures(body):
            bucket=self.halves.get(signature,())
            if len(bucket)>32:
                return None
            options.update(bucket)
        nearby=[]
        for candidate in options:
            diff=[(a,b) for a,b in zip(body,candidate) if a!=b]
            if len(diff)<=1:
                nearby.append((candidate,diff))
        if len(nearby)!=1 or not nearby[0][1]:
            return None
        candidate,diff=nearby[0]
        a,b=diff[0]
        if not any(a in pair and b in pair for pair in LOOKALIKES):
            return None
        hit=self.one(candidate)
        if not hit or hit.position is None:
            return None
        consecutive=previous is not None and hit.position==previous+1
        # Require a verified preceding row on shorter lines.
        if not consecutive and len(body)<24:
            return None
        return Hit(hit.text,'连续纠错' if consecutive else 'OCR 纠错',hit.position)

    def correct_block(self,raw,previous=None):
        key=normalize(raw)
        if key in self.exact or len(key)>512:
            return None
        hit=self.correct(key,previous)
        if hit:
            return hit
        return self.segment(raw,ocr=True,previous=previous)

    def score(self,samples):
        """Use independently matched lines. Never predict dialogue by row ID."""
        seen=set()
        previous=None
        streak=longest=ordered=exact=0
        matches={}
        for label,raw in samples.items():
            hit=self.lookup(raw)
            if hit:
                matches[label]=hit
            key=parts(normalize(raw))[1]
            if not hit or len(key)<4 or not JP.search(key):
                streak=0
                previous=None
                continue
            if key in seen:
                continue
            seen.add(key)
            exact+=hit.kind=='精确'
            streak+=1
            longest=max(longest,streak)
            ordered+=previous is not None and hit.position==previous+1
            previous=hit.position
        return (longest,ordered,len(seen),exact),matches
