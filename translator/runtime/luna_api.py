"""Loopback-only transport for QR prefetch and live Universal subtitles."""
from contextlib import closing
import http.client
import json
import re
from urllib.parse import urlencode


def local_server(endpoint):
    if not endpoint:
        return None
    match = re.fullmatch(r'http://(127\.0\.0\.1|localhost|\[::1\]):([0-9]{1,5})/api/translate', endpoint)
    if not match or not 0 < int(match[2]) <= 65535:
        raise ValueError('Expected http://127.0.0.1:PORT/api/translate on the local computer')
    return ('::1' if match[1] == '[::1]' else '127.0.0.1', int(match[2]))


def _get(server, path, timeout):
    # Direct connection; no system proxies, cookies, or redirect handling.
    with closing(http.client.HTTPConnection(*server, timeout=timeout)) as conn:
        conn.request('GET', path)
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError('HTTP status')
        raw = response.read(65537)
        if len(raw) > 65536:
            raise ValueError('oversize response')
    return json.loads(raw.decode('utf-8'))


def translators(endpoint):
    server=local_server(endpoint)
    if not server:
        raise ValueError('Missing Luna endpoint')
    items=_get(server,'/api/list/translator',3)
    if not isinstance(items,list):
        raise ValueError('Invalid translator list')
    return [(item['id'],item['name']) for item in items if isinstance(item,dict)
            and isinstance(item.get('id'),str) and isinstance(item.get('name'),str)]


def request_translation(server, text, engine, timeout):
    """Shared Luna HTTP transport. Each consumer validates its own display format."""
    query = {'text': text}
    if engine:
        query['id'] = engine
    obj = _get(server,'/api/translate?' + urlencode(query),timeout)
    if not isinstance(obj, dict) or obj.get('error') or (engine and obj.get('id', engine) != engine):
        raise ValueError('translator unavailable')
    result = obj.get('result')
    if not isinstance(result, str) or not result.strip():
        raise ValueError('empty translation')
    return obj.get('id') or engine, result
