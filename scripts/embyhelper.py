import urllib.request, urllib.parse, json, re, sys, time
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
        b=resp.read(); return json.loads(b) if b else {}
auth=req('/Users/AuthenticateByName', {'Username':'admin','Pw':pw})
token=auth['AccessToken']; uid=auth['User']['Id']
cmd=sys.argv[1]
if cmd=='refresh':
    libs={L['Name']:L['ItemId'] for L in req('/Library/VirtualFolders', token=token)}
    for name in sys.argv[2:]:
        req(f"/Items/{libs[name]}/Refresh?Recursive=true&MetadataRefreshMode=Default&ImageRefreshMode=Default&ReplaceAllMetadata=false&ReplaceAllImages=false", {}, token=token, method='POST')
        print('refresh queued',name)
elif cmd=='tasks':
    for t in req('/ScheduledTasks', token=token):
        if t.get('State')=='Running': print('RUNNING',t['Name'],round(t.get('CurrentProgressPercentage') or 0,1))
    print('done-check')
elif cmd=='search':
    q=sys.argv[2]
    r=req(f"/Users/{uid}/Items?SearchTerm={urllib.parse.quote(q)}&Recursive=true&IncludeItemTypes=Series,Movie&Fields=Path,ProviderIds,PremiereDate,BackdropImageTags&Limit=10", token=token)
    for i in r['Items']:
        print(i['Name'],'|',i.get('ProviderIds'),'|',i.get('PremiereDate'),'| poster',bool(i.get('ImageTags')),'backdrop',len(i.get('BackdropImageTags') or []),'|',(i.get('Path') or '')[-60:])
elif cmd=='latest':
    views={v['Name']:v['Id'] for v in req(f'/Users/{uid}/Views', token=token)['Items']}
    for lib in sys.argv[2:]:
        r=req(f"/Users/{uid}/Items/Latest?ParentId={views[lib]}&Limit=16", token=token)
        print(lib,'latest',len(r),[i['Name'] for i in r[:5]])
elif cmd=='play':
    q=sys.argv[2]
    r=req(f"/Users/{uid}/Items?SearchTerm={urllib.parse.quote(q)}&Recursive=true&IncludeItemTypes=Episode,Movie&Limit=1", token=token)
    i=r['Items'][0]
    print('item',i['Name'],i['Id'])
    print('PLAYID',i['Id'],'TOKENLEN',len(token))
    open('/tmp/playinfo.txt','w').write(i['Id']+'\n'+token)

if cmd=='fullrefresh-search':
    q=sys.argv[2]
    r=req(f"/Users/{uid}/Items?SearchTerm={urllib.parse.quote(q)}&Recursive=true&IncludeItemTypes=Series&Limit=5", token=token)
    for i in r['Items']:
        req(f"/Items/{i['Id']}/Refresh?Recursive=true&MetadataRefreshMode=FullRefresh&ImageRefreshMode=FullRefresh&ReplaceAllMetadata=false&ReplaceAllImages=false", {}, token=token, method='POST')
        print('fullrefresh queued',i['Name'],i['Id'])
