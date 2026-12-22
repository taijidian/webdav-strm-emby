#!/usr/bin/env python3
"""解析层清洗（guessit/anitopy 补现有规则）：幂等，跳过纪录片。
1) 欧美发布名电影（无中文+规格词）guessit 解析片名+年份 -> Title (Year).strm 原地改名
2) 单集混入电影/原盘路径（SxxExx）-> 移到 剧集/解析归位/<Title>/Season N/Title SxxExx.strm
内容相同去重、异内容加后缀。映射追加 rename-map-full.tsv。用法 [--dry-run] [--limit N]
运行：/opt/strm/venv/bin/python rename-parse.py"""
import os, re, sys, hashlib, shutil
sys.path.insert(0, '/opt/strm')
from nameparse import parse_name
LIB = '/opt/strm/library'
MAP = '/opt/strm/rename-map-full.tsv'
DRY = '--dry-run' in sys.argv
LIMIT = int(sys.argv[sys.argv.index('--limit')+1]) if '--limit' in sys.argv else None
SPEC_TOKEN = re.compile(r'(2160p|1080p|720p|480p|WEB-?DL|BluRay|REMUX|HEVC|x26[45]|H\.26[45]|DDP|Atmos|TrueHD|DTS)', re.I)
EP_PAT = re.compile(r'[Ss]\d{1,2}[Ee]\d{1,3}')
GARBAGE = re.compile(r'(DTS|Atmos|TrueHD|DDP|HEVC|REMUX|BluRay|WEB|FGT|7\.1|5\.1)', re.I)
CLEAN_FORM = re.compile(r'^.+ \(\d{4}\)( \{tmdb.*\})?( - \d+)?$')
CJK = re.compile(r'[\u4e00-\u9fff]')
def h(p):
    x = hashlib.md5(); x.update(open(p, 'rb').read()); return x.hexdigest()
def place(src, dst, rows, counters):
    if src == dst:
        return
    print(src, '->', dst, flush=True)
    rows.append((src, dst))
    if DRY:
        counters['moved'] += 1
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst):
        shutil.move(src, dst); counters['moved'] += 1
    elif h(src) == h(dst):
        os.remove(src); counters['deduped'] += 1
    else:
        base, ext = os.path.splitext(dst); n = 2
        while os.path.exists(f'{base} - {n}{ext}'):
            n += 1
        shutil.move(src, f'{base} - {n}{ext}'); counters['suffixed'] += 1
counters = {'moved': 0, 'deduped': 0, 'suffixed': 0, 'skipped': 0}
rows = []; count = 0
for dp, dirs, files in os.walk(LIB):
    if '纪录片' in dp or '解析归位' in dp:
        continue
    # 只处理电影类库路径；剧集/动漫/综艺库内单集位置正确（文件夹名带原盘字样也排除）
    if any(k in dp for k in ('/剧集/', '/动漫/', '/综艺/')):
        continue
    if not any(k in dp for k in ('/电影/', '/原盘电影/', '/原盘&大包/', '/移动111/', '/影视')):
        continue
    for f in files:
        if not f.lower().endswith('.strm'):
            continue
        stem = f[:-5]
        if CLEAN_FORM.match(stem):
            continue
        is_ep = bool(EP_PAT.search(stem))
        is_western_movie = bool(SPEC_TOKEN.search(stem)) and not CJK.search(stem)
        if not (is_ep or is_western_movie):
            continue
        parent = os.path.basename(dp)
        p = parse_name(stem, parent, is_anime='/动漫/' in dp)
        if not p or p['source'] == 'rule':
            counters['skipped'] += 1
            continue
        title = p['title']
        if GARBAGE.search(title) or len(title) < 2:
            counters['skipped'] += 1
            continue
        src = os.path.join(dp, f)
        if is_ep and p.get('season') is not None and p.get('episode') is not None:
            if '/不限速 最全库11111/' not in dp:
                counters['skipped'] += 1
                continue
            root = dp.split('/不限速 最全库11111/')[0] + '/不限速 最全库11111'
            dst = os.path.join(root, '剧集', '解析归位', title,
                               f"Season {p['season']}",
                               f"{title} S{p['season']:02d}E{p['episode']:02d}.strm")
        elif is_western_movie and p.get('year') and p.get('episode') is None \
                and not re.search(r'[Ss]\d{1,2}(?![Ee]\d)', stem) \
                and not re.search(r'(第.季|Season)', parent) \
                and not re.match(r'^\d', title):
            if len(title) < 4 and not CJK.search(title):
                counters['skipped'] += 1
                continue
            dst = os.path.join(dp, f"{title} ({p['year']}).strm")
        else:
            counters['skipped'] += 1
            continue
        count += 1
        if LIMIT and count > LIMIT:
            continue
        place(src, dst, rows, counters)
if rows and not DRY:
    with open(MAP, 'a', encoding='utf-8') as fh:
        for a, b in rows:
            fh.write(f'{a}\t{b}\n')
print(counters, 'candidates=', count, 'dry=', DRY)
