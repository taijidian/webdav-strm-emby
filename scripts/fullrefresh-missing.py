import sys,json,time,re
sys.path.insert(0,'/opt/strm'); from emby import req,login
from concurrent.futures import ThreadPoolExecutor
def log(m): print(time.strftime('%H:%M:%S'),m,flush=True)
token,uid=login()
views={v['Name']:v['Id'] for v in req(f'/Users/{uid}/Views',token=token)['Items']}
items=[];start=0
while True:
    r=req(f"/Users/{uid}/Items?ParentId={views['电影']}&Recursive=true&IncludeItemTypes=Movie&Fields=PremiereDate&StartIndex={start}&Limit=2000",token=token)
    items+=r['Items'];start+=len(r['Items'])
    if start>=r['TotalRecordCount'] or not r['Items']: break
miss=[i['Id'] for i in items if not i.get('PremiereDate')]
log(f'movies {len(items)} missing date {len(miss)}')
def avail():
    for line in open('/proc/meminfo'):
        if line.startswith('MemAvailable'): return int(line.split()[1])//1024
def refresh(id_):
    try:
        req(f'/Items/{id_}/Refresh?Recursive=false&MetadataRefreshMode=FullRefresh&ImageRefreshMode=Default&ReplaceAllMetadata=false&ReplaceAllImages=false',{},token=token)
        return 1
    except Exception: return 0
for i in range(0,len(miss),400):
    while avail()<300:
        log(f'pause avail {avail()}MB'); time.sleep(60)
    chunk=miss[i:i+400]
    with ThreadPoolExecutor(max_workers=16) as ex: n=sum(ex.map(refresh,chunk))
    log(f'queued {i+len(chunk)}/{len(miss)} ok={n} avail={avail()}MB')
    time.sleep(240)  # let Emby process before next chunk
log('ALL QUEUED')
