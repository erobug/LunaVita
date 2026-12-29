"""Optional LunaTranslator prefetch for QR builds. Never run on a guest CPU thread.

Only an explicit loopback endpoint enables requests. Luna's selected translator
may itself use a network service. Keep the cache private: it contains text.
"""
from contextlib import closing
from dataclasses import dataclass
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import tempfile
from urllib.parse import urlencode

try:
    from engine.ce_pretrans import _norm_src
except ModuleNotFoundError:
    from ce_pretrans import _norm_src


@dataclass(frozen=True)
class FillResult:
    db_path: Path
    stats: dict


def _server(endpoint):
    if not endpoint:
        return None
    match = re.fullmatch(r'http://(127\.0\.0\.1|localhost|\[::1\]):([0-9]{1,5})/api/translate', endpoint)
    if not match or not 0 < int(match[2]) <= 65535:
        raise ValueError('Expected http://127.0.0.1:PORT/api/translate on the local computer')
    return ('::1' if match[1] == '[::1]' else '127.0.0.1', int(match[2]))


def _translate(server, text, engine, timeout):
    query = {'text': text}
    if engine:
        query['id'] = engine
    # Direct connection; no system proxies, cookies, or redirect handling.
    with closing(http.client.HTTPConnection(*server, timeout=timeout)) as conn:
        conn.request('GET', '/api/translate?' + urlencode(query))
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError('HTTP status')
        raw = response.read(65537)
        if len(raw) > 65536:
            raise ValueError('oversize response')
    obj = json.loads(raw.decode('utf-8'))
    if not isinstance(obj, dict) or obj.get('error') or (engine and obj.get('id', engine) != engine):
        raise ValueError('translator unavailable')
    result = obj.get('result')
    if not isinstance(result, str) or not result.strip():
        raise ValueError('empty translation')
    return _safe_machine_text(result)


def _safe_machine_text(result):
    # No script commands or unsupported GOF code points from machine output.
    if not isinstance(result, str) or not result.strip():
        return None
    result = ' '.join(result.splitlines()).strip()
    if len(result) > 2048 or re.search(r'[\[\]\x00-\x1f\ud800-\udfff\uffff\U00010000-\U0010ffff]', result):
        return None
    return result


def _copy_translations(source, work, key, engine):
    """Preserve valid human entries verbatim, including ids, order and JSON metadata."""
    work.execute('CREATE TABLE artificialtrans(id INTEGER PRIMARY KEY, source TEXT, machineTrans TEXT, origin TEXT)')
    existing = set()
    if source is None:
        return existing, set()
    from_engine = {}
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as db:
        for row in db.execute('SELECT id,source,machineTrans,origin FROM artificialtrans ORDER BY id'):
            try:
                translations = json.loads(row[2])
            except (ValueError, TypeError):
                continue
            if not isinstance(translations, dict) or not isinstance(row[1], str):
                continue
            k = key(row[1])
            human = translations.get('rengong')
            if isinstance(human, str) and human.strip():
                existing.add(k)
                from_engine.pop(k, None)
                work.execute('INSERT INTO artificialtrans VALUES(?,?,?,?)', row)
            elif engine and k not in existing and k not in from_engine:
                machine = _safe_machine_text(translations.get(engine))
                if machine:
                    translations['rengong'] = machine
                    payload = json.dumps(translations, ensure_ascii=False)
                    from_engine[k] = (row[0], row[1], payload, row[3])
    # ce_pretrans takes the first row per key. A later human entry must still
    # win over a machine translation from an earlier row with the same key.
    work.executemany('INSERT INTO artificialtrans VALUES(?,?,?,?)', from_engine.values())
    existing.update(from_engine)
    return existing, set(from_engine)


