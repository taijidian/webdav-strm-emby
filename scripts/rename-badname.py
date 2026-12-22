#!/usr/bin/env python3
import os, re, sys, collections

ROOTS = ['/opt/strm/library/不限速 最全库11111/电影',
         '/opt/strm/library/不限速 最全库11111/原盘电影',
         '/opt/strm/library/不限速 最全库11111/原盘&大包']
ROOTNAMES = {'电影', '原盘电影', '原盘&大包', '聊会电影'}
GENERIC_WORDS = re.compile(
    r'(蓝光原盘|蓝光压制|蓝光|原盘|压制|REMUX|BluRay|BDMV|2160p|1080p|720p|480p|'
    r'4K|8K|UHD|HDR10\+?|HDR|SDR|DV|杜比视界|WEB-?DL|WEBRip|WEB|HEVC|x265|x264|'
    r'H\.?265|H\.?264|60fps|HQ|IMAX|国配|国语|中字|双语|内封|外挂|特效字幕|'
    r'高码|码率|Disney|迪士尼版|AMZN|NF|10bit|10b|Atmos|DTS|TrueHD|DDP|AAC|FLAC)', re.I)
JUNK = re.compile(r'[\[【\(（][^\]】\)）]*[\]】\)）]')
SPEC_START = re.compile(r'^(\d{4}[\s._-])?(2160p|1080p|720p|480p|4K|8K|UHD|HDR|SDR|REMUX|BluRay|WEB|HEVC|x26[45]|H\.?26[45]|蓝光|原盘|压制|国配|中字|双语)', re.I)

def strip_generic(s):
    s = JUNK.sub(' ', s)
    s = GENERIC_WORDS.sub(' ', s)
    s = re.sub(r'(?<!\d)(19|20)\d{2}(?!\d)', ' ', s)
    s = re.sub(r'[\s._\-+]+', ' ', s).strip()
    return s

def is_generic_folder(name):
    if name in ROOTNAMES or len(name) == 1:
        return False
    if re.fullmatch(r'tmdb(id)?[-_ ]?\d+', name.strip(), re.I):
        return True
    return len(strip_generic(name)) < 2

def parse_title_year(text):
    tmdb = None
    m = re.search(r'tmdb(?:id)?[-_ ]?(\d+)', text, re.I)
    if m:
        tmdb = m.group(1)
    m2 = re.match(r'^(.+?)\s*[\(（](\d{4})[\)）](?:\s*\{tmdb-\d+\})?$', text.strip())
    if m2 and not SPEC_START.match(m2.group(1).strip()):
        t = m2.group(1).strip()
        if len(t) >= 2:
            return t, m2.group(2), tmdb
    ym = re.search(r'(?<!\d)((?:19|20)\d{2})(?!\d)', text)
    if not ym:
        return None
    year = ym.group(1)
    if not (1900 <= int(year) <= 2030):
        return None
    title = text[:ym.start()]
    title = JUNK.sub(' ', title)
    title = re.sub(r'tmdb(?:id)?[-_ ]?\d+', '', title, flags=re.I)
    title = title.replace('.', ' ').replace('_', ' ')
    title = re.sub(r'\s+', ' ', title).strip(' -(')
    if not title or SPEC_START.match(title) or len(strip_generic(title)) < 2:
        return None
    return title, year, tmdb

def clean_name(title, year, tmdb):
    n = f"{title} ({year})"
    if tmdb:
        n += f" {{tmdb-{tmdb}}}"
    return n + '.strm'

def up_past_generic(dp):
    dst_dir = os.path.dirname(dp)
    for _ in range(3):
        if os.path.basename(dst_dir) in ROOTNAMES or not is_generic_folder(os.path.basename(dst_dir)):
            break
        dst_dir = os.path.dirname(dst_dir)
    return dst_dir

