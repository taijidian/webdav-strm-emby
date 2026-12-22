import os,re,sys,collections
exec(open('/opt/strm/rename-full.py').read().split('def main')[0])
roots=[r for r in ROOTS if '纪录片' not in r]  # 纪录片用户拍板不动
def clean_title(t):
    t=re.sub(r'^[A-Z]\s+','',t)
    t=t.replace('.',' ')
    t=re.sub(r'[（(【\[\s]+$','',t)
    t=re.sub(r'\s+',' ',t).strip()
    return t
plan=[];conflicts=[];planned=set();left=collections.Counter();left_list=[]
for root in roots:
    for dp,dn,fn in os.walk(root):
        for f in fn:
            if not f.endswith('.strm') or parse(f): continue
            parent=os.path.basename(dp); src=os.path.join(dp,f); new=None
            pp=parse(parent+'.strm')
            if pp:
                _,title,year=pp; title=clean_title(title)
                if len(title)>=2 and year: new=f"{title} ({year}).strm"
            if not new:
                m=re.fullmatch(r'tmdb[-_ ]?(\d+)',parent,re.I)
                ym=re.search(r'(?<!\d)((?:19|20)\d{2})(?!\d)',f)
                if m and ym:
                    gp=clean_title(os.path.basename(os.path.dirname(dp)))
                    new=f"{gp} ({ym.group(1)}) {{tmdb-{m.group(1)}}}.strm"
            if new and new!=f:
                dst=os.path.join(dp,new); n=2
                while dst in planned:
                    dst=os.path.join(dp,new[:-5]+f' - {n}.strm'); n+=1
                if os.path.exists(dst): conflicts.append((src,dst))
                else: plan.append((src,dst)); planned.add(dst)
            else:
                if re.search(r'S\d+E\d+',f,re.I): k='剧集单集(电影库内)'
                elif re.fullmatch(r'[A-Z]',parent): k='字母目录干净片名无年份'
                elif re.search(r'解说|解析|教程',f): k='解说/教程类'
                elif re.fullmatch(r'[\d\s._-]+\.strm',f): k='纯数字集号'
                else: k='其他无可靠年份'
                left[k]+=1; left_list.append(src)
print('plan',len(plan),'conflicts',len(conflicts),'left',dict(left))
for s,d in plan: print(' ',os.path.basename(os.path.dirname(s)),'/',os.path.basename(s),'->',os.path.basename(d))
if '--dry' in sys.argv: sys.exit()
with open('/opt/strm/rename-map-full.tsv','a') as mf, open('/opt/strm/rename-round2-left.tsv','w') as lf:
    for s in left_list: lf.write(s+'\n')
    done=0
    for s,d in plan:
        try: os.rename(s,d); mf.write(f"{s}\t{d}\n"); done+=1
        except OSError as e: print('ERR',s,e)
print('renamed',done)
