#!/usr/bin/env python3
# 直连补背景图：RemoteImages 取 TMDB 背景图 URL -> 下载 w1280 -> 上传 Emby。
# 绕开 Emby 串行刷新队列（实测 20 部 1.5 秒 vs 刷新队列约 40 部/分钟）。
# 纪录片跳过。护栏：flock、avail<150MB/磁盘<5G 暂停等待、无增长停。
import urllib.request, json, re, os, sys, fcntl, time, base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

LOG='/opt/strm/backdrop-fill.log'
LIBS=[('电影','Movie'),('剧集','Series'),('动漫','Series'),('综艺','Series')]

def log(msg):
    line=f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} [direct] {msg}"
    print(line, flush=True)
    with open(LOG,'a') as f: f.write(line+'\n')

lock=open('/tmp/backdrop-direct.lock','w')
try:
    fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
except OSError:
    print('already running'); sys.exit(0)

raw=open('/opt/strm/emby-admin.txt').read()
pw=None
for line in raw.splitlines():
    m=re.search(r'(?:password|密码)[:：=]\s*(\S+)', line, re.I)
    if m: pw=m.group(1)
if not pw:
    lines=[l.strip() for l in raw.splitlines() if l.strip() and 'admin' not in l]
    pw=lines[-1].split()[-1]

def req(path, data=None, token=None, method=None, ctype='application/json'):
    r=urllib.request.Request('http://127.0.0.1:8097/emby'+path,
        data=data if isinstance(data,bytes) else (json.dumps(data).encode() if data is not None else None),
        method=method or ('POST' if data is not None else 'GET'),
        headers={'Content-Type':ctype,
                 'X-Emby-Authorization':'Emby Client="diag", Device="diag", DeviceId="diag1", Version="1.0"'+(f', Token="{token}"' if token else '')})
    with urllib.request.urlopen(r, timeout=180) as resp:
        body=resp.read()
        return json.loads(body) if body else {}

auth=req('/Users/AuthenticateByName', {'Username':'admin','Pw':pw})
token=auth['AccessToken']; uid=auth['User']['Id']
views={v['Name']:v['Id'] for v in req(f'/Users/{uid}/Views', token=token)['Items']}

def do(entry):
    _,lib,item_id=entry
    try:
        ri=req(f"/Items/{item_id}/RemoteImages?Type=Backdrop", token=token)
        imgs=ri.get('Images',[])
        if not imgs: return 'no-remote'
        url=re.sub(r'image\.tmdb\.org/t/p/original/', 'image.tmdb.org/t/p/w1280/', imgs[0]['Url'])
        with urllib.request.urlopen(url, timeout=60) as resp:
            data=resp.read(); ct=resp.headers.get_content_type()
        req(f"/Items/{item_id}/Images/Backdrop", base64.b64encode(data), token=token, method='POST', ctype=ct)
        return 'ok'
    except Exception as e:
        return f'fail'

prev_total=None
for round_no in range(1,100):
    avail_kb=int(re.search(r'MemAvailable:\s+(\d+)', open('/proc/meminfo').read()).group(1))
    disk_free=os.statvfs('/').f_bavail*os.statvfs('/').f_frsize/1e9
    if avail_kb<150*1024 or disk_free<5:
        log(f'pause: avail={avail_kb//1024}MB disk_free={disk_free:.1f}GB, wait 120s')
        time.sleep(120); continue
    missing=[]; total_bd=0; cov=[]
    for lib,typ in LIBS:
        items=req(f"/Users/{uid}/Items?ParentId={views[lib]}&Recursive=true&IncludeItemTypes={typ}&Fields=BackdropImageTags,ProviderIds&Limit=100000", token=token)['Items']
        withbd=sum(1 for i in items if i.get('BackdropImageTags'))
        total_bd+=withbd
        cov.append(f"{lib} {withbd}/{len(items)} {withbd/len(items)*100:.1f}%" if items else lib)
        missing += [(0 if i.get('ProviderIds',{}).get('Tmdb') else 1,lib,i['Id']) for i in items if not i.get('BackdropImageTags')]
    log(f"round {round_no} coverage: {' '.join(cov)} | total={total_bd} missing={len(missing)} avail={avail_kb//1024}MB disk_free={disk_free:.1f}GB")
    if not missing:
        log('ALL DONE'); break
    if prev_total is not None and total_bd<=prev_total:
        log('STOP: no growth'); break
    prev_total=total_bd
    t0=time.time()
    with ThreadPoolExecutor(max_workers=8) as ex:
        missing.sort(); res=list(ex.map(do, missing[:2000]))
    from collections import Counter
    log(f"round {round_no} processed {len(res)} {dict(Counter(res))} in {time.time()-t0:.0f}s")
log('finished')
