import os, re, sys, collections
ROOTS=['/opt/strm/library/不限速 最全库11111/电影','/opt/strm/library/不限速 最全库11111/原盘电影','/opt/strm/library/不限速 最全库11111/原盘&大包','/opt/strm/library/不限速 最全库11111/纪录片']
GENERIC=re.compile(r'(蓝光原盘|蓝光压制|原盘|压制|WEB|IMAX|REMUX|BluRay|2160p|1080p|720p|4K|UHD|HDR|DV|HEVC|x265|x264|H\.?265|H\.?264|Disney|迪士尼版|国配|中字|双语|内封|外挂)',re.I)
JUNK=re.compile(r'[\[【\(（][^\]】\)）]*[\]】\)）]')
def parse(fn):
    base=fn[:-5]
    tmdb=None
    m=re.search(r'tmdb(?:id)?[-_ ]?(\d+)',base,re.I)
    if m: tmdb=m.group(1)
    # already clean?
    m2=re.match(r'^(.+?) \((\d{4})\)(?: \{tmdb-\d+\})?$',base)
    if m2:
        title,year=m2.group(1).strip(),m2.group(2)
    else:
        ym=re.search(r'(?<!\d)((?:19|20)\d{2})(?!\d)',base)
        if not ym:
            if not tmdb: return None
            t=JUNK.sub(' ',base); t=re.sub(r'tmdb(?:id)?[-_ ]?\d+','',t,flags=re.I)
            t=t.replace('.',' ').replace('_',' '); t=re.sub(r'\s+',' ',t).strip(' -(')
            if not t or len(t)<2: return None
            return f"{t} {{tmdb-{tmdb}}}.strm", t, '' 
        year=ym.group(1)
        title=base[:ym.start()]
        title=JUNK.sub(' ',title)
        title=title.replace('.',' ').replace('_',' ').replace('-',' ')
        title=re.sub(r'\s+',' ',title).strip(' -(')
        # strip trailing quality words
        title=re.sub(r'\b(2160p|1080p|720p|4K|UHD|BluRay|REMUX|WEB|HDR|DV)\b.*$','',title,flags=re.I).strip()
    if not title or len(title)<2: return None
    if not (1900<=int(year)<=2030): return None
    new=f"{title} ({year})"
    if tmdb: new+=f" {{tmdb-{tmdb}}}"
    return new+'.strm', title, year
def main():
    dry='--dry' in sys.argv
    plan=[]; conflicts=[]; unparsed=[]; unchanged=0
    for root in ROOTS:
        for dp,dn,fn in os.walk(root):
            for f in fn:
                if not f.endswith('.strm'): continue
                p=parse(f)
                if not p: unparsed.append(os.path.join(dp,f)); continue
                new,_,_=p
                if new==f: unchanged+=1; continue
                src=os.path.join(dp,f); dst=os.path.join(dp,new)
                if os.path.exists(dst): conflicts.append((src,dst)); continue
                plan.append((src,dst))
    # generic parent folders: single strm inside, folder name generic or contains quality junk and != title
    folder_plan=[]
    seen=set()
    for src,dst in plan:
        dp=os.path.dirname(src)
        if dp in seen: continue
        seen.add(dp)
        base=os.path.basename(dp)
        if base in ('电影','原盘电影','原盘&大包','纪录片') or len(base)==1: continue
        strms=[x for x in os.listdir(dp) if x.endswith('.strm')]
        if len(strms)!=1: continue
        if GENERIC.search(base):
            title=os.path.basename(dst)[:-5]
            if base!=title:
                nd=os.path.join(os.path.dirname(dp),title)
                if not os.path.exists(nd): folder_plan.append((dp,nd))
    # dedupe: crawl may recreate original names after rename; delete original if renamed twin identical
    if not dry:
        dd=0
        for src,dst in conflicts:
            try:
                if open(src).read()==open(dst).read(): os.remove(src); dd+=1
            except OSError: pass
        print('deduped originals',dd)
    print(f"plan files={len(plan)} folders={len(folder_plan)} unchanged={unchanged} conflicts={len(conflicts)} unparsed={len(unparsed)}")
    for s,d in plan[:15]: print(' ',os.path.basename(s),'->',os.path.basename(d))
    for s,d in folder_plan[:10]: print(' DIR',os.path.basename(s),'->',os.path.basename(d))
    for s,d in conflicts[:10]: print(' CONFLICT',os.path.basename(s),'->',os.path.basename(d))
    for u in unparsed[:10]: print(' UNPARSED',os.path.basename(u))
    if dry: return
    with open('/opt/strm/rename-map-full.tsv','a') as mf, open('/opt/strm/rename-conflicts.tsv','w') as cf:
        for s,d in conflicts: cf.write(f"{s}\t{d}\n")
        # files first
        done=0
        for s,d in plan:
            try:
                os.rename(s,d); mf.write(f"{s}\t{d}\n"); done+=1
            except OSError as e: cf.write(f"ERR {s}\t{e}\n")
        fdone=0
        for s,d in folder_plan:
            # file inside may have been renamed; folder path unchanged
            try:
                os.rename(s,d); mf.write(f"DIR\t{s}\t{d}\n"); fdone+=1
            except OSError as e: cf.write(f"ERRDIR {s}\t{e}\n")
    print(f"renamed files={done} folders={fdone}")
if __name__=='__main__': main()
