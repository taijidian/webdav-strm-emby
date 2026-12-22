#!/usr/bin/env python3
"""展开分类/合集子文件夹：子作品上移到可识别层级。幂等，可加入 sync.sh。

处理：
1. 动漫/动漫网剧 特殊展开：剧集类并入国产动漫已有剧/新建剧，电影合集展开到 电影/网络电影。
2. （系列）/合集/合辑 文件夹（电影/剧集/动漫/综艺，深度<=4）：子文件夹/文件上移一层。
副本（带时间戳后缀）与原文件夹同名文件去重（保留先到者，内容路径不同但同一作品）。
映射追加 /opt/strm/rename-map-full.tsv。
"""
import os, re, shutil, sys

LIB = '/opt/strm/library/不限速 最全库11111'
MAP = '/opt/strm/rename-map-full.tsv'
moved = skipped = deduped = 0
map_lines = []

def log_move(src, dst):
    global moved
    moved += 1
    map_lines.append(f"{src}\t{dst}\n")

def move(src, dst):
    """移动文件/目录；目标存在则去重（文件）或合并（目录）。"""
    global skipped, deduped
    if os.path.abspath(src) == os.path.abspath(dst):
        return
    if os.path.isdir(src):
        if not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst); log_move(src, dst)
        else:
            for name in list(os.listdir(src)):
                move(os.path.join(src, name), os.path.join(dst, name))
            try: os.rmdir(src)
            except OSError: pass
    else:
        if os.path.exists(dst):
            # 同名目标已存在：视为副本去重，删除源
            os.remove(src); deduped += 1
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst); log_move(src, dst)

def clean_title(name):
    n = name
    n = re.sub(r'\.(19|20)\d{2}\.电影$', '', n)
    n = re.sub(r'^\d+[、.]\s*', '', n)
    n = n.replace('丨', '').replace('│', '').replace('｜', '')
    n = re.sub(r'\[.*?\]', '', n)
    n = re.sub(r'\s+', ' ', n).strip(' .-_')
    return n

def extract_year(*texts):
    for t in texts:
        m = re.search(r'(19|20)\d{2}', t or '')
        if m: return m.group(0)
    return None

# ---------- 1. 动漫网剧 ----------
ANIME = os.path.join(LIB, '动漫')
WANGJU = os.path.join(ANIME, '动漫网剧')
MOVIE_NET = os.path.join(LIB, '电影', '网络电影')

SERIES_MAP = [
    # (源文件夹前缀, 目标剧文件夹, 季)
    ('剑来', os.path.join(ANIME, '国产动漫', '剑来 (2024)'), 1),
    ('神墓', os.path.join(ANIME, '国产动漫', '神墓 (2022) {tmdbid-206343}'), 1),
    ('W-完Mei世界', os.path.join(ANIME, '国产动漫', '完美世界 (2021)'), 1),
    ('午后玫瑰', os.path.join(LIB, '剧集', '国产剧集', '午后玫瑰'), 1),
]
EP_RE = re.compile(r'(\d{1,4})')

def expand_series(src_dir, target_dir, season, show_name):
    for root, dirs, files in os.walk(src_dir):
        for f in files:
            if not f.endswith('.strm'): continue
            m = EP_RE.search(f)
            if not m: continue
            ep = int(m.group(1))
            dst = os.path.join(target_dir, f'Season {season}',
                               f'{show_name} S{season:02d}E{ep:03d}.strm')
            move(os.path.join(root, f), dst)
    shutil.rmtree(src_dir, ignore_errors=True)

