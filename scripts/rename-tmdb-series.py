#!/usr/bin/env python3
"""把 tmdb-<id> 子文件夹内的 Season/单集上移到剧名根文件夹，幂等。
增量 crawl 按源站原始路径重建 tmdb- 文件夹后，本脚本再次归位。
用法: rename-tmdb-series.py [--limit N] [--dry-run]
跳过路径含 纪录片 的目录（用户拍板不动纪录片识别）。"""
import os, re, sys, shutil, hashlib

LIB = '/opt/strm/library'
MAP = '/opt/strm/rename-map-full.tsv'
SKIP = '/opt/strm/rename-tmdb-skipped.tsv'
LIMIT = None; DRY = False
args = sys.argv[1:]
if '--dry-run' in args: DRY = True
if '--limit' in args: LIMIT = int(args[args.index('--limit')+1])

VERSION = re.compile(r'(普码版|高码版|国语版|中字版|杜比视界|HDR|4K|2160p|1080p|S\d{1,2}全|第[一二三四五六七八九十\d]+季|Season\s*\d+)', re.I)
AMP = re.compile(r'(&.*){1,}')
YEAR = re.compile(r'[\(（](\d{4})[\)）]')

def is_intermediate(name):
    """版本/季/混淆中间层：不是剧根"""
    if re.fullmatch(r'Season\s*\d+', name, re.I): return True
    if VERSION.search(name): return True
    if '&' in name: return True
    if re.search(r'[`·]{2,}', name): return True
    return False

def series_root(tmdb_dir):
    """从 tmdb- 目录向上找剧根：第一个非中间层且带年份或 {tmdbid-} 的祖先；
    找不到年份祖先则用直接父目录。"""
    cur = os.path.dirname(tmdb_dir)
    fallback = cur
    year_ancestors = []
    while cur and cur != LIB and len(cur) > len(LIB):
        name = os.path.basename(cur)
        if YEAR.search(name) or '{tmdbid-' in name:
            year_ancestors.append(cur)
            if not is_intermediate(name):
                return cur
        cur = os.path.dirname(cur)
    if year_ancestors:
        return year_ancestors[-1]
    return fallback

def content_hash(p):
    h = hashlib.md5()
    with open(p,'rb') as f: h.update(f.read())
    return h.hexdigest()

moved = deduped = suffixed = 0
map_rows = []; skip_rows = []

def merge_into(src_dir, dst_dir):
    """把 src_dir 内容递归合并进 dst_dir"""
    global moved, deduped, suffixed
    for name in sorted(os.listdir(src_dir)):
        s = os.path.join(src_dir, name)
        d = os.path.join(dst_dir, name)
        if os.path.isdir(s):
            if not os.path.exists(d):
                if not DRY: os.makedirs(d)
                map_rows.append((s, d))
            merge_into(s, d)
            if not DRY:
                try: os.rmdir(s)
                except OSError: pass
        else:
            if not os.path.exists(d):
                if not DRY: shutil.move(s, d)
                map_rows.append((s, d)); moved += 1
            elif content_hash(s) == content_hash(d):
                if not DRY: os.remove(s)
                map_rows.append((s, d + ' [dedupe-delete]')); deduped += 1
            else:
                stem, ext = os.path.splitext(name)
                n = 2
                while os.path.exists(os.path.join(dst_dir, f"{stem} - {n}{ext}")):
                    cand = os.path.join(dst_dir, f"{stem} - {n}{ext}")
                    if content_hash(s) == content_hash(cand):
                        if not DRY: os.remove(s)
                        map_rows.append((s, cand + ' [dedupe-delete]')); deduped += 1
                        break
                    n += 1
                else:
                    nd = os.path.join(dst_dir, f"{stem} - {n}{ext}")
                    if not DRY: shutil.move(s, nd)
                    map_rows.append((s, nd)); suffixed += 1

def episode_tmdb_id(tmdb_dir):
    ids = set()
    for dp, _, files in os.walk(tmdb_dir):
        for f in files:
            m = re.search(r'tmdbid[-_ ](\d+)', f)
            if m: ids.add(m.group(1))
    return ids.pop() if len(ids) == 1 else None

targets = []
for dp, dirs, files in os.walk(LIB):
    for d in list(dirs):
        if re.fullmatch(r'tmdb-\d+', d):
            full = os.path.join(dp, d)
            if '纪录片' in full:
                skip_rows.append((full, '纪录片跳过'))
            else:
                targets.append(full)
            dirs.remove(d)
targets.sort()
print(f"tmdb- 目录 {len(targets)} 个 (跳过纪录片 {len(skip_rows)})")
if LIMIT: targets = targets[:LIMIT]

for t in targets:
    if not os.path.isdir(t): continue
    root = series_root(t)
    tid = re.fullmatch(r'tmdb-(\d+)', os.path.basename(t)).group(1)
    ep_id = episode_tmdb_id(t)
    print(f"{t} -> root {root} (dir id {tid}, episode id {ep_id})")
    if os.path.abspath(root) == os.path.abspath(os.path.dirname(t)) or root in t:
        merge_into(t, root)
    else:
        merge_into(t, root)
    if not DRY:
        try: os.rmdir(t)
        except OSError: skip_rows.append((t, '合并后非空'))
        # 清理空的中间层（普码版/Season 等）直到剧根
        cur = os.path.dirname(t)
        while cur != root and len(cur) > len(root):
            try:
                os.rmdir(cur); map_rows.append((cur, '[empty-dir-removed]'))
            except OSError:
                break
            cur = os.path.dirname(cur)
    # 剧根补 {tmdbid-} 后缀：仅当单集 id 与目录 id 一致或无单集 id，且根名无后缀
    use_id = ep_id or tid
    root_base = os.path.basename(root).replace('&','')
    root_base = re.sub(r'\s*(普码版|高码版|第[一二三四五六七八九十\d]+季|S\d{1,2}全)\s*', ' ', root_base).strip()
    if (ep_id is None or ep_id == tid) and YEAR.search(root_base) and (root_base != os.path.basename(root) or '{tmdb' not in root_base):
        suffix = '' if '{tmdb' in root_base else f" {{tmdbid-{use_id}}}"
        new_root = os.path.join(os.path.dirname(root), root_base + suffix)
        if not os.path.exists(new_root):
            print(f"  root rename {root} -> {new_root}")
            if not DRY: os.rename(root, new_root)
            map_rows.append((root, new_root))
        else:
            skip_rows.append((root, f'补后缀目标已存在 {new_root}'))

print(f"moved={moved} deduped={deduped} suffixed={suffixed} map={len(map_rows)} skip={len(skip_rows)}")
if not DRY and map_rows:
    with open(MAP, 'a', encoding='utf-8') as f:
        for a, b in map_rows: f.write(f"{a}\t{b}\n")
if skip_rows:
    with open(SKIP, 'a', encoding='utf-8') as f:
        for a, b in skip_rows: f.write(f"{a}\t{b}\n")

# 根文件夹改名会使同批后续目标路径失效，自动再跑一轮直到无 tmdb- 目录
if not DRY and not LIMIT and int(os.environ.get('TMDB_PASS','0')) < 3:
    remaining = []
    for dp, dirs, files in os.walk(LIB):
        for d in dirs:
            if re.fullmatch(r'tmdb-\d+', d) and '纪录片' not in os.path.join(dp,d):
                remaining.append(os.path.join(dp,d))
    if remaining:
        print(f"仍有 {len(remaining)} 个 tmdb- 目录，再跑一轮")
        os.environ['TMDB_PASS'] = str(int(os.environ.get('TMDB_PASS','0'))+1)
        os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)])
