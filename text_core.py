"""Text candidates from LV1 emulator streams. Pure, offline and engine-independent."""
from collections import Counter, OrderedDict
from dataclasses import dataclass
import re

JP = re.compile(r'[\u3041-\u3096\u30a1-\u30fa\u3400-\u9fff]')
API = re.compile(r'[a-zA-Z0-9_]{1,64}')


@dataclass(frozen=True)
class Candidate:
    ms: int
    thread: int
    api: str
    encoding: str
    text: str


def decode(raw):
    for codec in ('utf-8', 'cp932'):
        try:
            value = raw.decode(codec)
        except UnicodeDecodeError:
            continue
        if any(not c.isprintable() and c not in '\r\n\t\u3000' for c in value):
            continue
        return codec, ' '.join(value.split())
    return '', ''


class Streams:
    def __init__(self, emit, gap=220, dedup=1800):
        self.emit = emit
        self.gap, self.dedup = gap, dedup
        self.pending = {}
        self.last = OrderedDict()
        self.stats = Counter()
        self.apis = Counter()
        self.now = 0

    def _emit(self, key):
        event = self.pending.pop(key)
        text = event.text.strip()
        if len(JP.findall(text)) < 2 or len(text) > 512:
            self.stats['filtered'] += 1
            return
        # Suppress the same text passing through both length and copy routines.
        if event.ms - self.last.get(text, -self.dedup) < self.dedup:
            if event.api == 'ocr':
                self.last[text] = event.ms
                self.last.move_to_end(text)
            self.stats['duplicates'] += 1
            return
        self.last[text] = event.ms
        self.last.move_to_end(text)
        if len(self.last) > 256:
            self.last.popitem(last=False)
        self.stats['candidates'] += 1
        self.emit(event)

    def flush(self, now=None):
        for key, event in list(self.pending.items()):
            if now is None or now - event.ms >= self.gap:
                self._emit(key)

    def feed(self, line):
        if line.startswith('#'):
            for field in line.split():
                name, _, value = field.partition('=')
                if name in ('calls', 'dropped') and value.isdecimal() and len(value) < 20:
                    self.stats[name] = int(value)
            return
        try:
            fields = line.rstrip('\r\n').split('\t')
            if len(fields) == 5:  # Historic Alice test traces had no timestamps.
                pc, lr, _, size, payload = fields
                api, thread, ms = 'legacy_'+pc, int(lr, 16), self.now + 1
                if 2*int(size) != len(payload):
                    raise ValueError
            else:
                ms, thread, api, payload = fields
                ms, thread = int(ms), int(thread)
            if ms < 0 or not API.fullmatch(api) or not 0 < len(payload) <= 2048:
                raise ValueError
            raw = bytes.fromhex(payload)
            glyph = api.startswith('sceFont')
            if glyph:
                if len(raw) != 2:
                    raise ValueError
                codec, text = 'utf-16-le', raw.decode('utf-16-le')
                if not text.isprintable() and text != '\u3000':
                    raise ValueError
            else:
                codec, text = decode(raw)
        except ValueError:
            self.stats['malformed'] += 1
            return
        self.now = max(self.now, ms)
        self.flush(self.now)
        self.stats['events'] += 1
        self.apis[api] += 1
        if not text or (not glyph and not JP.search(text)):
            self.stats['filtered'] += 1
            return
        key = (thread, api, codec)
        prev = self.pending.get(key)
        if prev:
            if glyph and len(prev.text) < 512:
                text = prev.text + text
            elif not glyph and text.startswith(prev.text):
                self.stats['merged'] += 1
            else:
                self._emit(key)
        if len(self.pending) >= 128 and key not in self.pending:
            self._emit(next(iter(self.pending)))
        self.pending[key] = Candidate(ms, thread, api, codec, text)
