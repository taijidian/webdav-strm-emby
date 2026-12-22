import sqlite3, os, datetime, subprocess, json, urllib.request, re
con=sqlite3.connect("file:/opt/strm/emby-config/data/library.db?mode=ro", uri=True, timeout=15)
LIBS=[('电影',5,['电影','原盘&大包','原盘电影']),('剧集',6,['剧集']),('动漫',6,['动漫']),('纪录片',5,['纪录片']),('综艺',6,['综艺'])]
out={}
for name,typ,folders in LIBS:
    total=pd=img=0
    for folder in folders:
        r=con.execute("""select count(*),
          sum(case when PremiereDate is not null and PremiereDate<>'' then 1 else 0 end),
          sum(case when Images like '%Primary%' then 1 else 0 end)
          from MediaItems where type=? and Path like ?""",(typ,f"%/{folder}/%")).fetchone()
        total+=r[0]; pd+=r[1] or 0; img+=r[2] or 0
    out[name]={'total':total,'premiere':pd,'poster':img,
      'pd_pct':round(pd*100/total,2) if total else 0,
      'poster_pct':round(img*100/total,2) if total else 0}
mem={}
for line in open('/proc/meminfo'):
    k,v=line.split(':',1); mem[k]=int(v.split()[0])//1024
st=os.statvfs('/')
res={'time_cst':datetime.datetime.now().strftime('%H:%M:%S'),'libs':out,
 'avail_mb':mem.get('MemAvailable'),'disk_free_gb':round(st.f_bavail*st.f_frsize/1e9,2)}
try:
    res['docker']=subprocess.check_output(['docker','stats','--no-stream','--format','{{.Name}} {{.MemUsage}} {{.CPUPerc}}','emby'],text=True,timeout=20).strip()
    res['emby_status']=subprocess.check_output(['docker','ps','--filter','name=^emby$','--format','{{.Status}}'],text=True,timeout=20).strip()
    res['oom_restarts']=subprocess.check_output(['docker','inspect','-f','{{.State.OOMKilled}} {{.RestartCount}}','emby'],text=True,timeout=20).strip()
except Exception as e: res['docker_err']=str(e)
try:
    res['poster_tail']=subprocess.check_output(['tail','-2','/opt/strm/poster-fill.log'],text=True,timeout=10).strip().splitlines()
except Exception: pass
print(json.dumps(res,ensure_ascii=False))