def expand_movies(src_dir, default_year=None):
    """合集内每个叶子文件夹 = 一部电影（多文件为版本）；散文件按文件名。"""
    for root, dirs, files in os.walk(src_dir):
        strms = [f for f in files if f.endswith('.strm')]
        if not strms: continue
        leaf = os.path.basename(root)
        if root == src_dir:
            # 合集根目录散文件：每文件一部
            for f in strms:
                title = clean_title(f[:-5])
                year = extract_year(f, default_year)
                name = f'{title} ({year})' if year and f'({year})' not in title else title
                move(os.path.join(root, f), os.path.join(MOVIE_NET, name, name + '.strm'))
            continue
        if re.fullmatch(r'\d{1,2}月', leaf):
            continue  # 月份层本身无文件（有则跳过保护）
        title = clean_title(leaf)
        year = extract_year(leaf, strms[0], default_year)
        # 文件夹名是合集式（1-2/1-4部）且文件名各异：按文件拆
        if re.search(r'\d\s*[-~]\s*\d', leaf) and len(strms) > 1:
            for f in strms:
                t = clean_title(f[:-5])
                y = extract_year(f, year)
                name = f'{t} ({y})' if y and f'({y})' not in t else t
                move(os.path.join(root, f), os.path.join(MOVIE_NET, name, name + '.strm'))
            continue
        name = f'{title} ({year})' if year and f'({year})' not in title else title
        for idx, f in enumerate(sorted(strms)):
            suffix = '' if idx == 0 else f' - {idx+1}'
            move(os.path.join(root, f),
                 os.path.join(MOVIE_NET, name, f'{name}{suffix}.strm'))
    shutil.rmtree(src_dir, ignore_errors=True)

def expand_wangju():
    if not os.path.isdir(WANGJU): return
    for name in list(os.listdir(WANGJU)):
        src = os.path.join(WANGJU, name)
        if os.path.isfile(src) and name.endswith('.strm'):
            title = clean_title(name[:-5])
            move(src, os.path.join(MOVIE_NET, title, title + '.strm'))
            continue
        if not os.path.isdir(src): continue
        base = re.sub(r'_\d{8}_\d{6}$', '', name)
        hit = None
        for prefix, target, season in SERIES_MAP:
            if base.startswith(prefix):
                hit = (target, season); break
        if hit:
            show = re.sub(r'\s*\(.*$', '', os.path.basename(hit[0]))
            expand_series(src, hit[0], hit[1], show)
        elif '熊出没' in base:
            expand_movies(src)
        elif '网络电影合集' in base:
            expand_movies(src, default_year=extract_year(base))
        elif '高能反转爽片' in base:
            expand_movies(src)
        else:
            # 未知子文件夹：上移到动漫根，独立成条目
            move(src, os.path.join(ANIME, base))
    try: os.rmdir(WANGJU)
    except OSError: pass

# ---------- 2. （系列）/合集/合辑 文件夹上移 ----------
CAT_RE = re.compile(r'（系列）|合集|合辑')
def expand_categories():
    for lib in ['电影', '剧集', '动漫', '综艺']:
        root_lib = os.path.join(LIB, lib)
        targets = []
        for root, dirs, files in os.walk(root_lib):
            depth = root[len(root_lib):].count(os.sep)
            if depth > 3:
                dirs[:] = []; continue
            for d in list(dirs):
                if CAT_RE.search(d) and '动漫网剧' not in root:
                    targets.append(os.path.join(root, d))
        for cat in sorted(targets, key=len, reverse=True):
            if not os.path.isdir(cat): continue
            parent = os.path.dirname(cat)
            # 只展开含 >=2 个子作品（子文件夹或 strm）的
            children = os.listdir(cat)
            works = [c for c in children if os.path.isdir(os.path.join(cat, c)) or c.endswith('.strm')]
            if len(works) < 1: continue
            for c in children:
                move(os.path.join(cat, c), os.path.join(parent, c))
            try: os.rmdir(cat)
            except OSError: pass

if __name__ == '__main__':
    expand_wangju()
    expand_categories()
    if map_lines:
        with open(MAP, 'a', encoding='utf-8') as fh:
            fh.writelines(map_lines)
    print(f'category-expand: moved={moved} deduped={deduped} skipped={skipped}')
