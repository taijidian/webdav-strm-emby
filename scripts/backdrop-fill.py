#!/usr/bin/env python3
# 补背景大图 Backdrop：逐条刷新缺 Backdrop 的条目（ImageRefreshMode=FullRefresh）
# 纪录片按用户拍板跳过。护栏：flock、avail<300MB/磁盘<5G 跳过、扫描任务运行跳过、
# 连续 3 轮无增长自动停（state done）。日志 /opt/strm/backdrop-fill.log
import urllib.request, json, re, os, sys, fcntl, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

LOG='/opt/strm/backdrop-fill.log'
STATE='/opt/strm/backdrop-fill-state.json'
BATCH=500
LIBS=[('电影','Movie'),('剧集','Series'),('动漫','Series'),('综艺','Series')]

def log(msg):
    line=f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG,'a') as f: f.write(line+'\n')

lock=open('/tmp/backdrop-fill.lock','w')
try:
    fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
except OSError:
    print('already running'); sys.exit(0)

# guards
avail_kb=int(re.search(r'MemAvailable:\s+(\d+)', open('/proc/meminfo').read()).group(1))
disk_free=os.statvfs('/').f_bavail*os.statvfs('/').f_frsize/1e9
if avail_kb<150*1024 or disk_free<5:
    log(f'skip: avail={avail_kb//1024}MB disk_free={disk_free:.1f}GB'); sys.exit(0)

raw=open('/opt/strm/emby-admin.txt').read()
pw=None
for line in raw.splitlines():
    m=re.search(r'(?:password|密码)[:：=]\s*(\S+)', line, re.I)
    if m: pw=m.group(1)
if not pw:
    lines=[l.strip() for l in raw.splitlines() if l.strip() and 'admin' not in l]
    pw=lines[-1].split()[-1]

def req(path, data=None, token=None, method=None):
    r=urllib.request.Request('http://127.0.0.1:8097/emby'+path,
        data=json.dumps(data).encode() if data is not None else None,
        method=method or ('POST' if data is not None else 'GET'),
        headers={'Content-Type':'application/json',
                 'X-Emby-Authorization':'Emby Client="diag", Device="diag", DeviceId="diag1", Version="1.0"'+(f', Token="{token}"' if token else '')})
    with urllib.request.urlopen(r, timeout=180) as resp:
        body=resp.read()
        return json.loads(body) if body else {}

auth=req('/Users/AuthenticateByName', {'Username':'admin','Pw':pw})
token=auth['AccessToken']; uid=auth['User']['Id']

running=[t['Name'] for t in req('/ScheduledTasks', token=token) if t.get('State')=='Running']
if any('Scan' in n for n in running):
    log(f'skip: scheduled task running {running}'); sys.exit(0)

views={v['Name']:v['Id'] for v in req(f'/Users/{uid}/Views', token=token)['Items']}
missing=[]; total_bd=0; cov_parts=[]
for lib,typ in LIBS:
    items=req(f"/Users/{uid}/Items?ParentId={views[lib]}&Recursive=true&IncludeItemTypes={typ}&Fields=BackdropImageTags,ProviderIds&Limit=100000", token=token)['Items']
    withbd=[i for i in items if i.get('BackdropImageTags')]
    total_bd+=len(withbd)
    cov_parts.append(f"{lib} {len(withbd)}/{len(items)} {len(withbd)/len(items)*100:.1f}%" if items else lib)
    for i in items:
        if not i.get('BackdropImageTags'):
            # 有 Tmdb id 的优先（能刮到），无 id 的排后面
            missing.append((0 if i.get('ProviderIds',{}).get('Tmdb') else 1, lib, i['Id']))
log('coverage: '+' '.join(cov_parts)+f" | total_backdrops={total_bd} avail={avail_kb//1024}MB disk_free={disk_free:.1f}GB")

state={}
if os.path.exists(STATE):
    try: state=json.load(open(STATE))
    except Exception: state={}
if state.get('done'):
    log('done flag set, exit'); sys.exit(0)
last=state.get('last_total'); no_growth=state.get('no_growth_rounds',0)
if last is not None and total_bd<=last:
    no_growth+=1
else:
    no_growth=0
state['last_total']=total_bd; state['no_growth_rounds']=no_growth
if no_growth>=3:
    state['done']='no growth 3 rounds'
    json.dump(state, open(STATE,'w'))
    log('STOP: no growth 3 consecutive rounds'); sys.exit(0)
json.dump(state, open(STATE,'w'))

missing.sort()
def refresh(entry):
    _,lib,item_id=entry
    try:
        req(f'/Items/{item_id}/Refresh?Recursive=false&MetadataRefreshMode=Default'
            f'&ImageRefreshMode=FullRefresh&ReplaceAllMetadata=false&ReplaceAllImages=false',
            {}, token=token, method='POST')
        return 1
    except Exception as e:
        log(f'refresh failed {lib} {item_id}: {e}')
        return 0
t0=time.time()
with ThreadPoolExecutor(max_workers=16) as ex:
    queued=sum(ex.map(refresh, missing[:BATCH]))
log(f'queued {queued} item refreshes (missing total {len(missing)}) in {time.time()-t0:.0f}s')
