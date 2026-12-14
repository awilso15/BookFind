"""Offline local server, sharing exactly the same API implementation as Flask."""
import argparse, json, os, pathlib, urllib.parse
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from .api import API
from .store import ROOT,DEFAULT

def serve(db,port):
    api=API(db)
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT/'frontend'),**kw)
        def dispatch(self):
            u=urllib.parse.urlsplit(self.path)
            if not u.path.startswith('/api/'):
                if self.command=='GET':return super().do_GET()
                return self.send_error(405)
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<=length<=65536:raise ValueError('Body too large')
                body=json.loads(self.rfile.read(length)) if length else {}
                if not isinstance(body,dict):raise ValueError('Expected object')
                status,data=api.handle(self.command,u.path,dict(urllib.parse.parse_qsl(u.query)),body)
            except (ValueError,TypeError):status,data=400,{'error':'Invalid JSON or body'}
            raw=json.dumps(data,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(raw)
        do_GET=do_POST=do_PATCH=do_DELETE=dispatch
    with ThreadingHTTPServer(('127.0.0.1',port),Handler) as s:
        print(f'BookFind: http://127.0.0.1:{port}',flush=True);s.serve_forever()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--db',default=os.environ.get('BOOKFIND_DB',str(DEFAULT)));p.add_argument('--port',type=int,default=8000);a=p.parse_args();serve(a.db,a.port)
