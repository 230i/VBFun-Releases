"""Offline, clean debug emulator only. No recording leaves this VM."""
import os, runpy, json, time, shlex, subprocess, tempfile, re
from pathlib import Path
assert os.getenv("VBFUN_DISPOSABLE_TEST")=="yes"
p=runpy.run_path("tools/emu27_play.py")["prepare"].__globals__
ui=runpy.run_path("tools/vbfun027-verify.py")
pkg=p["PKG"]
shell,report,check,run=(p[k] for k in ("shell","report","check","run"))
p["prepare"]()
shell('mkdir','-p','/sdcard/Movies')
p["seed"]()
def write(cmd,data=None):
    run('adb','shell','-T',shlex.join(['run-as',pkg,'sh','-c',cmd]),data=data)
write('mkdir -p cache/home_feed files')
cover=run("ffmpeg","-loglevel","error","-f","lavfi","-i","color=c=0xef8442:s=384x216,drawbox=x=20:y=20:w=180:h=80:c=0x504375:t=fill","-frames:v","1","-threads","1","-c:v","png","-f","image2pipe","-")
write("set -C; cat > files/card.png",cover)
from analyze import target_png
sample=target_png()
write("set -C; cat > files/unique.png",sample)
entries=[]
for i in range(24):
    vid=p["BVID"] if i==0 else ("BV17x411w%03d"%i)
    aid=p["AID"]+i
    item=dict(title="Test cover %02d"%i,cover="file:///data/user/0/"+pkg+("/files/card.png" if i else "/files/unique.png"),
        ownerName="Sample",ownerFace="",ownerMid=1,play=12233,danmaku=89,duration=180,
        pubdate=1700000000,bvid=vid,aid=aid,cid=2501+i)
    entries.append(json.dumps(dict(version=1,type="video",bvid=vid,aid=aid,snapshot=item)))
slot=int(os.getenv('VBFUN_HOME_SLOT','0'))
check(slot in (0,3),'slot')
if slot:entries[0],entries[slot]=entries[slot],entries[0]
print("SLOT029",slot,flush=True)
for web in ("true","false"):
    write("set -C; cat > cache/home_feed/v3_0_"+web+".json",json.dumps(entries).encode())
ui["prepare"](type("Flags",(),dict(package=pkg,sample=False))())
ui["onboarding"]()
def anchors(tree):
    # Restrict exported geometry to the known synthetic cards.
    values={}
    for n in tree:
        m=re.search(r'Test cover (\d{2})',n.get('text','')+n.get('content-desc',''))
        if m and n.get('bounds'):
            values.setdefault(int(m[1]),list(map(int,re.findall(r'-?\d+',n.get('bounds')))))
    return values
def first(tree=None):
    for n in (ui["focused_tree"]() if tree is None else tree):
        if 'Test cover 00' in (n.get('text','')+n.get('content-desc','')):
            return p['midpoint'](n)
for _ in range(3):
    time.sleep(1)
    baseline=ui["focused_tree"]()
    point=first(baseline)
    if point: break
if not point:
    ui["click"]("推荐")
    time.sleep(2)
    baseline=ui["focused_tree"]()
    point=first(baseline)
check(point,"未出现离线首页卡片")
report("PASS 离线合成首页，定位测试封面")
print("POINT029",point[0],point[1],flush=True)
from analyze import inspect,emit,frame_stats,shrink,motion32,frame_phases,return33,completion_times
def uptime():
    return round(float(shell('cat','/proc/uptime').split()[0])*1000)
