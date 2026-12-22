#!/usr/bin/env python3
"""电影库纯数字/上中下文件名（剧集单集混入电影库）修复。幂等，跳过纪录片。
- 鬼灭之刃附全系列四篇：移入动漫库已有剧集对应 Season 作附版（双版本保留）
- 其他纯数字集号：原地改名为「父文件夹清理名 E##」
- 上/中/下：改名为「祖父文件夹 父文件夹清理名 上/中/下」
用法 [--dry-run] [--limit N]"""
import os, re, sys, hashlib, shutil
LIB='/opt/strm/library'
MAP='/opt/strm/rename-map-full.tsv'
DRY='--dry-run' in sys.argv
LIMIT=int(sys.argv[sys.argv.index('--limit')+1]) if '--limit' in sys.argv else None
ANIME='/opt/strm/library/不限速 最全库11111/动漫/日韩动漫/G/鬼灭之刃 (2019) {tmdbid-85937}【REMUX版】'
KIMETSU=[('立志篇',1),('无限列车篇',2),('游郭篇',3),('锻刀村篇',4)]
def h(p):
    x=hashlib.md5(); x.update(open(p,'rb').read()); return x.hexdigest()
def clean_parent(name):
    name=re.sub(r'^[A-Z]-','',name)
    name=re.sub(r'【\d+】',' ',name)
    name=re.sub(r'[（(]\d+集全?[）)]','',name)
    name=re.sub(r'\d+集$','',name.strip())
    name=re.sub(r'（无弹幕版）','',name)
    return re.sub(r'\s+',' ',name).strip()
moved=deduped=suffixed=skipped=0; rows=[]; count=0
for dp,dirs,files in os.walk(LIB):
    if '纪录片' in dp: continue
    # 只处理电影库路径（动漫/剧集库纯数字集号是正常单集）
    if '/电影/' not in dp and not dp.endswith('/电影'): continue
    for f in sorted(files):
        if not f.lower().endswith('.strm'): continue
        stem=f[:-5]
        src=os.path.join(dp,f); dst=None
        if re.fullmatch(r'\d{1,3}',stem):
            ep=int(stem)
            season=None
            if '鬼灭之刃' in dp:
                for arc,s in KIMETSU:
                    if arc in os.path.basename(dp): season=s
            if season and os.path.isdir(ANIME):
                dst=os.path.join(ANIME,f'Season {season}',f'鬼灭之刃 (2019) S{season:02d}E{ep:02d} - 附全系列版.strm')
            else:
                title=clean_parent(os.path.basename(dp))
                if len(title)<2: skipped+=1; continue
                dst=os.path.join(dp,f'{title} E{ep:02d}.strm')
        elif stem in ('上','中','下'):
            gp=clean_parent(os.path.basename(os.path.dirname(dp)))
            parent=clean_parent(os.path.basename(dp))
            if len(gp)<2: skipped+=1; continue
            dst=os.path.join(dp,f'{gp} {parent} {stem}.strm')
        else:
            continue
        if src==dst: continue
        count+=1
        if LIMIT and count>LIMIT: continue
        if not os.path.exists(dst):
            print(src,'->',dst)
            if not DRY:
                os.makedirs(os.path.dirname(dst),exist_ok=True)
                shutil.move(src,dst)
            rows.append((src,dst)); moved+=1
        elif h(src)==h(dst):
            print(src,'-> dedupe delete')
            if not DRY: os.remove(src)
            rows.append((src,dst+' [dedupe-delete]')); deduped+=1
        else:
            base,ext=os.path.splitext(dst); n=2
            while os.path.exists(f'{base} - {n}{ext}'): n+=1
            dst2=f'{base} - {n}{ext}'
            print(src,'->',dst2)
            if not DRY: shutil.move(src,dst2)
            rows.append((src,dst2)); suffixed+=1
if rows and not DRY:
    with open(MAP,'a',encoding='utf-8') as fh:
        for a,b in rows: fh.write(f'{a}\t{b}\n')
print(f'moved={moved} deduped={deduped} suffixed={suffixed} skipped={skipped} dry={DRY}')
