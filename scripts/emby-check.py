import urllib.request, json, re, collections, sys, time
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
        headers={'Content-Type':'application/json','X-Emby-Authorization':'Emby Client="diag", Device="diag", DeviceId="diag1", Version="1.0"'+(f', Token="{token}"' if token else '')})
    with urllib.request.urlopen(r, timeout=180) as resp:
        b=resp.read(); return json.loads(b) if b else {}
auth=req('/Users/AuthenticateByName',{'Username':'admin','Pw':pw})
token=auth['AccessToken']; uid=auth['User']['Id']
BAD=re.compile(r'^(蓝光原盘|蓝光压制|原盘|压制|2160p|1080p|720p|480p|4K原盘|4K|UHD|HDR|REMUX|BluRay|WEB-?DL|WEBRip|HEVC|x265|x264|HDR10|DV|IMAX|国配|中字|双语|内封|外挂|特效字幕|杜比视界|高码|原盘REMUX|蓝光|BDMV|ISO)',re.I)
def check():
    views={v['Name']:v['Id'] for v in req(f'/Users/{uid}/Views',token=token)['Items']}
    items=[]; start=0
    while True:
        r=req(f"/Users/{uid}/Items?ParentId={views['电影']}&Recursive=true&IncludeItemTypes=Movie&Fields=Path,PremiereDate,ProviderIds&StartIndex={start}&Limit=2000",token=token)
        items+=r['Items']
        if len(items)>=r['TotalRecordCount'] or not r['Items']: break
        start+=2000
    bad=[i for i in items if BAD.match(i['Name'].strip()) or re.fullmatch(r'\d+',i['Name'].strip())]
    dated=sum(1 for i in items if i.get('PremiereDate'))
    poster=sum(1 for i in items if i.get('ImageTags',{}).get('Primary'))
    print('电影总数',len(items),'坏名',len(bad),'日期',f"{dated/len(items)*100:.2f}%",'海报',f"{poster/len(items)*100:.2f}%")
    for n,c in collections.Counter(i['Name'] for i in bad).most_common(12): print(' ',c,repr(n))
    return views,items,bad
if len(sys.argv)>1 and sys.argv[1]=='refresh':
    libs=req('/Library/VirtualFolders',token=token)
    for L in libs:
        if L['Name']=='电影':
            req(f"/Items/{L['ItemId']}/Refresh?Recursive=true&MetadataRefreshMode=Default&ImageRefreshMode=Default&ReplaceAllMetadata=false&ReplaceAllImages=false",{},token=token,method='POST')
            print('refresh queued 电影')
elif len(sys.argv)>1 and sys.argv[1]=='wait':
    for _ in range(40):
        run=[t for t in req('/ScheduledTasks',token=token) if t.get('State')=='Running']
        print('running',[(t['Name'],round(t.get('CurrentProgressPercentage') or 0,1)) for t in run])
        if not run: break
        time.sleep(30)
    check()
elif len(sys.argv)>1 and sys.argv[1]=='sample':
    views={v['Name']:v['Id'] for v in req(f'/Users/{uid}/Views',token=token)['Items']}
    for q in sys.argv[2:]:
        r=req(f"/Users/{uid}/Items?ParentId={views['电影']}&Recursive=true&IncludeItemTypes=Movie&SearchTerm={urllib.parse.quote(q)}&Fields=Path,PremiereDate,ProviderIds&Limit=5",token=token)
        for i in r['Items']:
            print(q,'->',i['Name'],i.get('PremiereDate'),'poster',bool(i.get('ImageTags',{}).get('Primary')),'tmdb',(i.get('ProviderIds') or {}).get('Tmdb'),'|',(i.get('Path') or '')[-70:])
    latest=req(f"/Users/{uid}/Items/Latest?ParentId={views['电影']}&Limit=16",token=token)
    print('Latest电影',len(latest),[i['Name'] for i in latest[:5]])
else:
    check()
