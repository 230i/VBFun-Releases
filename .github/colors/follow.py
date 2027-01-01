"""Dark-first control group on a fresh installation with known, synthetic media."""
import pages as a
import numpy as np
import time,os
def collect_seek():
    ns=a.nav('首页')
    xy=a.first()
    if xy is None:raise a.Missing('card')
    a.shell('input','tap',*xy)
    if not a.p['wait_until'](lambda:a.p['focused']('VideoActivity'),20):raise a.Missing('play')
    time.sleep(3)
    def controls():
        ns=a.tree()
        if not a.locate(ns,'全屏'):
            a.shell('input','tap',359,245)
            time.sleep(.55)
            ns=a.got('全屏',5)
        return a.point(a.locate(ns,'全屏'))[1]
    y=controls()
    # In the inline transport the seek track is horizontally aligned to the full-screen button.
    a.shell('input','swipe',116,y,274,y,620)
    time.sleep(.55)
    ims=[a.shot(),a.shot()]
    rect=[66,y-17,401,y+18]
    target=a.expected['media']
    def stats(im):
        sub=im[rect[1]:rect[3],66:401]
        mask=np.max(np.abs(sub-np.array(target,dtype=np.int16)),axis=2)<=8
        return int(mask.sum()),int(mask.sum(1).max())
    best=max(ims,key=stats)
    if stats(best)[1]<10:
        a.shell('input','keyevent','KEYCODE_MEDIA_FAST_FORWARD')
        time.sleep(1.1)
        y=controls()
        best=a.shot()
        rect=[66,y-17,401,y+18]
    print('SEEK029',a.state,y,*stats(best),flush=True)
    a.sample('seek-row',best,rect,'media',24)
    a.back()
    a.atmain()
for dark,kind in [(True,'C'),(True,'Y'),(True,'P'),(False,'P'),(False,'Y'),(False,'C')]:
    if not a.attempt(a.appearance,dark,kind):continue
    if dark:
        # Count matches to the numeric light-ink reference even though light mode hasn't been selected.
        a.prev={'light-ink':a.theme(a.prefs()[1],False)['ink']}
        for step in (a.mine,a.feed,a.home,a.messages,a.search,a.cache):
            a.attempt(step)
    a.attempt(collect_seek)
    a.ui['health']()
print('CQAEND',len(a.faults),flush=True)
