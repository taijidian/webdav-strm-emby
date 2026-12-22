#!/usr/bin/env python3
"""规格词/纯数字作文件名的 STRM（如 4K.strm、1080.strm、2160p...）用父文件夹片名+年份改名。幂等。
跳过纪录片路径。用法 [--dry-run] [--limit N]"""
import os, re, sys, hashlib
LIB='/opt/strm/library'
MAP='/opt/strm/rename-map-full.tsv'
DRY='--dry-run' in sys.argv
LIMIT=int(sys.argv[sys.argv.index('--limit')+1]) if '--limit' in sys.argv else None
SPEC=re.compile(r'^(2160p|1080p|720p|480p|4K|8K|UHD|HDR|REMUX|BluRay|WEB-?DL|HEVC|x26[45]|H\.?26[45]|480|720|1080|2160)(\..*)?$',re.I)
YEARFILE=re.compile(r'^(\d{4})[\s._-](2160p|1080p|720p|4K|UHD|HDR|WEB|BluRay|REMUX)',re.I)
def parse_parent(name):
    name=re.sub(r'[`·]','',name)
    m=re.match(r'^(.+?)[\s._\-\[\(（【]((?:19|20)\d{2})[\]\)）】]?\s*(电影|剧场版)?\s*$',name)
    if m:
        t=m.group(1).strip(' ._-')
        t=re.sub(r'^(GN|HD|BD)[\s._-]','',t)
        if len(t)>=2: return t,m.group(2)
    m=re.search(r'((?:19|20)\d{2})',name)
    if m:
        t=name[:m.start()].strip(' ._-【[(')
        if len(t)>=2: return t,m.group(1)
    return None
def h(p):
    x=hashlib.md5(); x.update(open(p,'rb').read()); return x.hexdigest()
moved=deduped=suffixed=skipped=0; rows=[]; count=0
for dp,dirs,files in os.walk(LIB):
    if '纪录片' in dp: continue
    for f in files:
        if not f.lower().endswith('.strm'): continue
        stem=f[:-5]
        ym=YEARFILE.match(stem)
        if not (SPEC.match(stem) or ym): continue
        # 纯数字集号（1-3位）不改：剧集单集
        if re.fullmatch(r'\d+',stem) and stem not in ('480','720','1080','2160'): continue
        parent=os.path.basename(dp)
        parsed=parse_parent(parent)
        if not parsed and ym and len(parent)>=2 and not SPEC.match(parent):
            # 父文件夹是片名无年份，文件带年份
            parsed=(parent.strip(), ym.group(1))
        if not parsed and SPEC.match(parent):
            parsed=parse_parent(os.path.basename(os.path.dirname(dp)))
        if not parsed:
            skipped+=1; continue
        title,year=parsed
        if ym and not SPEC.match(stem): year=ym.group(1)
        newname=f"{title} ({year}).strm"
        src=os.path.join(dp,f); dst=os.path.join(dp,newname)
        if src==dst: continue
        count+=1
        if LIMIT and count>LIMIT: break
        if not os.path.exists(dst):
            print(src,'->',dst)
            if not DRY: os.rename(src,dst)
            rows.append((src,dst)); moved+=1
        elif h(src)==h(dst):
            print(src,'-> dedupe delete')
            if not DRY: os.remove(src)
            rows.append((src,dst+' [dedupe-delete]')); deduped+=1
        else:
            n=2
            while os.path.exists(os.path.join(dp,f"{title} ({year}) - {n}.strm")): n+=1
            nd=os.path.join(dp,f"{title} ({year}) - {n}.strm")
            print(src,'->',nd)
            if not DRY: os.rename(src,nd)
            rows.append((src,nd)); suffixed+=1
    if LIMIT and count>LIMIT: break
print(f"moved={moved} deduped={deduped} suffixed={suffixed} skipped(no-title)={skipped}")
if not DRY and rows:
    with open(MAP,'a',encoding='utf-8') as fh:
        for a,b in rows: fh.write(f"{a}\t{b}\n")
