#!/usr/bin/env python3
import urllib.request, urllib.parse, json, re, time, os, shutil, datetime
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
                 'X-Emby-Authorization':'Emby Client="rollout", Device="rollout", DeviceId="rollout1", Version="1.0"'+(f', Token="{token}"' if token else '')})
    with urllib.request.urlopen(r, timeout=180) as resp:
        b=resp.read(); return json.loads(b) if b else {}
auth=req('/emby/Users/AuthenticateByName', {'Username':'admin','Pw':pw})
token=auth['AccessToken']; uid=auth['User']['Id']
MOVIE_TO=[{'Type':'Movie','MetadataFetchers':['TheMovieDb','The Open Movie Database'],
           'MetadataFetcherOrder':['TheMovieDb','The Open Movie Database'],
           'ImageFetchers':['TheMovieDb','The Open Movie Database','Fanart'],
           'ImageFetcherOrder':['TheMovieDb','The Open Movie Database','Fanart']}]
TV_TO=[{'Type':'Series','MetadataFetchers':['TheMovieDb','TheTVDB','The Open Movie Database'],
        'MetadataFetcherOrder':['TheMovieDb','TheTVDB','The Open Movie Database'],
        'ImageFetchers':['TheMovieDb','Fanart','TheTVDB'],
        'ImageFetcherOrder':['TheMovieDb','Fanart','TheTVDB']},
       {'Type':'Season','MetadataFetchers':['TheMovieDb','TheTVDB'],
        'MetadataFetcherOrder':['TheMovieDb','TheTVDB'],
        'ImageFetchers':['TheMovieDb','Fanart','TheTVDB'],
        'ImageFetcherOrder':['TheMovieDb','Fanart','TheTVDB']},
       {'Type':'Episode','MetadataFetchers':['TheMovieDb','TheTVDB'],
        'MetadataFetcherOrder':['TheMovieDb','TheTVDB'],
        'ImageFetchers':[],'ImageFetcherOrder':[]}]
FIVE=['电影','剧集','动漫','纪录片','综艺']
libs={L['Name']:L for L in req('/emby/Library/VirtualFolders', token=token)}
# 1) 套刮削修复
for name in FIVE:
    L=libs[name]; o=L.get('LibraryOptions') or {}
    o['PreferredMetadataLanguage']='zh'; o['MetadataCountryCode']='CN'
    o['DownloadImagesInAdvance']=True
    o['EnableChapterImageExtraction']=False; o['ExtractChapterImagesDuringLibraryScan']=False
    o['EnableRealtimeMonitor']=False
    o['TypeOptions']=MOVIE_TO if L.get('CollectionType')=='movies' else TV_TO
    req('/emby/Library/VirtualFolders/LibraryOptions', {'Id':L['ItemId'],'LibraryOptions':o}, token=token, method='POST')
    log('options applied:', name)
# 2) 删测试库
for name in ['测试','小批量测试']:
    if name in libs:
        try:
            req('/emby/Library/VirtualFolders?name='+urllib.parse.quote(name), token=token, method='DELETE')
            log('library deleted:', name)
        except Exception as e:
            log('delete failed:', name, e)
libs={L['Name']:L for L in req('/emby/Library/VirtualFolders', token=token)}
log('libraries now:', list(libs.keys()))
def avail_mb():
    for line in open('/proc/meminfo'):
        if line.startswith('MemAvailable'):
            return int(line.split()[1])//1024
def disk_gb():
    return shutil.disk_usage('/').free/1e9
def scan_running():
    try:
        for t in req('/emby/ScheduledTasks', token=token):
            if t.get('State')=='Running':
                return t.get('Name'), t.get('CurrentProgressPercentage')
    except Exception as e:
        log('task poll err', e)
    return None
def counts(libid):
    out={}
    for typ in ['Movie','Series','Episode']:
        r=req(f'/emby/Users/{uid}/Items?ParentId={libid}&Recursive=true&IncludeItemTypes={typ}&Limit=1', token=token)
        out[typ]=r.get('TotalRecordCount')
    return out
def poster_sample(libid, typ):
    r=req(f'/emby/Users/{uid}/Items?ParentId={libid}&Recursive=true&IncludeItemTypes={typ}&SortBy=Random&Limit=20', token=token)
    items=r.get('Items') or []
    with_img=sum(1 for i in items if (i.get('ImageTags') or {}).get('Primary'))
    return with_img, len(items)
disk_guard_done=False
ORDER=['纪录片','综艺','动漫','电影','剧集']
for name in ORDER:
    L=libs[name]; libid=L['ItemId']
    log('=== refresh start:', name, 'counts before', counts(libid),
        'availMB', avail_mb(), 'diskGB', round(disk_gb(),2))
    req(f'/emby/Items/{libid}/Refresh?Recursive=true&MetadataRefreshMode=FullRefresh&ImageRefreshMode=FullRefresh&ReplaceAllMetadata=false&ReplaceAllImages=false',
        {}, token=token, method='POST')
    t0=time.time(); idle=0
    while True:
        time.sleep(60)
        run=scan_running()
        av=avail_mb(); dg=disk_gb()
        log(name, 'running=', run, 'availMB', av, 'diskGB', round(dg,2),
            'elapsedMin', round((time.time()-t0)/60,1))
        if av<300:
            log('WARNING memory low, waiting')
        if dg<3 and not disk_guard_done:
            disk_guard_done=True
            log('WARNING disk <3GB, disabling DownloadImagesInAdvance on all libs')
            for n2 in FIVE:
                L2=[x for x in req('/emby/Library/VirtualFolders', token=token) if x['Name']==n2][0]
                o2=L2.get('LibraryOptions') or {}; o2['DownloadImagesInAdvance']=False
                req('/emby/Library/VirtualFolders/LibraryOptions', {'Id':L2['ItemId'],'LibraryOptions':o2}, token=token, method='POST')
        if run is None:
            idle+=1
            if idle>=2 and time.time()-t0>180:
                break
        else:
            idle=0
    typ='Movie' if L.get('CollectionType')=='movies' else 'Series'
    log('=== done:', name, 'counts', counts(libid), 'poster sample', poster_sample(libid, typ),
        'availMB', avail_mb(), 'diskGB', round(disk_gb(),2))
log('ALL DONE')
