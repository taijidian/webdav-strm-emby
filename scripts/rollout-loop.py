#!/usr/bin/env python3
import urllib.request, json, re, time, shutil, datetime, subprocess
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
                 'X-Emby-Authorization':'Emby Client="loop", Device="loop", DeviceId="loop1", Version="1.0"'+(f', Token="{token}"' if token else '')})
    with urllib.request.urlopen(r, timeout=180) as resp:
        b=resp.read(); return json.loads(b) if b else {}
def avail_mb():
    for line in open('/proc/meminfo'):
        if line.startswith('MemAvailable'):
            return int(line.split()[1])//1024
FIVE=['综艺','纪录片','动漫','剧集','电影']
prev={}
stall=0
for round_no in range(72):
    try:
        auth=req('/emby/Users/AuthenticateByName', {'Username':'admin','Pw':pw})
        token=auth['AccessToken']; uid=auth['User']['Id']
        libs={L['Name']:L for L in req('/emby/Library/VirtualFolders', token=token)}
        cov={}
        for name in FIVE:
            lid=libs[name]['ItemId']
            typ='Movie' if libs[name].get('CollectionType')=='movies' else 'Series'
            r=req(f'/emby/Users/{uid}/Items?ParentId={lid}&Recursive=true&IncludeItemTypes={typ}&Limit=1', token=token)
            r2=req(f'/emby/Users/{uid}/Items?ParentId={lid}&Recursive=true&IncludeItemTypes={typ}&Limit=1&ImageTypes=Primary', token=token)
            cov[name]=(r2.get('TotalRecordCount') or 0, r.get('TotalRecordCount') or 0)
        log('round', round_no, cov, 'availMB', avail_mb(), 'diskGB', round(shutil.disk_usage('/').free/1e9,2))
        total_poster=sum(v[0] for v in cov.values())
        if prev.get('total')==total_poster and all(v[1]>0 for v in cov.values()):
            stall+=1
        else:
            stall=0
        prev={'total':total_poster}
        if stall>=3:
            log('PLATEAU reached, stop loop')
            break
        if avail_mb()<300:
            log('memory low, skip trigger this round')
        else:
            for name in FIVE:
                done,total=cov[name]
                if total==0 or done<total*0.85:
                    lid=libs[name]['ItemId']
                    req(f'/emby/Items/{lid}/Refresh?Recursive=true&MetadataRefreshMode=FullRefresh&ImageRefreshMode=FullRefresh&ReplaceAllMetadata=false&ReplaceAllImages=false', {}, token=token, method='POST')
                    log('refresh triggered', name)
                    time.sleep(5)
    except Exception as e:
        log('loop err', e)
    time.sleep(1200)
log('LOOP DONE')