def main():
    dry = '--dry' in sys.argv
    limit = None
    for a in sys.argv:
        if a.startswith('--limit='):
            limit = int(a.split('=')[1])
    plan = []
    skipped = []
    for root in ROOTS:
        if not os.path.isdir(root):
            continue
        for dp, dn, fn in os.walk(root):
            for f in fn:
                if not f.endswith('.strm'):
                    continue
                src = os.path.join(dp, f)
                base = f[:-5]
                if re.fullmatch(r'\d{1,3}', base):
                    skipped.append((src, '纯数字集号'))
                    continue
                parent = os.path.basename(dp)
                parent_generic = is_generic_folder(parent)
                parsed = parse_title_year(base)
                clean_file = bool(re.match(r'^.+ \(\d{4}\)( \{tmdb-\d+\})?\.strm$', f)) and parsed
                if clean_file and not parent_generic:
                    if GENERIC_WORDS.search(parent) and parsed[0] not in parent and not parsed[2] and not re.match(r'[0-9A-Za-z\u4e00-\u9fff]', parent):
                        plan.append((src, os.path.join(os.path.dirname(dp), f), '规格父文件夹上移'))
                    continue
                if clean_file and parent_generic:
                    plan.append((src, os.path.join(up_past_generic(dp), f), '通用父文件夹上移'))
                    continue
                if parsed and not SPEC_START.match(base):
                    if parent_generic:
                        plan.append((src, os.path.join(up_past_generic(dp), f), '通用父文件夹上移'))
                    continue
                if re.match(r'^.+ \(\d{4}\)( - \d+)?( \{tmdb-\d+\})?\.strm$', f):
                    continue
                anc = dp
                found = None
                for _ in range(4):
                    name = os.path.basename(anc)
                    if name in ROOTNAMES or len(name) == 1:
                        break
                    if not is_generic_folder(name):
                        found = parse_title_year(name)
                        if not found and parsed:
                            t = JUNK.sub(' ', name).strip()
                            if len(strip_generic(t)) >= 2:
                                found = (t, parsed[1], parsed[2])
                        break
                    anc = os.path.dirname(anc)
                if not found:
                    if parent_generic or SPEC_START.match(base) or not parsed:
                        skipped.append((src, '无可靠片名/年份'))
                    continue
                title, year, tmdb = found
                title = re.sub(r'^[A-Za-z] ', '', title).strip(' （(')
                if parsed and parsed[2] and not tmdb:
                    tmdb = parsed[2]
                dst_dir = up_past_generic(dp) if parent_generic else dp
                dst = os.path.join(dst_dir, clean_name(title, year, tmdb))
                if dst == src:
                    continue
                plan.append((src, dst, '规格文件名改名' if SPEC_START.match(base) else '无年份文件名改名'))
    actions = []
    planned_dst = set()
    for src, dst, reason in plan:
        if dst in planned_dst:
            stem, ext = os.path.splitext(dst)
            n = 2
            while f"{stem} - {n}{ext}" in planned_dst or os.path.exists(f"{stem} - {n}{ext}"):
                n += 1
            dst = f"{stem} - {n}{ext}"
            reason += '/同名加后缀'
        if os.path.exists(dst) and os.path.abspath(dst) != os.path.abspath(src):
            try:
                if open(src).read() == open(dst).read():
                    actions.append((src, None, reason + '/重复去重'))
                    continue
            except OSError:
                pass
            stem, ext = os.path.splitext(dst)
            n = 2
            while os.path.exists(f"{stem} - {n}{ext}"):
                n += 1
            dst = f"{stem} - {n}{ext}"
            reason += '/同名加后缀'
        planned_dst.add(dst)
        actions.append((src, dst, reason))
    if limit:
        actions = actions[:limit]
    cnt = collections.Counter(r for _, _, r in actions)
    print(f"plan={len(actions)} skipped={len(skipped)}")
    for k, v in cnt.most_common():
        print(' ', v, k)
    for s, d, r in actions[:25]:
        print(' ', r, '|', '/'.join(s.split('/')[-3:]), '->', os.path.basename(d) if d else '(删除重复)')
    scnt = collections.Counter(r for _, r in skipped)
    for k, v in scnt.most_common():
        print(' SKIP', v, k)
    for s, r in skipped[:10]:
        print('  skip', r, '|', '/'.join(s.split('/')[-3:]))
    if dry:
        return
    moved = deduped = 0
    with open('/opt/strm/rename-map-full.tsv', 'a') as mf, open('/opt/strm/rename-badname-skipped.tsv', 'w') as sf:
        for s, r in skipped:
            sf.write(f"{s}\t{r}\n")
        for src, dst, reason in actions:
            try:
                if dst is None:
                    os.remove(src)
                    deduped += 1
                    mf.write(f"{src}\t(deleted duplicate)\t{reason}\n")
                else:
                    os.rename(src, dst)
                    moved += 1
                    mf.write(f"{src}\t{dst}\t{reason}\n")
            except OSError as e:
                print('FAIL', src, e)
    removed_dirs = 0
    for root in ROOTS:
        if not os.path.isdir(root):
            continue
        for dp, dn, fn in os.walk(root, topdown=False):
            if os.path.basename(dp) in ROOTNAMES:
                continue
            if is_generic_folder(os.path.basename(dp)) and not os.listdir(dp):
                try:
                    os.rmdir(dp)
                    removed_dirs += 1
                except OSError:
                    pass
    print(f"moved={moved} deduped={deduped} empty_generic_dirs_removed={removed_dirs}")

if __name__ == '__main__':
    main()
