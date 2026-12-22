#!/usr/bin/env python3
# 持续补海报：每30分钟一轮，逐条刷新缺海报条目（只补缺失，不覆盖已有）
# 停止条件：五库覆盖率全部>=95%，或连续3轮海报总数无增长
import urllib.request, json, re, os, sys, fcntl, datetime

LOG = '/opt/strm/poster-fill.log'
STATE = '/opt/strm/poster-fill-state.json'
BATCH = 150
LIBS = [('电影', 'Movie'), ('剧集', 'Series'), ('动漫', 'Series'),
        ('纪录片', 'Movie'), ('综艺', 'Series')]

def log(msg):
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(LOG, 'a') as f:
        f.write(line + '\n')

# 防重入
lock = open('/opt/strm/poster-fill.lock', 'w')
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    log('skip: another round running'); sys.exit(0)

state = {}
if os.path.exists(STATE):
    try: state = json.load(open(STATE))
    except Exception: state = {}
if state.get('done'):
    log('done flag set, exit'); sys.exit(0)

# 护栏：内存/磁盘
mem = {}
for line in open('/proc/meminfo'):
    k, v = line.split(':', 1); mem[k] = int(v.split()[0]) // 1024
avail = mem.get('MemAvailable', 0)
st = os.statvfs('/')
disk_free_gb = st.f_bavail * st.f_frsize / 1e9
if avail < 300 or disk_free_gb < 5:
    log(f'skip: guardrail avail={avail}MB disk_free={disk_free_gb:.1f}GB'); sys.exit(0)

raw = open('/opt/strm/emby-admin.txt').read()
pw = None
for line in raw.splitlines():
    m = re.search(r'(?:password|密码)[:：=]\s*(\S+)', line, re.I)
    if m: pw = m.group(1)
if not pw:
    lines = [l.strip() for l in raw.splitlines() if l.strip() and 'admin' not in l]
    pw = lines[-1].split()[-1]

def req(path, data=None, token=None, method=None):
    r = urllib.request.Request('http://127.0.0.1:8097' + path,
        data=json.dumps(data).encode() if data is not None else None, method=method,
        headers={'Content-Type': 'application/json',
                 'X-Emby-Authorization': 'Emby Client="poster-fill", Device="poster-fill", DeviceId="posterfill1", Version="1.0"'
                 + (f', Token="{token}"' if token else '')})
    with urllib.request.urlopen(r, timeout=120) as resp:
        b = resp.read(); return json.loads(b) if b else {}

try:
    auth = req('/emby/Users/AuthenticateByName', {'Username': 'admin', 'Pw': pw})
except Exception as e:
    log(f'skip: auth failed {e}'); sys.exit(0)
token = auth['AccessToken']; uid = auth['User']['Id']

# 已有扫描/刷新任务运行时跳过，避免与试点/同步冲突
try:
    running = [t['Name'] for t in req('/emby/ScheduledTasks', token=token)
               if t.get('State') == 'Running']
except Exception:
    running = []
if running:
    log(f'skip: scheduled task running {running}'); sys.exit(0)

views = {v['Name']: v['Id'] for v in req(f'/emby/Users/{uid}/Views', token=token)['Items']}
coverage = {}
missing = []  # (coverage, libname, itemid)
total_posters = 0
for name, typ in LIBS:
    if name not in views:
        continue
    items = req(f'/emby/Items?ParentId={views[name]}&Recursive=true'
                f'&IncludeItemTypes={typ}&Limit=100000&Fields=ImageTags',
                token=token)['Items']
    withp = [i for i in items if (i.get('ImageTags') or {}).get('Primary')]
    cov = len(withp) / max(len(items), 1) * 100
    coverage[name] = (len(withp), len(items), cov)
    total_posters += len(withp)
    for i in items:
        if not (i.get('ImageTags') or {}).get('Primary'):
            missing.append((cov, name, i['Id']))

cov_str = ' '.join(f"{n} {c[0]}/{c[1]} {c[2]:.1f}%" for n, c in coverage.items())
log(f'coverage: {cov_str} | total_posters={total_posters} avail={avail}MB disk_free={disk_free_gb:.1f}GB')

# 停止条件
if coverage and all(c[2] >= 95 for c in coverage.values()):
    state['done'] = 'coverage>=95%'
    json.dump(state, open(STATE, 'w'))
    log('STOP: all libraries >=95%'); sys.exit(0)

last = state.get('last_total_posters')
no_growth = state.get('no_growth_rounds', 0)
if last is not None and total_posters <= last:
    no_growth += 1
else:
    no_growth = 0
state['last_total_posters'] = total_posters
state['no_growth_rounds'] = no_growth
if no_growth >= 3:
    state['done'] = 'no growth 3 rounds'
    json.dump(state, open(STATE, 'w'))
    log('STOP: no growth 3 consecutive rounds'); sys.exit(0)
json.dump(state, open(STATE, 'w'))

# 逐条刷新缺海报条目，覆盖率低的库优先
missing.sort(key=lambda x: x[0])
from concurrent.futures import ThreadPoolExecutor
def _refresh(entry):
    cov, name, item_id = entry
    try:
        req(f'/emby/Items/{item_id}/Refresh?Recursive=false'
            f'&MetadataRefreshMode=Default&ImageRefreshMode=Default'
            f'&ReplaceAllMetadata=false&ReplaceAllImages=false',
            {}, token=token, method='POST')
        return 1
    except Exception as e:
        log(f'refresh failed {name} {item_id}: {e}')
        return 0
with ThreadPoolExecutor(max_workers=2) as ex:
    queued = sum(ex.map(_refresh, missing[:BATCH]))
log(f'queued {queued} item refreshes (missing total {len(missing)})')
