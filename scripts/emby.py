import urllib.request,json,re
raw=open('/opt/strm/emby-admin.txt').read(); pw=None
for line in raw.splitlines():
    m=re.search(r'(?:password|密码)[:：=]\s*(\S+)',line,re.I)
    if m: pw=m.group(1)
if not pw:
    ls=[l.strip() for l in raw.splitlines() if l.strip() and 'admin' not in l]; pw=ls[-1].split()[-1]
def req(path,data=None,token=None,method=None,base='http://127.0.0.1:8097/emby'):
    r=urllib.request.Request(base+path,
        data=json.dumps(data).encode() if data is not None else None,
        method=method or ('POST' if data is not None else 'GET'),
        headers={'Content-Type':'application/json','X-Emby-Authorization':'Emby Client="d", Device="d", DeviceId="d1", Version="1.0"'+(f', Token="{token}"' if token else '')})
    with urllib.request.urlopen(r,timeout=180) as resp:
        b=resp.read(); return json.loads(b) if b else {}
def login():
    a=req('/Users/AuthenticateByName',{'Username':'admin','Pw':pw}); return a['AccessToken'],a['User']['Id']
