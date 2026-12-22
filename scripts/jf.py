#!/usr/bin/env python3
"""Jellyfin 建库 + 刷新工具。用法: jf.py libraries|refresh|status"""
import json, sys, urllib.parse, urllib.request, urllib.error

BASE = 'http://127.0.0.1:8096'
AUTH_HDR = 'MediaBrowser Client="strm-setup", Device="vps", DeviceId="strm-setup", Version="1.0"'

LIBRARIES = [
    # (库名, collectionType 或 None, /media 下路径)
    ('电影', 'movies', '/media/不限速 最全库11111/电影'),
    ('剧集', 'tvshows', '/media/不限速 最全库11111/剧集'),
    ('动漫', 'tvshows', '/media/不限速 最全库11111/动漫'),
    ('纪录片', 'movies', '/media/不限速 最全库11111/纪录片'),
    ('综艺', 'tvshows', '/media/不限速 最全库11111/综艺'),
    ('原盘电影', 'movies', '/media/不限速 最全库11111/原盘电影'),
    ('原盘大包', 'movies', '/media/不限速 最全库11111/原盘&大包'),
    ('电影和电视剧', None, '/media/不限速 最全库11111/电影和电视剧'),
    ('影视14', None, '/media/影视14'),
    ('影视15', None, '/media/影视15'),
    ('移动111', None, '/media/移动111'),
]

def req(method, path, data=None, token=None):
    headers = {'Content-Type': 'application/json', 'Authorization': AUTH_HDR}
    if token:
        headers['Authorization'] = AUTH_HDR + f', Token="{token}"'
    r = urllib.request.Request(BASE + path, method=method,
        data=json.dumps(data).encode() if data is not None else None,
        headers=headers)
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            body = resp.read().decode()
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:500]

def auth():
    pwd = [l.strip().split('=', 1)[1] for l in open('/opt/strm/emby-admin.txt')
           if l.startswith('password=')][0]
    s, res = req('POST', '/Users/AuthenticateByName', {'Username': 'admin', 'Pw': pwd})
    assert s == 200, f'auth failed {s} {res}'
    return res['AccessToken'], res['User']['Id']

def libraries():
    token, _ = auth()
    s, existing = req('GET', '/Library/VirtualFolders', token=token)
    have = {v['Name'] for v in existing} if isinstance(existing, list) else set()
    print('existing:', sorted(have))
    options = {
        'EnableRealtimeMonitor': False,
        'EnableChapterImageExtraction': False,
        'ExtractChapterImagesDuringLibraryScan': False,
        'EnableTrickplayImageExtraction': False,
        'ExtractTrickplayImagesDuringLibraryScan': False,
        'PreferredMetadataLanguage': 'zh',
        'MetadataCountryCode': 'CN',
        'SaveLocalMetadata': False,
    }
    for name, ctype, path in LIBRARIES:
        if name in have:
            print('skip exists', name)
            continue
        q = {'name': name, 'paths': path, 'refreshLibrary': 'false'}
        if ctype:
            q['collectionType'] = ctype
        s, res = req('POST', '/Library/VirtualFolders?' + urllib.parse.urlencode(q),
                     {'LibraryOptions': options}, token=token)
        print('create', name, s, '' if s in (200, 204) else res)

def refresh():
    token, _ = auth()
    s, res = req('POST', '/Library/Refresh', token=token)
    print('refresh', s)

def status():
    token, uid = auth()
    s, folders = req('GET', '/Library/VirtualFolders', token=token)
    for v in folders:
        print(v['Name'], v.get('CollectionType'), v.get('Locations'))
    s, counts = req('GET', '/Items/Counts', token=token)
    print('counts', counts)
    s, tasks = req('GET', '/ScheduledTasks', token=token)
    for t in tasks:
        if t.get('State') == 'Running':
            print('running task:', t['Name'], t.get('CurrentProgressPercentage'))

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'status'
    {'libraries': libraries, 'refresh': refresh, 'status': status}[cmd]()
