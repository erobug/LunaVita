"""Opt-in Luna client for Universal. Never call HTTP from the frame watcher."""
from contextlib import closing
from dataclasses import dataclass
import hashlib
import http.client
import json
import math
import re
import sqlite3
import sys
import threading
import time

from translator.runtime.luna_api import local_server, request_translation


def options(parser):
    parser.add_argument('--exact-db',action='store_true',help='关闭预翻译库的辅助匹配')
    parser.add_argument('--mode', choices=('offline','hybrid','live'), default='offline',
                        help='仅本地 / 本地优先缺译补全 / 不加载预翻译库')
    parser.add_argument('--endpoint', help='显式启用本机 Luna 服务，例如 http://127.0.0.1:12345/api/translate')
    parser.add_argument('--engine', help='Luna 翻译器 ID，留空使用服务默认引擎')
    parser.add_argument('--timeout-luna', type=float, default=8, help='Luna 请求超时秒数，默认 8')


def valid_engine(engine):
    return isinstance(engine,str) and bool(re.fullmatch(r'[\w.\-]{1,100}',engine)) and engine!='rengong'


@dataclass(frozen=True)
class Config:
    mode: str = 'offline'
    endpoint: str = ''
    engine: str = ''
    timeout: float = 8

    def __post_init__(self):
        if self.mode not in ('offline','hybrid','live'):
            raise ValueError('无效翻译模式')
        if (self.mode=='offline' and self.endpoint) or (self.mode!='offline' and not self.endpoint):
            raise ValueError('混合和实时翻译需要 --endpoint 指定本机 Luna 服务，离线模式不可传入地址')
        local_server(self.endpoint)
        if self.engine and not valid_engine(self.engine):
            raise ValueError('请使用 Luna 翻译器 ID，不能写入人工译文字段 rengong')
        if not math.isfinite(self.timeout) or not .1<=self.timeout<=60:
            raise ValueError('Luna 超时范围为 0.1 到 60 秒')

    @classmethod
    def from_args(cls,args):
        config=cls(getattr(args,'mode','offline'),getattr(args,'endpoint',None) or '',
                   getattr(args,'engine',None) or '',getattr(args,'timeout_luna',8))
        if config.mode=='live' and args.db:
            raise ValueError('使用预翻译库请选择 --mode hybrid')
        if config.endpoint and any(getattr(args,f,False) for f in ('inspect','probe','discover','route_only','candidate')):
            raise ValueError('观察、探测和候选试跑不会调用翻译服务，请使用离线模式')
        return config

    def path(self,base,title,hook_scope=None):
        if not re.fullmatch('[A-Z]{4}[0-9]{5}',title):
            raise ValueError('无效游戏 ID')
        # Engine IDs can be case sensitive even on a case insensitive filesystem.
        name='default' if not self.engine else 'engine-'+hashlib.sha256(self.engine.encode()).hexdigest()[:16]
        folder=base/'translations'/title
        if hook_scope is not None:
            if not re.fullmatch('[0-9a-f]{24}',hook_scope):
                raise ValueError('无效手调取词缓存标识')
            folder=folder/'manual'/hook_scope
        return folder/(name+'.sqlite')


def caption(text):
    if not isinstance(text,str):
        return ''
    text=' '.join(text.split())
    return text if text.isprintable() and 0<len(text)<=96 else ''


def translatable(text):
    return (isinstance(text,str) and 0<len(text)<=512 and '�' not in text
            and not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]',text)
            and bool(re.search(r'[ぁ-ヿ㐀-鿿々ｦ-ﾟ]',text)))


