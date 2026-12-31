"""Offline, clean debug emulator only. No recording leaves this VM."""
import os, runpy, json, time, shlex, subprocess, tempfile, re
from pathlib import Path
assert os.getenv("VBFUN_DISPOSABLE_TEST")=="yes"
p=runpy.run_path("tools/emu27_play.py")["prepare"].__globals__
ui=runpy.run_path("tools/vbfun027-verify.py")
pkg=p["PKG"]
shell,report,check,run=(p[k] for k in ("shell","report","check","run"))
p["prepare"]()
p["seed"]()
def write(cmd,data=None):
    run('adb','shell','-T',shlex.join(['run-as',pkg,'sh','-c',cmd]),data=data)
write('mkdir -p cache/home_feed files')
cover=run("ffmpeg","-loglevel","error","-f","lavfi","-i","color=c=0xef8442:s=384x216,drawbox=x=20:y=20:w=180:h=80:c=0x504375:t=fill","-frames:v","1","-threads","1","-c:v","png","-f","image2pipe","-")
write("set -C; cat > files/card.png",cover)
sample=run("ffmpeg","-loglevel","error","-f","lavfi","-i","color=c=0x18d482:s=384x216","-frames:v","1","-threads","1","-c:v","png","-f","image2pipe","-")
write("set -C; cat > files/unique.png",sample)
entries=[]
for i in range(24):
    vid=p["BVID"] if i==0 else ("BV17x411w%03d"%i)
    aid=p["AID"]+i
    item=dict(title="Test cover %02d"%i,cover="file:///data/user/0/"+pkg+("/files/card.png" if i else "/files/unique.png"),
        ownerName="Sample",ownerFace="",ownerMid=1,play=12233,danmaku=89,duration=180,
        pubdate=1700000000,bvid=vid,aid=aid,cid=2501+i)
    entries.append(json.dumps(dict(version=1,type="video",bvid=vid,aid=aid,snapshot=item)))
entries[0],entries[3]=entries[3],entries[0]
for web in ("true","false"):
    write("set -C; cat > cache/home_feed/v3_0_"+web+".json",json.dumps(entries).encode())
ui["prepare"](type("Flags",(),dict(package=pkg,sample=False))())
ui["onboarding"]()
def first():
    for n in ui["focused_tree"]():
        if 'Test cover 00' in (n.get('text','')+n.get('content-desc','')):
            return p['midpoint'](n)
for _ in range(3):
    time.sleep(1)
    point=first()
    if point: break
if not point:
    ui["click"]("推荐")
    time.sleep(2)
    point=first()
check(point,"未出现离线首页卡片")
report("PASS 离线合成首页，定位移动后的封面")
from analyze import inspect,emit,frame_stats,shrink
def uptime():
    return round(float(shell('cat','/proc/uptime').split()[0])*1000)
def frame_parts(raw,t):
    keys = []
    out = []
    for row in raw.splitlines():
        row=row.strip()
        if row.startswith("Flags,"):
            keys=row.rstrip(',').split(',')
        if not keys or not re.match(r"^[0-9]+,",row):continue
        try:
            d={name:int(value) for name,value in zip(keys,row.split(',')) if value.isdigit()}
            stamp=d['IntendedVsync']/1e6
            steps=[d[k] for k in ['IntendedVsync','HandleInputStart','SyncStart','IssueDrawCommandsStart','FrameCompleted']]
            if d['Flags'] or not -40<=stamp-t<=3300 or steps!=sorted(steps) or not 0<(steps[-1]-steps[0])/1e6<15000:continue
            out.append([round(stamp-t)]+[round((b-a)/1e6,1) for a,b in zip(steps,steps[1:])])
        except (KeyError,ValueError):pass
    return sorted(out)
def profile(label,t):
    raw=shell('dumpsys','gfxinfo',pkg,'framestats')
    print('PERF029',label,json.dumps(frame_parts(raw,t),separators=(',',':')),flush=True)
    return frame_stats(raw,t)
def unrecorded(trial):
    for entering in (True,False):
        shell('dumpsys','gfxinfo',pkg,'reset')
        since=shell('date','+%s')+'.000'
        dest='VideoActivity' if entering else 'MainActivity'
        label=('plainIn' if entering else 'plainBack')+str(trial)
        t=uptime()
        if entering:shell('input','tap',*point)
        else:shell('input','keyevent','BACK')
        check(p["wait_until"](lambda:p["focused"](dest),20),label+' focus')
        time.sleep(max(0,5.7-(uptime()-t)/1000))
        profile(label,t)
        if entering:p['motion']()
        else:
            log=shell('logcat','-d','-T',since,'-s','HomeCard:I')
            detail=re.findall(r'vb29-draw ([0-9, -]+)',log)
            for line in detail:
                print("DRAW029",label,int('return-complete' in log),line.strip(),flush=True)
            after=first()
            check(after and max(abs(a-b) for a,b in zip(point,after))<=3,'unrecorded anchor')
        p['check_crash']()

def measure(opening,trial):
    label=('enter' if opening else 'back')+str(trial)
    dest='VideoActivity' if opening else 'MainActivity'
    with tempfile.TemporaryDirectory() as tmp:
        path='/data/local/tmp/qa-home.mp4'
        shell('dumpsys','gfxinfo',pkg,'reset')
        since=shell('date','+%s')+'.000'
        args=['adb','shell','screenrecord','--size','368x800','--time-limit','7','--bit-rate','4000000',path]
        capture=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        time.sleep(1.30)
        t=uptime()
        if opening:shell('input','tap',*point)
        else:shell('input','keyevent','BACK')
        check(p["wait_until"](lambda:p["focused"](dest),20),label+"未到目标页面")
        if not opening and trial==3:
            shell('input','swipe',525,1110,525,1010,350)
        check(capture.wait(timeout=25)==0,label+"录制失败")
        times=profile(label,t)
        log=shell('logcat','-d','-T',since,'-s','HomeCard:I')
        markers=re.findall(r'return-(?:ready|invalid-source|no-cover|complete(?: draws=\d+)?)',log)
        detail=re.findall(r'vb29-draw [0-9, -]+',log)
        run('adb','pull',path,tmp+'/a.mp4')
        shell('rm','-f',path)
        frames=inspect(tmp+'/a.mp4')
        after=None if opening else first()
        offset=None if after is None else [b-a for a,b in zip(point,after)]
        data=dict(frames=frames,stats=times,markers=markers,draws=detail,offset=offset)
        report(f"{label} markers={markers} delta={offset}")
        blank,local,ws,bars=emit(label,data,report)
        if blank:errors.append(label+' near-solid')
        if local:review.append(label+' local flash')
        if opening:
            dark=sum(f[7]>90 for f in frames)
            report(f'{label} darkPlayer={dark}')
            if dark:review.append(label+' player black')
            if not max(bars,default=0):review.append(label+' missing sampled bars')
        else:
            if not any('complete' in m for m in markers):review.append(label+' no completion')
            if not shrink(ws):review.append(label+' width evidence')
            if trial<3 and (offset is None or max(map(abs,offset))>3):errors.append(label+' displaced')
        p['check_crash']()
errors=[];review=[]
for trial in (1,2,3):
    measure(True,trial)
    try:p['motion']()
    except Exception:
        p['diagnose']()
        errors.append('motion '+str(trial))
    measure(False,trial)
    if trial<3:
        check(first() is not None,'未恢复首页')
        unrecorded(trial)
report('SUMMARY029 errors='+str(errors)+' review='+str(review))
check(not errors, 'see SUMMARY029')
