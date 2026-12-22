#!/usr/bin/env python3
import urllib.request, json, re, time, shutil, datetime
def log(*a):
    print(datetime.datetime.now().strftime('%H:%M:%S'), *a, flush=True)
raw=open('/opt/strm/emby-admin.txt').read()
pw=None
for line in raw.splitlines():
    m=re.search(r'(?:password|密码)[:：=]\s*(\S+)', line, re.I)
    if m: pw=m.group(1)
if not pw:
    lines=[l.strip() for l in raw.splitlines() if l.strip() and 'admin' not in l]
    pw=lines[-1].split()[-1]
def req(path, data=None, token=None, method=None):
    r=urllib.request.Request('http://127.0.0.1:8097'+path,
        data=json.dumps(data).encode() if data is not None else None, method=method,
        headers={'Content-Type':'application/json',
                 'X-Emby-Authorization':'Emby Client="monitor", Device="monitor", DeviceId="monitor1", Version="1.0"'+(f', Token="{token}"' if token else '')})
    with urllib.request.urlopen(r, timeout=180) as resp:
        b=resp.read(); return json.loads(b) if b else {}
auth=req('/emby/Users/AuthenticateByName', {'Username':'admin','Pw':pw})
token=auth['AccessToken']; uid=auth['User']['Id']
def avail_mb():
    for line in open('/proc/meminfo'):
        if line.startswith('MemAvailable'):
            return int(line.split()[1])//1024
FIVE=['电影','剧集','动漫','纪录片','综艺']
while True:
    try:
        libs={L['Name']:L for L in req('/emby/Library/VirtualFolders', token=token)}
        parts=[]
        for name in FIVE:
            L=libs[name]; lid=L['ItemId']
            typ='Movie' if L.get('CollectionType')=='movies' else 'Series'
            r=req(f'/emby/Users/{uid}/Items?ParentId={lid}&Recursive=true&IncludeItemTypes={typ}&Limit=1', token=token)
            total=r.get('TotalRecordCount')
            ep=''
            if typ=='Series':
                r2=req(f'/emby/Users/{uid}/Items?ParentId={lid}&Recursive=true&IncludeItemTypes=Episode&Limit=1', token=token)
                ep=f"/Ep{r2.get('TotalRecordCount')}"
            s=req(f'/emby/Users/{uid}/Items?ParentId={lid}&Recursive=true&IncludeItemTypes={typ}&SortBy=Random&Limit=20', token=token)
            items=s.get('Items') or []
            with_img=sum(1 for i in items if (i.get('ImageTags') or {}).get('Primary'))
            parts.append(f'{name}:{total}{ep} poster{with_img}/{len(items)}')
        running=[t.get('Name') for t in req('/emby/ScheduledTasks', token=token) if t.get('State')=='Running']
        log(' | '.join(parts), '| availMB', avail_mb(), 'diskGB', round(shutil.disk_usage('/').free/1e9,2), 'running', running)
    except Exception as e:
        log('monitor err', e)
    time.sleep(300)
