"""Same AVD and synthetic second-row target for both app versions. Do not record the screen."""
import os,json,time,re
from guest import p,ui,point,pkg,shell,check,first
from analyze import frame_stats,frame_phases
version=os.environ['SAMPLE_VERSION']
assert version in ['039','040'] and os.getenv('VBFUN_DISPOSABLE_TEST')=='yes'
def measure(index,opening):
    shell('dumpsys','gfxinfo',pkg,'reset')
    epoch=shell('date','+%s')+'.000'
    origin=round(float(shell('cat','/proc/uptime').split()[0])*1000)
    if opening:shell('input','tap',*point)
    else:shell('input','keyevent','BACK')
    time.sleep(5.1)
    dest='VideoActivity' if opening else 'MainActivity'
    check(p['wait_until'](lambda:p['focused'](dest),17),'unexpected page')
    gfx=shell('dumpsys','gfxinfo',pkg,'framestats')
    stats=frame_stats(gfx,origin)
    logs=shell('logcat','-d','-T',epoch,'-b','events','-s','wm_activity_launch_time:I','wm_on_resume_called:I')
    started=[int(x) for x in re.findall(r'wm_activity_launch_time.*?VideoActivity,(\d+)\]',logs)]
    detail=shell('logcat','-d','-T',epoch,'-s','HomeCard:I') if not opening else ''
    t=re.findall(r'vb29-draw ([0-9, -]+)',detail)
    draws=[[int(u) for u in s.split(',')] for s in t[-1].strip().split()] if t else []
    record=dict(build=version,attempt=index,action='open' if opening else 'return',
                stats=stats,phases=frame_phases(gfx,origin),window=started[-1] if started else None,
                settled='return-complete' in detail,draws=draws)
    record['tail']=[[t+3340,d] for t,d in frame_stats(gfx,origin+3340) if -40<t<=1460]
    byWindow={}
    for segment in re.split(r'(?m)^\s*Window:\s*',gfx)[1:]:
        title=segment.partition('\n')[0]
        kind='player' if 'VideoActivity' in title else 'home' if 'MainActivity' in title else 'other'
        byWindow.setdefault(kind,[]).extend(frame_stats(segment,origin))
    if sorted(t for batch in byWindow.values() for t in batch)==stats:record['windows']=byWindow
    print('LAT030 '+json.dumps(record,separators=(',',':')),flush=True)
    p['check_crash']()
for i in range(1,9):
    measure(i,True)
    measure(i,False)
    check(first() is not None,'card not visible')