def rows(path,engine,own=False,*,positions=None):
    """Read without touching the user's SQLite. Keep manual corrections separate."""
    human,machine={},{}
    if path and path.is_file():
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=.5)) as db:
            for number,(src,raw) in enumerate(db.execute('SELECT source,machineTrans FROM artificialtrans ORDER BY id')):
                if not isinstance(src,str):
                    continue
                if positions is not None:
                    positions[src]=number if src not in positions else None
                try:
                    values=json.loads(raw)
                except (ValueError,TypeError,RecursionError):
                    continue
                if not isinstance(values,dict):
                    continue
                if zh:=caption(values.get('rengong')):
                    human.setdefault(src,zh)
                elif engine:
                    if zh:=caption(values.get(engine)):
                        machine.setdefault(src,zh)
                elif own:
                    # Default route stores the real API engine ID for Luna's premt.
                    choices={caption(v) for k,v in values.items() if valid_engine(k) and caption(v)}
                    if len(choices)==1:
                        machine.setdefault(src,choices.pop())
                elif set(values)-{'rengong'}=={'Flamecho'} and (zh:=caption(values['Flamecho'])):
                    machine.setdefault(src,zh)
    return human,machine


def seed_rows(path,engine,positions):
    if not path.is_file():
        raise FileNotFoundError(path)
    human,machine=rows(path,engine,positions=positions)
    # A missing engine in the seed must not make a cache-only translation
    # eligible for approximate matches or establish dialogue order.
    for source in list(positions):
        if source not in human and source not in machine:
            del positions[source]
    return human,machine


def prepare_cache(path,seed):
    if path.resolve()!=path.absolute() or (seed and path.exists() and path.samefile(seed)):
        raise ValueError('实时缓存必须独立于原译文库，且不能重定向')
    path.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(path,timeout=.5)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS artificialtrans('
                   'id INTEGER PRIMARY KEY, source TEXT UNIQUE, machineTrans TEXT, origin TEXT)')


def save(path,source,engine,zh):
    with closing(sqlite3.connect(path,timeout=.5)) as db, db:
        db.execute('INSERT OR IGNORE INTO artificialtrans(source,machineTrans,origin) VALUES(?,?,?)',
                   (source,json.dumps({engine:zh},ensure_ascii=False),source))


class Client:
    """One active request and one replaceable pending source, scoped to one game."""
    def __init__(self,config,path):
        self.server=local_server(config.endpoint)
        self.config=config
        self.path=path
        self.ready={}
        self.cv=threading.Condition()
        self.queued=self.active=None
        self.stopped=False
        self.thread=None

    def select(self,key=None,source=None):
        # Advancing to a local hit or to a non-body channel cancels queued work.
        with self.cv:
            if not key or key==self.active or key in self.ready:
                self.queued=None
            elif not self.queued or self.queued[0]!=key:
                self.queued=(key,source,time.monotonic()+.08)
            if self.queued and not self.thread:
                self.thread=threading.Thread(target=self._run,name='Luna HTTP',daemon=True)
                self.thread.start()
            self.cv.notify_all()

    def drain(self):
        # Keep finished keys reserved until the frame watcher consumes them.
        with self.cv:
            results=list(self.ready.values())
            self.ready.clear()
            return results

    def close(self):
        with self.cv:
            self.stopped=True
            self.queued=None
            self.cv.notify()
        if self.thread:
            self.thread.join(.2)

    def _run(self):
        retry=0
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.queued or self.stopped)
                if self.stopped:
                    return
                key,source,due=self.queued
                delay=max(retry,due)-time.monotonic()
                if delay>0:
                    self.cv.wait(delay)
                    continue
                self.active=key
                self.queued=None
            try:
                engine,raw=request_translation(self.server,source,self.config.engine,self.config.timeout)
                engine=engine or 'LunaVita'
                zh=caption(raw)
                if not zh or not valid_engine(engine) or ''.join(zh.split())==''.join(source.split()):
                    raise ValueError('unusable response')
            except (OSError,http.client.HTTPException,ValueError,RecursionError) as exc:
                # No automatic retries for a failed line, no text or URL in errors.
                print('Luna 暂无译文，保留原文。',type(exc).__name__,file=sys.stderr,flush=True)
                retry=time.monotonic()+.75
                zh=''
            with self.cv:
                if self.stopped:
                    return
                self.ready[key]=(key,source,zh)
                self.active=None
                self.cv.notify_all()
            if zh and self.path is not None:
                try:
                    save(self.path,source,engine,zh)
                except sqlite3.Error as exc:
                    print('实时缓存写入失败，本次仅在内存中使用。',type(exc).__name__,file=sys.stderr,flush=True)
