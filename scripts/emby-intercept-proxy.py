import base64, http.client, json, re, socket, threading, urllib.parse, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

env = {}
for line in open('/opt/strm/webdav.env'):
    line = line.strip()
    if '=' in line:
        k, v = line.split('=', 1)
        env[k] = v.strip().strip('"').strip("'")
AUTH = 'Basic ' + base64.b64encode(f"{env['WEBDAV_USER']}:{env['WEBDAV_PASS']}".encode()).decode()
DAV_BASE = 'http://webdav.example.com/dav'
EMBY = ('127.0.0.1', 8097)

STREAM_RE = re.compile(r'^/emby/[Vv]ideos/([^/]+)/(original\.[^/?]+|stream\.[^/?]+|main\.m3u8|live\.m3u8)(\?.*)?$')
HOP = {'connection', 'keep-alive', 'proxy-connection', 'te', 'trailer',
       'transfer-encoding', 'upgrade', 'proxy-authorization', 'proxy-authenticate'}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None
opener = urllib.request.build_opener(NoRedirect)

def cdn_location(rel):
    """rel: url-quoted relative path under /dav. Return CDN Location or None."""
    req = urllib.request.Request(DAV_BASE + '/' + rel, method='GET',
        headers={'Authorization': AUTH, 'User-Agent': 'strm-intercept-proxy', 'Range': 'bytes=0-0'})
    try:
        resp = opener.open(req, timeout=20)
        loc = resp.headers.get('Location')
        resp.close()
        return loc
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308) and e.headers:
            return e.headers.get('Location')
        return None
    except Exception:
        return None

def rel_from_path(path):
    """Extract relative dav path from a MediaSource Path (8098 proxy URL or WebDAV URL)."""
    if not path:
        return None
    p = urllib.parse.urlparse(path)
    if '/r/' in p.path:
        return p.path.split('/r/', 1)[1]
    if '/dav/' in p.path:
        return p.path.split('/dav/', 1)[1]
    return None

class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        pass

    def _token(self, qs):
        if 'api_key' in qs:
            return qs['api_key'][0]
        return self.headers.get('X-Emby-Token') or self.headers.get('X-MediaBrowser-Token')

    _uid_cache = {}

    def _uid(self, token):
        if token in self._uid_cache:
            return self._uid_cache[token]
        uid = None
        # Prefer UserId embedded in client's X-Emby-Authorization header
        m = re.search(r'UserId="([^"]+)"', self.headers.get('X-Emby-Authorization') or '')
        if m:
            uid = m.group(1)
        if not uid:
            req = urllib.request.Request('http://127.0.0.1:8097/emby/Users',
                                         headers={'X-Emby-Token': token or ''})
            try:
                with urllib.request.urlopen(req, timeout=15) as r:
                    users = json.loads(r.read())
                uid = next((u.get('Id') for u in users if u.get('Name') == 'admin'), None) or (users[0].get('Id') if users else None)
            except Exception:
                uid = None
        if uid:
            self._uid_cache[token] = uid
        return uid

    def _item_path(self, item_id, token):
        uid = self._uid(token)
        if not uid:
            return None
        url = f'http://127.0.0.1:8097/emby/Users/{uid}/Items/{item_id}'
        req = urllib.request.Request(url, headers={'X-Emby-Token': token or ''})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                data = json.loads(r.read())
        except Exception:
            return None
        for ms in data.get('MediaSources') or []:
            if ms.get('Path'):
                return ms['Path']
        return data.get('Path')

    def _intercept(self, item_id, qs):
        token = self._token(qs)
        path = self._item_path(item_id, token)
        rel = rel_from_path(path)
        loc = cdn_location(rel) if rel else None
        if loc:
            body = b''
            self.send_response(302)
            self.send_header('Location', loc)
            self.send_header('Content-Length', '0')
            self.end_headers()
            print(f'intercept item={item_id} -> 302 cdn host={urllib.parse.urlparse(loc).netloc}', flush=True)
        else:
            self.send_response(502)
            self.send_header('Content-Length', '0')
            self.end_headers()
            print(f'intercept item={item_id} -> 502 (no cdn location)', flush=True)

    def _passthrough(self, method):
        length = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(length) if length else None
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP and k.lower() != 'host'}
        conn = http.client.HTTPConnection(EMBY[0], EMBY[1], timeout=60)
        try:
            conn.request(method, self.path, body=body, headers=headers)
            resp = conn.getresponse()
            self.send_response(resp.status)
            sent_len = False
            for k, v in resp.getheaders():
                lk = k.lower()
                if lk in HOP:
                    continue
                if lk == 'content-length':
                    sent_len = True
                self.send_header(k, v)
            data = resp.read()
            if not sent_len:
                self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            if method != 'HEAD' and data:
                self.wfile.write(data)
        except Exception:
            try:
                self.send_response(502)
                self.send_header('Content-Length', '0')
                self.end_headers()
            except Exception:
                pass
        finally:
            conn.close()

    def _websocket(self):
        # Tunnel upgrade to Emby (e.g. /embywebsocket)
        try:
            upstream = socket.create_connection(EMBY, timeout=10)
        except Exception:
            self.send_response(502); self.send_header('Content-Length', '0'); self.end_headers(); return
        lines = [f'GET {self.path} HTTP/1.1']
        for k, v in self.headers.items():
            if k.lower() == 'host':
                v = '127.0.0.1:8097'
            lines.append(f'{k}: {v}')
        upstream.sendall(('\r\n'.join(lines) + '\r\n\r\n').encode())
        self.close_connection = True
        def pump(src, dst):
            try:
                while True:
                    data = src.recv(65536)
                    if not data:
                        break
                    dst.sendall(data)
            except Exception:
                pass
            try:
                dst.shutdown(socket.SHUT_WR)
            except Exception:
                pass
        t = threading.Thread(target=pump, args=(upstream, self.connection), daemon=True)
        t.start()
        pump(self.connection, upstream)
        upstream.close()

    def _handle(self, method):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        m = STREAM_RE.match(self.path)
        if method in ('GET', 'HEAD') and m:
            self._intercept(m.group(1), qs)
            return
        if (self.headers.get('Upgrade') or '').lower() == 'websocket':
            self._websocket()
            return
        self._passthrough(method)

    def do_GET(self): self._handle('GET')
    def do_HEAD(self): self._handle('HEAD')
    def do_POST(self): self._handle('POST')
    def do_PUT(self): self._handle('PUT')
    def do_DELETE(self): self._handle('DELETE')
    def do_PATCH(self): self._handle('PATCH')
    def do_OPTIONS(self): self._handle('OPTIONS')

if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', 8099), H).serve_forever()
