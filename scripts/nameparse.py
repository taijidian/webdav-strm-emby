#!/usr/bin/env python3
"""影视文件名解析层：现有中文规则优先，guessit/anitopy 只补解析失败的。

parse_name(stem, parent_name=None, is_anime=False) -> dict|None
  返回 {title, year, season, episode, source} 或 None（解析不可靠）
source: 'rule'（现有规则）/ 'guessit' / 'anitopy'

运行环境：/opt/strm/venv/bin/python（guessit+anitopy 装在 venv）。
无 venv 时 guessit/anitopy 自动降级为不可用，只走规则。
"""
import os, re

try:
    from guessit import guessit as _guessit
except Exception:
    _guessit = None
try:
    import anitopy as _anitopy
except Exception:
    _anitopy = None

SPEC = re.compile(r'^(2160p|1080p|720p|480p|4K|8K|UHD|HDR|REMUX|BluRay|WEB-?DL|HEVC|x26[45]|H\.?26[45]|480|720|1080|2160)(\..*)?$', re.I)
NOISE = re.compile(r'(普码版|高码版|国语版|中字版|双版本|正式版|附全系列|蓝光原盘|蓝光压制|原盘|压制|内封[^/]*字幕|简英双语|双语字幕|特效字幕)')
YEAR = r'((?:19|20)\d{2})'

def _clean_title(t):
    if not t:
        return None
    t = t.strip(' ._-[]()（）【】')
    t = re.sub(r'^[A-Z] (?=[\u4e00-\u9fff])', '', t)
    t = NOISE.sub('', t).strip(' ._-')
    if not re.search(r'[\u4e00-\u9fff]', t):
        t = t.replace('.', ' ').replace('_', ' ')
        t = re.sub(r'\s+', ' ', t).strip()
    if len(t) < 2:
        return None
    if re.fullmatch(r'[\d\s._-]+', t):
        return None
    if SPEC.match(t):
        return None
    return t

def _rule_parse(name):
    """现有规则：Title (Year) / Title（Year）〔..〕/ Title.Year 等。"""
    if not name:
        return None
    s = re.sub(r'[`·]', '', name)
    s = re.sub(r'〔[^〕]*〕', '', s)
    # 欧美发布名（含规格词）交给 guessit，规则不抢
    if re.search(r'(2160p|1080p|720p|480p|WEB-?DL|BluRay|REMUX|HEVC|x26[45]|H\.26[45]|DDP|Atmos|TrueHD)', s, re.I):
        return None
    m = re.match(r'^(.+?)[\s._\-\[\(（【]' + YEAR + r'[\]\)）】]?\s*(.*)$', s)
    if m:
        t = _clean_title(m.group(1))
        if t:
            return {'title': t, 'year': int(m.group(2)), 'season': None,
                    'episode': None, 'source': 'rule'}
    if re.search(r'[\u4e00-\u9fff]', s) and not SPEC.match(s) \
            and not re.search(r'(2160p|1080p|720p|WEB-?DL|BluRay|REMUX|HEVC|x26[45])', s, re.I):
        t = _clean_title(s)
        if t and not re.search(r'第[一二三四五六七八九十\d]+[季集]', t):
            return {'title': t, 'year': None, 'season': None,
                    'episode': None, 'source': 'rule'}
    return None

def _guessit_parse(name):
    if _guessit is None or not name:
        return None
    try:
        g = _guessit(name)
    except Exception:
        return None
    t = _clean_title(str(g.get('title') or ''))
    if not t:
        return None
    if re.search(r'(2160p|1080p|720p|WEB|BluRay|REMUX|HEVC|普码|高码)', t, re.I):
        return None
    year = g.get('year')
    return {'title': t, 'year': int(year) if year else None,
            'season': g.get('season'), 'episode': g.get('episode'),
            'source': 'guessit'}

def _anitopy_parse(name):
    if _anitopy is None or not name:
        return None
    try:
        a = _anitopy.parse(name)
    except Exception:
        return None
    t = _clean_title(a.get('anime_title') or '')
    if not t:
        return None
    if re.search(r'(2160p|1080p|720p|WEB|BluRay|REMUX|HEVC)', t, re.I):
        return None
    ep = a.get('episode_number')
    try:
        ep = int(ep) if ep is not None else None
    except (TypeError, ValueError):
        ep = None
    year = a.get('anime_year')
    try:
        year = int(year) if year else None
    except (TypeError, ValueError):
        year = None
    return {'title': t, 'year': year, 'season': None,
            'episode': ep, 'source': 'anitopy'}

def parse_name(stem, parent_name=None, is_anime=False):
    """现有规则优先；规则失败才用 guessit/anitopy 补。"""
    r_file = _rule_parse(stem)
    r_parent = _rule_parse(parent_name) if parent_name else None
    if r_parent and r_parent.get('year') and not (r_file and r_file.get('year')):
        return r_parent
    if r_file and r_file.get('year'):
        return r_file
    order = [_anitopy_parse, _guessit_parse] if is_anime else [_guessit_parse, _anitopy_parse]
    for fn in order:
        for cand in (stem, parent_name):
            p = fn(cand) if cand else None
            if p and (p.get('year') or p.get('episode') is not None):
                return p
    if r_file:
        return r_file
    if r_parent:
        return r_parent
    for fn in order:
        for cand in (stem, parent_name):
            p = fn(cand) if cand else None
            if p:
                return p
    return None

def parse_path(path):
    parent = os.path.basename(os.path.dirname(path))
    stem = os.path.splitext(os.path.basename(path))[0]
    is_anime = '/动漫/' in path
    return parse_name(stem, parent, is_anime=is_anime)

if __name__ == '__main__':
    import sys
    for arg in sys.argv[1:]:
        print(arg, '->', parse_path(arg) if '/' in arg else parse_name(arg))
