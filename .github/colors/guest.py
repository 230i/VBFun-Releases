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
slot=int(os.getenv('VBFUN_HOME_SLOT','0'))
check(slot in (0,3),'slot')
if slot:entries[0],entries[slot]=entries[slot],entries[0]
print("SLOT029",slot,flush=True)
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
report("PASS 离线合成首页，定位测试封面")
print("POINT029",point[0],point[1],flush=True)
