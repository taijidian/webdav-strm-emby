#!/usr/bin/env python3
"""第三方 WebDAV 全库爬取 -> 生成 .strm（增量：只新增不删除）。
用法: crawl.py [--roots 根1,根2]  默认按优先级爬全部四个内容根。
凭据读 /opt/strm/webdav.env；STRM 输出 /opt/strm/library/<根>/镜像目录。
"""
import argparse, base64, concurrent.futures, hashlib, html, json, os, re, sys
import threading, time, urllib.error, urllib.parse, urllib.request

BASE = 'http://webdav.example.com'
LIB = '/opt/strm/library'
STATS = '/opt/strm/logs/stats.json'
ROOTS = ['不限速 最全库11111', '影视14', '影视15', '移动111']
VID = {'.mkv', '.mp4', '.avi', '.mov', '.ts', '.m2ts', '.iso', '.rmvb',
       '.wmv', '.flv', '.webm', '.mpg', '.mpeg', '.m4v', '.3gp', '.vob'}
SKIP_WORDS = ('注意事项', '求片', '待更新')
CONCURRENCY = 24

env = dict(l.strip().split('=', 1) for l in open('/opt/strm/webdav.env') if '=' in l)
AUTH = base64.b64encode(f"{env['WEBDAV_USER']}:{env['WEBDAV_PASS']}".encode()).decode()
STRM_PREFIX = f"http://{env['WEBDAV_USER']}:{env['WEBDAV_PASS']}@webdav.example.com"

lock = threading.Lock()
stats = {}

def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

def propfind(path):
    """path: URL 编码的 /dav/... 路径，返回 [(href, is_dir, size)]，不含自身。"""
    last = None
    for attempt, wait in enumerate((0, 1, 3, 8)):
        if wait:
            time.sleep(wait)
        try:
            req = urllib.request.Request(BASE + path, method='PROPFIND',
                headers={'Authorization': 'Basic ' + AUTH, 'Depth': '1'})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read().decode('utf-8', 'ignore')
            out = []
            for resp in re.findall(r'<D:response>(.*?)</D:response>', body, re.S):
                m = re.search(r'<D:href>([^<]+)</D:href>', resp)
                if not m:
                    continue
                size = re.search(r'<D:getcontentlength>(\d+)</D:getcontentlength>', resp)
                # AList 的 href 里 & 被写成 &amp;，先反转义再逐段规范编码
                raw = html.unescape(m.group(1))
                href = '/'.join(urllib.parse.quote(urllib.parse.unquote(seg), safe='')
                                for seg in raw.split('/'))
                out.append((href, '<D:collection' in resp,
                            int(size.group(1)) if size else 0))
            return out[1:]
        except Exception as e:
            last = e
    raise last

def safe_component(name):
    name = name.replace('/', '_').strip()
    if len(name.encode()) > 240:
        h = hashlib.md5(name.encode()).hexdigest()[:8]
        stem = name.encode()[:220].decode('utf-8', 'ignore')
        name = f"{stem}~{h}"
    return name or '_'

def write_strm(root, rel_parts, href):
    """rel_parts: 相对内容根的已解码路径段（含文件名）；href: 编码的 /dav/... 路径。"""
    parts = [safe_component(p) for p in rel_parts]
    fname = parts[-1]
    stem = fname.rsplit('.', 1)[0] if '.' in fname else fname
    if len((stem + '.strm').encode()) > 240:
        h = hashlib.md5(fname.encode()).hexdigest()[:8]
        stem = stem.encode()[:220].decode('utf-8', 'ignore') + '~' + h
    dest = os.path.join(LIB, safe_component(root), *parts[:-1], stem + '.strm')
    if os.path.exists(dest):
        return False
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(STRM_PREFIX + href + '\n')
    os.rename(tmp, dest)
    return True

def crawl_root(root):
    st = {'dirs': 0, 'videos': 0, 'strm_new': 0, 'strm_exist': 0,
          'errors': 0, 'started': time.strftime('%F %T'), 'elapsed_s': None}
    stats[root] = st
    t0 = time.time()
    root_path = '/dav/' + urllib.parse.quote(root) + '/'
    # 队列元素: (编码路径, 相对段列表)
    pending = [(root_path, [])]
    log(f"=== 开始爬 {root} ===")
    with concurrent.futures.ThreadPoolExecutor(max_workers=CONCURRENCY) as ex:
        while pending:
            batch, pending = pending, []
            futs = {ex.submit(propfind, p): (p, rel) for p, rel in batch}
            for fut in concurrent.futures.as_completed(futs):
                path, rel = futs[fut]
                try:
                    entries = fut.result()
                except Exception as e:
                    st['errors'] += 1
                    log(f"ERR {urllib.parse.unquote(path)}: {type(e).__name__} {e}")
                    continue
                st['dirs'] += 1
                for href, is_dir, size in entries:
                    name = urllib.parse.unquote(href.rstrip('/').rsplit('/', 1)[-1])
                    if is_dir:
                        if any(w in name for w in SKIP_WORDS):
                            continue
                        pending.append((href if href.endswith('/') else href + '/',
                                        rel + [name]))
                    elif os.path.splitext(name)[1].lower() in VID:
                        st['videos'] += 1
                        try:
                            if write_strm(root, rel + [name], href):
                                st['strm_new'] += 1
                            else:
                                st['strm_exist'] += 1
                        except Exception as e:
                            st['errors'] += 1
                            log(f"WRITE ERR {name}: {e}")
                if st['dirs'] % 500 == 0:
                    log(f"{root}: dirs={st['dirs']} videos={st['videos']} "
                        f"new={st['strm_new']} err={st['errors']} "
                        f"queue={len(pending)} elapsed={time.time()-t0:.0f}s")
                    save_stats()
    st['elapsed_s'] = round(time.time() - t0)
    log(f"=== {root} 完成: dirs={st['dirs']} videos={st['videos']} "
        f"strm_new={st['strm_new']} exist={st['strm_exist']} "
        f"errors={st['errors']} elapsed={st['elapsed_s']}s ===")
    save_stats()

def save_stats():
    with lock:
        tmp = STATS + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(stats, f, ensure_ascii=False, indent=2)
        os.rename(tmp, STATS)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--roots', default='')
    args = ap.parse_args()
    roots = args.roots.split(',') if args.roots else ROOTS
    os.makedirs(LIB, exist_ok=True)
    os.makedirs(os.path.dirname(STATS), exist_ok=True)
    if os.path.exists(STATS):
        try:
            stats.update(json.load(open(STATS, encoding='utf-8')))
        except Exception:
            pass
    for root in roots:
        crawl_root(root)
    log('全部完成')

if __name__ == '__main__':
    main()