def fill_missing(sources, db_path, cache_dir, *, endpoint=None, engine=None,
                 limit=32, timeout=5.0, namespace='default', normalize_punct=False,
                 offset=0):
    """Build a private ce_pretrans database from a read-only seed and successful requests.

    Pass already expanded display strings (including any profile-specific speaker
    prefix). db_path may be None to start empty. An explicit engine also enables
    machineTrans[engine] as a fallback for missing human text in the seed. Only
    the private copy promotes this field. Use a namespace per title and
    language. Calls with an identical namespace, seed path, engine and punctuation
    mode reuse prior hits. offset skips that many unique sources; limit caps HTTP
    requests, not cache hits. Repeating a page fetches only outstanding lines.
    Offline builds still include all previously cached translations for this scope.
    """
    server = _server(endpoint)
    if not isinstance(limit, int) or not isinstance(offset, int) or min(limit, offset) < 0:
        raise ValueError('limit and offset must be non-negative integers')
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('timeout must be positive and finite')
    if isinstance(sources, (str, bytes)):
        raise TypeError('sources must be an iterable of strings')
    source = Path(db_path).resolve(strict=True) if db_path else None
    cache_dir = Path(cache_dir).resolve()
    cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    scope = json.dumps([namespace, str(source), engine or '', bool(normalize_punct)])
    prefix = 'luna-' + hashlib.sha256(scope.encode()).hexdigest()[:24]
    cache_path = cache_dir / (prefix + '.cache.sqlite')
    output = cache_dir / (prefix + '.work.sqlite')
    for path in (cache_path, output):
        if path.is_symlink() or (source and path.exists() and path.samefile(source)):
            raise ValueError('Cache files must be private and separate from the source database')

    def key(text):
        return _norm_src(text, normalize_punct)

    unique = {}
    for text in sources:
        if not isinstance(text, str):
            raise TypeError('Each source must be a string')
        if text.strip():
            unique.setdefault(key(text), text)
    stats = dict(unique=len(unique), existing=0, cached=0, requested=0,
                 translated=0, failed=0, remaining=0, error=None)

    # Work in a separate file. A failed generation never partially updates a live build.
    with tempfile.NamedTemporaryFile(dir=cache_dir, prefix=prefix, suffix='.tmp', delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        with closing(sqlite3.connect(temp)) as work, closing(sqlite3.connect(cache_path)) as cache:
            existing, from_engine = _copy_translations(source, work, key, engine)
            cache.execute('CREATE TABLE IF NOT EXISTS hits(k TEXT PRIMARY KEY, source TEXT, translation TEXT)')
            cached = {k for k, in cache.execute('SELECT k FROM hits')}
            stats['existing'] = len(existing.intersection(unique))
            stats['seed_engine'] = len(from_engine & unique.keys())
            stats['cached'] = len(cached.intersection(unique) - existing)
            for i, (k, text) in enumerate(unique.items()):
                if not server or stats['requested'] >= limit:
                    break
                if i < offset or k in existing or k in cached:
                    continue
                stats['requested'] += 1
                try:
                    result = _translate(server, text, engine, timeout)
                except (OSError, http.client.HTTPException, ValueError, RecursionError) as exc:
                    # Don't expose text or URLs in the status. One outage costs one timeout.
                    stats['error'] = type(exc).__name__
                    stats['failed'] += 1
                    break
                if result is None:
                    stats['failed'] += 1
                    continue
                with cache:
                    cache.execute('INSERT OR IGNORE INTO hits VALUES(?,?,?)', (k, text, result))
                stats['translated'] += 1
            for k, text, result in cache.execute('SELECT k,source,translation FROM hits ORDER BY rowid'):
                if k not in existing:
                    payload = json.dumps({'rengong': result}, ensure_ascii=False)
                    work.execute('INSERT INTO artificialtrans(source,machineTrans,origin) VALUES(?,?,?)',
                                 (text, payload, text))
            work.commit()
        temp.replace(output)
    finally:
        if temp.exists():
            os.unlink(temp)
    stats['remaining'] = len(unique) - stats['existing'] - stats['cached'] - stats['translated']
    return FillResult(output, stats)
