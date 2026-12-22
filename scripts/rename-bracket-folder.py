#!/usr/bin/env python3
"""全角括号年份文件夹名清理：片名（2025）〔18G〕/片名（2025）HDR 等 -> 片名 (2025)。
全角括号让 Emby 解析不了年份、刮削失败。幂等，跳过纪录片，已带 {tmdbid-} 的不动。
目标已存在时合并（同内容去重、异内容加后缀）。用法 [--dry-run] [--limit N]"""
import os, re, sys, hashlib, shutil
LIB='/opt/strm/library'
MAP='/opt/strm/rename-map-full.tsv'
DRY='--dry-run' in sys.argv
LIMIT=int(sys.argv[sys.argv.index('--limit')+1]) if '--limit' in sys.argv else None
MATCH=sys.argv[sys.argv.index('--match')+1] if '--match' in sys.argv else None
PAT=re.compile(r'^(.+?)（((?:19|20)\d{2})）(.*)$')
def h(p):
    x=hashlib.md5(); x.update(open(p,'rb').read()); return x.hexdigest()
def clean_title(t):
    t=t.strip()
    t=re.sub(r'^[A-Z] (?=[\u4e00-\u9fff])','',t)  # N 南京照相馆 前缀字母
    return t
moved=merged=deduped=suffixed=skipped=0; rows=[]; count=0
# 自底向上，避免父目录改名后子路径失效
alldirs=[]
for dp,dirs,files in os.walk(LIB):
    if '纪录片' in dp: continue
    for d in dirs:
        if '纪录片' in d: continue
        alldirs.append(os.path.join(dp,d))
alldirs.sort(key=lambda p:-p.count('/'))
for src in alldirs:
    name=os.path.basename(src)
    if '{tmdb' in name: continue
    m=PAT.match(name)
    if not m: continue
    title,year,suffix=m.group(1),m.group(2),m.group(3)
    title=clean_title(title)
    if len(title)<1: skipped+=1; continue
    dst=os.path.join(os.path.dirname(src),f'{title} ({year})')
    if src==dst: continue
    if MATCH and MATCH not in src: continue
    count+=1
    if LIMIT and count>LIMIT: continue
    if not os.path.exists(dst):
        print(src,'->',dst)
        if not DRY: os.rename(src,dst)
        rows.append((src,dst)); moved+=1
    else:
        # 合并：逐文件移入
        print(src,'-> merge into',dst)
        if not DRY:
            for dp,dirs,files in os.walk(src):
                rel=os.path.relpath(dp,src)
                for f in files:
                    s=os.path.join(dp,f); t=os.path.join(dst,rel,f)
                    os.makedirs(os.path.dirname(t),exist_ok=True)
                    if not os.path.exists(t):
                        shutil.move(s,t); merged+=1
                    elif h(s)==h(t):
                        os.remove(s); deduped+=1
                    else:
                        base,ext=os.path.splitext(t); n=2
                        while os.path.exists(f'{base} - {n}{ext}'): n+=1
                        shutil.move(s,f'{base} - {n}{ext}'); suffixed+=1
            shutil.rmtree(src,ignore_errors=True)
        rows.append((src,dst+' [merge]'))
if rows and not DRY:
    with open(MAP,'a',encoding='utf-8') as fh:
        for a,b in rows: fh.write(f'{a}\t{b}\n')
print(f'moved={moved} merged_files={merged} deduped={deduped} suffixed={suffixed} skipped={skipped} total_candidates={count} dry={DRY}')
