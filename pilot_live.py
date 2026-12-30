"""Run VitaPilot against a delayed loopback Luna fixture, never a provider."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs, urlsplit

import capture
from universal_match import normalize


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case',nargs='?',choices=('611','pages','rapid'),default='611')
    case=parser.parse_args().case
    if case=='611':
        title='PCSG00611'
        oracle=Path('local/universal/PCSG00611/overlay-test.sqlite')
        route=['--to','fourth','--no-media','--check-hooks','--check-overlay','--expect-db',str(oracle)]
    else:
        title='PCSG00648'
        oracle=Path('local/universal/PCSG00648/page-test.sqlite')
        route=['--builtin','--to','yes','--tsuki-test',case]
    mode=['--mode','hybrid','--db',str(oracle)] if case=='rapid' else ['--mode','live']
    translations={normalize(k):v for k,v in capture.translations(oracle).items()}
    requests=[]

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url=urlsplit(self.path)
            args=parse_qs(url.query)
            if url.path!='/api/translate' or args.get('id')!=['fixture']:
                self.send_error(400)
                return
            key=normalize(args['text'][0])
            requests.append(key)
            if key not in translations:
                self.send_error(503)
                return
            # For 611, arrive after the typewriter animation finishes.
            time.sleep(1.75 if case=='611' else .5)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(dict(id='fixture',result=translations[key])).encode())

        def log_message(self,*args):
            pass

    with HTTPServer(('127.0.0.1',0),Handler) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            subprocess.run([sys.executable,'-B','-X','utf8','pilot_run.py',title,
                            '--hook','--auto-layout','--timeout','92',*route,*mode,
                            '--engine','fixture','--endpoint',
                            f'http://127.0.0.1:{server.server_port}/api/translate'],check=True)
        finally:
            server.shutdown()
            thread.join()
    wanted={'611':4,'pages':12,'rapid':1}[case]
    if len(requests)!=wanted or requests[-1] in translations or not all(k in translations for k in requests[:-1]):
        raise RuntimeError('Unexpected API calls or missing fallback')
    print('Luna HTTP fixture passed',case,len(requests))


if __name__=='__main__':
    main()
