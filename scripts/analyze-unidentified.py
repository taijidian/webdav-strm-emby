import sqlite3, sys, collections, random
sys.path.insert(0, '/opt/strm')
from nameparse import parse_path
con = sqlite3.connect('file:/opt/strm/emby-config/data/library.db?mode=ro', uri=True)
rows = con.execute("""select Type, Name, Path from MediaItems
  where Type in (5,6) and Path is not null and Path like '%.strm'
  and (ProviderIds is null or ProviderIds='' or ProviderIds not like '%Tmdb%')""").fetchall()
# Series 路径是文件夹不是 strm，单独取
rows += con.execute("""select Type, Name, Path from MediaItems
  where Type=6 and Path is not null
  and (ProviderIds is null or ProviderIds='')""").fetchall()
seen=set(); uniq=[]
for r in rows:
    if r[2] in seen: continue
    seen.add(r[2]); uniq.append(r)
def cat(path):
    for k in ('纪录片','原盘','动漫','剧集','综艺','电影'):
        if '/'+k in path: return k
    return '其他'
stats = collections.Counter()
samples = collections.defaultdict(list)
for typ, name, path in uniq:
    c = cat(path)
    p = parse_path(path)
    src = p['source'] if p else 'none'
    has_year = bool(p and p.get('year'))
    stats[(c, 'total')] += 1
    stats[(c, src)] += 1
    if has_year: stats[(c, src+'+year')] += 1
    if src in ('guessit','anitopy') and len(samples[c]) < 8:
        samples[c].append((name, path[-70:], p))
for c in ('电影','原盘','剧集','动漫','综艺','纪录片','其他'):
    if stats[(c,'total')]:
        print(c, {k[1]:v for k,v in stats.items() if k[0]==c})
print('--- guessit/anitopy 样本 ---')
for c, ss in samples.items():
    for name, path, p in ss:
        print(c, '|', name, '|', path, '->', p)
