import os, base64, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

env={}
for line in open('/opt/strm/webdav.env'):
    line=line.strip()
    if '=' in line:
        k,v=line.split('=',1); env[k]=v.strip().strip('"').strip("'")
AUTH='Basic '+base64.b64encode(f"{env['WEBDAV_USER']}:{env['WEBDAV_PASS']}".encode()).decode()
BASE='http://webdav.example.com/dav'

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k): return None
opener=urllib.request.build_opener(NoRedirect)

class H(BaseHTTPRequestHandler):
    def _handle(self, method):
        if not self.path.startswith('/r/'):
            self.send_response(404); self.end_headers(); return
        rel=self.path[3:]
        url=BASE+'/'+rel
        req=urllib.request.Request(url, method=method, headers={'Authorization':AUTH,'User-Agent':'strm-redirect-proxy'})
        try:
            resp=opener.open(req, timeout=20)
            code=resp.status; loc=resp.headers.get('Location')
        except urllib.error.HTTPError as e:
            code=e.code; loc=e.headers.get('Location') if e.headers else None
        except Exception:
            self.send_response(502); self.end_headers(); return
        if loc and code in (301,302,303,307,308):
            self.send_response(302)
            self.send_header('Location', loc)
            self.send_header('Content-Length','0')
            self.end_headers()
        else:
            self.send_response(code if code else 502)
            self.send_header('Content-Length','0')
            self.end_headers()
    def do_GET(self): self._handle('GET')
    def do_HEAD(self): self._handle('HEAD')
    def log_message(self, fmt, *args):
        pass

ThreadingHTTPServer(('0.0.0.0',8098), H).serve_forever()
