"""Offline creator return using only seeded data on a throwaway Android emulator."""
import time,os,runpy
assert os.getenv('VBFUN_DISPOSABLE_TEST')=='yes' and os.getenv('GITHUB_ACTIONS')=='true'
from guest import p,ui,point,shell,check
assert shell('getprop','ro.kernel.qemu')=='1' or shell('getprop','ro.boot.qemu')=='1'
wait,focused=p['wait_until'],p['focused']
state=runpy.run_path('tools/emu27_controls.py')['state']
shell('input','tap',*point)
check(wait(lambda:focused('VideoActivity'),24),'video missing')
p['motion']()
check(wait(lambda:state()==3,10),'not playing')
def owner():
    for n in ui['focused_tree']():
        if any(s in ('Sample','Offline') for s in (n.get('text'),n.get('content-desc'))):
            return p['midpoint'](n)
for duration in (3,38):
    for _ in range(5):
        xy=owner()
        if xy:break
        time.sleep(1)
    check(xy,'missing seeded creator')
    shell('input','tap',*xy)
    check(wait(lambda:focused('SpaceActivity'),14),'missing space')
    time.sleep(duration)
    check(focused('SpaceActivity') and state()==3 and not p['pinned'](),'lost session')
    start=time.monotonic()
    shell('input','keyevent','BACK')
    check(wait(lambda:focused('VideoActivity'),15),'destination')
    found=False
    for _ in range(15):
        if p['locate'](p['frame']()):
            found=True
            break
        time.sleep(.22)
    check(found,'no frame after return')
    dt=round((time.monotonic()-start)*1000)
    p['motion']()
    check(state()==3,'paused')
    p['check_crash']()
    print('CREATOR036 PASS stay_s',duration,'first_observed_ms',dt,'moving=1 session=3',flush=True)
