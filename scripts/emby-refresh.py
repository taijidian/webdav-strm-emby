#!/usr/bin/env python3
# 每日增量后刷新 Emby 五库（新 STRM 入库 + 新条目刮削）
import urllib.request, json, re, sys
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
                 'X-Emby-Authorization':'Emby Client="sync", Device="sync", DeviceId="sync1", Version="1.0"'+(f', Token="{token}"' if token else '')})
    with urllib.request.urlopen(r, timeout=120) as resp:
        b=resp.read(); return json.loads(b) if b else {}
auth=req('/emby/Users/AuthenticateByName', {'Username':'admin','Pw':pw})
token=auth['AccessToken']
libs=req('/emby/Library/VirtualFolders', token=token)
for L in libs:
    if L['Name'] in ('电影','剧集','动漫','纪录片','综艺'):
        req(f"/emby/Items/{L['ItemId']}/Refresh?Recursive=true&MetadataRefreshMode=Default&ImageRefreshMode=Default&ReplaceAllMetadata=false&ReplaceAllImages=false", {}, token=token, method='POST')
        print('refresh queued:', L['Name'], flush=True)