def measure(opening,trial):
    label=('enter' if opening else 'back')+str(trial)
    dest='VideoActivity' if opening else 'MainActivity'
    with tempfile.TemporaryDirectory() as tmp:
        path='/sdcard/Movies/qa033-'+label+'.mp4'
        shell('dumpsys','gfxinfo',pkg,'reset')
        since=shell('date','+%s')+'.000'
        args=['adb','shell','screenrecord','--size','368x800','--time-limit','11','--bit-rate','4000000',path]
        capture=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=None)
        time.sleep(1.30)
        t=uptime()
        if opening:shell('input','tap',*point)
        else:shell('input','keyevent','BACK')
        check(p["wait_until"](lambda:p["focused"](dest),20),label+"未到目标页面")
        swipe=[]
        if not opening and trial==3:
            window=shell('cat /proc/uptime; input swipe 360 1110 360 1030 550; rc=$?; cat /proc/uptime; exit $rc')
            swipe=[round(float(line.split()[0])*1000)-t for line in window.splitlines()
                   if re.fullmatch(r'\d+\.\d+ +\d+\.\d+',line.strip())]
            if len(swipe)!=2:review.append(label+' missing swipe times')
        check(capture.wait(timeout=25)==0,label+"录制失败")
        gfx=shell('dumpsys','gfxinfo',pkg,'framestats')
        times=frame_stats(gfx,t)
        log=shell('logcat','-d','-T',since,'-v','threadtime','-v','monotonic','-s','HomeCard:I')
        markers=re.findall(r'return-(?:ready|invalid-source|no-cover|complete(?: draws=\d+)?)',log)
        detail=re.findall(r'vb29-draw [0-9, -]+',log)
        for attempt in range(5):
            data = subprocess.run(['adb','exec-out','cat',path],stdout=subprocess.PIPE,timeout=45,check=False).stdout
            if len(data)>256 and data[4:8]==b'ftyp':
                Path(tmp+'/a.mp4').write_bytes(data)
                break
            time.sleep(.75)
        else:
            subprocess.run(['adb','shell','ls','-l',path],check=False)
            raise RuntimeError('screenrecord returned no readable MP4')
        shell('rm','-f',path)
        frag=[]
        interior=[]
        partial=[]
        frames=inspect(tmp+'/a.mp4',frag,interior,partial)
        metrics=motion32(frames,not opening)
        after=None
        extra=dict(interior=interior,partial=partial)
        if opening:
            traces=re.findall(r'vb35-open ([0-9, ]+)',log)
            extra['opening']=[[int(v) for v in pair.split(',')] for pair in traces[-1].split()] if traces else []
        if not opening:
            main=p['focused']('MainActivity')
            screen=ui['focused_tree']()
            after=first(screen)
            extra.update(return33(frames,interior,detail),swipe=swipe,complete=completion_times(log,t),
                         before=anchors(baseline),end=anchors(screen))
            if len(extra['complete'])!=1:review.append(label+' uncertain completion time')
            if trial==3 and (after is None or after[1]>=point[1]):review.append(label+' no upward movement')
            visible=sorted({int(item) for n in screen for item in re.findall(r'Test cover (\d{2})',n.get('text','')+n.get('content-desc',''))})
            print('STATE029',label,int(main),','.join(map(str,visible)),flush=True)
            if not main:errors.append(label+' left Home')
            if after is None:review.append(label+' missing anchor')
        offset=None if after is None else [b-a for a,b in zip(point,after)]
        data=dict(frames=frames,stats=times,markers=markers,draws=detail,offset=offset,
                  frag=frag,motion32=metrics,phases32=frame_phases(gfx,t),qa33=extra)
        report(f"{label} markers={markers} delta={offset}")
        blank,local,ws,bars=emit(label,data,report)
        report(f"{label} widthMax={metrics.get('widthMax')} centerMax={metrics.get('centerMax')} "
               f"captureGapMax={metrics.get('gapMax')} fragments={len(frag)} holds={len(metrics.get('hold100',[]))}")
        if frag:review.append(label+' partial code')
        if any(len(f[1])>1 for f in frames):review.append(label+' duplicate code')
        if not metrics['range'] or metrics.get('travel',0)<45:review.append(label+' short travel')
        if metrics.get('reverse'):review.append(label+' width reversal')
        if metrics.get('missing'):review.append(label+' lost target')
        if metrics.get('widthMax',0)>=40:review.append(label+' large width step')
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
    if trial<3:check(first() is not None,'未恢复首页')
report('SUMMARY029 errors='+str(errors)+' review='+str(review))
check(not errors, 'see SUMMARY029')
