"""Unit tests using synthetic text and ephemeral local HTTP servers only."""
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.ce_pretrans import load_rows
from runtime.luna_fill import fill_missing


@contextmanager
def fake_luna(replies):
    queries = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            uri = urlsplit(self.path)
            queries.append((uri.path, parse_qs(uri.query)))
            reply = replies.pop(0) if replies else {}
            if reply == 'redirect':
                self.send_response(302)
                self.send_header('Location', '/fake-redirect')
            else:
                self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(reply).encode())

        def log_message(self, *args):
            pass

    with HTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        try:
            yield 'http://127.0.0.1:%s/api/translate' % server.server_port, queries
        finally:
            server.shutdown()
            thread.join()


class LunaFillTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / 'work'
        self.db = Path(tmp.name) / 'base.sqlite'
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('CREATE TABLE artificialtrans(id INTEGER PRIMARY KEY,source TEXT,machineTrans TEXT,origin TEXT)')
            db.executemany('INSERT INTO artificialtrans VALUES(?,?,?,?)', [
                (4, '朝 ！', '{"rengong":"早！","extra":true}', 'original'),
                (5, '昼', '{"rengong":""}', 'empty'),
                (6, '夜', 'bad json', 'invalid'),
            ])
            db.commit()

    def test_paginate_and_cache_preserve_input(self):
        before = self.db.read_bytes()
        seeds = ['朝!', '昼', '昼　', '夜 &+?', '夜', ' ']
        opts = dict(engine='test engine', limit=1, namespace='game/zh', normalize_punct=True)
        with fake_luna([{'id': 'test engine', 'result': '中午'}, {'result': '晚上'}]) as (endpoint, calls):
            first = fill_missing(seeds, self.db, self.cache, endpoint=endpoint, **opts)
            self.assertEqual((first.stats['unique'], first.stats['existing'], first.stats['remaining']), (4, 1, 2))
            second = fill_missing(seeds, self.db, self.cache, endpoint=endpoint, **opts)
            self.assertEqual((second.stats['cached'], second.stats['translated']), (1, 1))
            self.assertEqual(calls, [('/api/translate', {'text': [s], 'id': ['test engine']})
                                     for s in ['昼', '夜 &+?']])
        offline = fill_missing(seeds, self.db, self.cache, **opts)
        self.assertEqual((offline.stats['requested'], offline.stats['cached']), (0, 2))
        self.assertEqual(offline.db_path.parent, self.cache.resolve())
        rows, mapping, _ = load_rows(offline.db_path, normalize_punct=True)
        self.assertEqual(rows[0], (4, '朝 ！', '{"rengong":"早！","extra":true}', 'original'))
        self.assertEqual(mapping['昼'][1], '中午')
        self.assertEqual(mapping['夜&+?'][1], '晚上')
        self.assertEqual(self.db.read_bytes(), before)
        isolated = fill_missing(seeds, self.db, self.cache, namespace='another')
        self.assertEqual(isolated.stats['cached'], 0)

    def test_human_edit_has_priority_over_previous_hit(self):
        with fake_luna([{'result': '机翻'}]) as (endpoint, calls):
            fill_missing(['夜'], self.db, self.cache, endpoint=endpoint)
            with closing(sqlite3.connect(self.db)) as db:
                db.execute('UPDATE artificialtrans SET machineTrans=? WHERE id=6', ('{"rengong":"人工修正"}',))
                db.commit()
            revised = fill_missing(['夜'], self.db, self.cache, endpoint=endpoint)
            self.assertEqual(len(calls), 1)
            self.assertEqual(load_rows(revised.db_path)[1]['夜'], (6, '人工修正'))

    def test_local_engine_explicit_only_and_never_above_human(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.executemany('INSERT INTO artificialtrans VALUES(?,?,?,?)', [
                (7, '昼', '{"rengong":" ","test":"中午","alt":"正午"}', 'from-cache'),
                (8, '夕', '{"test":"傍晚"}', 'from-cache'),
                (9, '夜', '{"test":"机翻"}', 'from-cache'),
                (10, ' 夜', '{"rengong":"夜里","test":"其他"}', 'manual'),
                (11, '危', '{"test":"[jump]"}', 'unsafe'),
            ])
            db.commit()
        before = self.db.read_bytes()
        lines = ['昼', '夕', '夜']
        default = fill_missing(lines, self.db, self.cache)
        self.assertEqual(default.stats['existing'], 1)
        self.assertNotIn('昼', load_rows(default.db_path)[1])
        with fake_luna([]) as (endpoint, calls):
            result = fill_missing(lines, self.db, self.cache, engine='test', endpoint=endpoint)
            self.assertEqual(calls, [])
        rows, mapping, _ = load_rows(result.db_path)
        self.assertEqual(result.stats['existing'], 3)
        self.assertEqual(result.stats['seed_engine'], 2)
        self.assertEqual(mapping['昼'], (7, '中午'))
        self.assertEqual(mapping['夕'], (8, '傍晚'))
        self.assertEqual(mapping['夜'], (10, '夜里'))
        self.assertNotIn('危', mapping)
        self.assertEqual(json.loads(next(row[2] for row in rows if row[0] == 7))['alt'], '正午')
        self.assertEqual(self.db.read_bytes(), before)

    def test_empty_seed_and_failure_fallback(self):
        with fake_luna([{'result': '有效'}, {'error': 'translator failed'}]) as (endpoint, calls):
            result = fill_missing(['一', '二', '三', '四'], None, self.cache, endpoint=endpoint, offset=1)
            self.assertEqual(len(calls), 2)
            self.assertEqual(result.stats['failed'], 1)
            self.assertEqual(result.stats['remaining'], 3)
            self.assertEqual(load_rows(result.db_path)[1], {'二': (1, '有效')})
        offline = fill_missing(['二', '三', '四'], None, self.cache, endpoint=endpoint, timeout=0.3)
        self.assertEqual(offline.stats['requested'], 1)
        self.assertEqual(offline.stats['cached'], 1)
        self.assertEqual(load_rows(offline.db_path)[1]['二'][1], '有效')

    def test_local_only_no_redirect_or_script_injection(self):
        for endpoint in ['http://example.invalid:1/api/translate', 'http://localhost:1@host:2/api/translate',
                         'http://127.0.0.1:1/api/textinput', 'http://127.0.0.1:65536/api/translate']:
            with self.assertRaises(ValueError):
                fill_missing(['一'], None, self.cache, endpoint=endpoint)
        with fake_luna([{'result': '[jump]'}, 'redirect']) as (endpoint, calls):
            result = fill_missing(['一', '二', '三'], None, self.cache, endpoint=endpoint)
            self.assertEqual(len(calls), 2)
            self.assertEqual(result.stats['failed'], 2)
            self.assertEqual(load_rows(result.db_path)[1], {})

    def test_invalid_seed_does_not_truncate_previous_snapshot(self):
        result = fill_missing([], self.db, self.cache)
        before = result.db_path.read_bytes()
        self.db.write_bytes(b'invalid database')
        with self.assertRaises(sqlite3.DatabaseError):
            fill_missing([], self.db, self.cache)
        self.assertEqual(result.db_path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
