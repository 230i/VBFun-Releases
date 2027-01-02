"""Run on empty offline emulators. Log only booleans and numeric results, no device dumps."""
import os,re,time,runpy,contextlib,io,sys
assert os.environ.get('VBFUN_DISPOSABLE_TEST')=='yes' and os.environ.get('GITHUB_ACTIONS')=='true'
from guest import p,ui,pkg,shell,point,first,check
assert shell('getprop','ro.kernel.qemu')=='1' or shell('getprop','ro.boot.qemu')=='1'
import device as t
ctrl=runpy.run_path('tools/emu27_controls.py')
wait,focus=p['wait_until'],p['focused']
state,asleep=ctrl['state'],ctrl['asleep']
t.p,t.shell,t.wait,t.focused,t.state,t.asleep,t.width,t.height=p,shell,wait,focus,state,asleep,720,1584
def disc_pinned():
    tasks=shell('dumpsys','activity','activities')
    groups=re.split(r'(?m)^\s*\* Task\{',tasks)
    return any(('mode=pinned' in block.lower() or 'windowingmode=pinned' in block.lower())
               and t.VIDEO in block for block in groups)
def status(k):
    s=shell('dumpsys','activity','services',pkg)
    w=shell('dumpsys','window')
    log=shell('logcat','-d','-t','900','-s','ActivityTaskManager:I','ActivityManager:I','MediaSessionService:I','AudioService:I','MediaFocusControl:I')
    lines=[l for l in log.splitlines() if pkg in l]
    t.report(k,'STATE',playing=state(),asleep=int(asleep()),main=int(focus('MainActivity')),video=int(focus('VideoActivity')),pinned=int(p['pinned']()),service=int('BackgroundPlaybackService' in s),fg=int('isForeground=true' in s),locked=int('mShowingLockscreen=true' in w),land=int('cur=1584x720' in w),bal=sum('BAL_BLOCK' in l or 'Background activity launch blocked' in l for l in lines),fgs=sum('not allowed' in l.lower() or 'denied' in l.lower() for l in lines),audio=sum('requestAudioFocus' in l for l in lines))
def resume():
    t.key('MEDIA_PAUSE')
    t.require(wait(lambda:state()==2,12),'cannot_pause')
    t.key('HOME')
    time.sleep(4)
    t.require(not focus('VideoActivity') and state()==2 and not p['pinned'](),'pause_lost')
    status('before_sleep')
    t.key('SLEEP')
    t.require(wait(asleep,9),'not_asleep')
    time.sleep(2)
    try:
        t.require(asleep() and state()==2,'not_paused')
        epoch=time.monotonic()
        shell('cmd','media_session','dispatch','play')
        t.require(wait(lambda:state()==3,12) and asleep(),'did_not_play')
        dt=round((time.monotonic()-epoch)*1000)
        time.sleep(2)
        status('resumed')
        t.require(state()==3 and asleep(),'play_not_sustained')
        return dict(playing=1,asleep=1,observed_ms=dt)
    finally:t.wake()

def disc():
    t.require(focus('MainActivity') and not p['pinned']() and state()==3, 'main_disc_not_active')
    if os.environ['LEAVE']=='gesture':
        shell('input','swipe',360,1582,357,680,280)
    else:t.key('HOME')
    if not wait(p['pinned'],15):
        status('home')
        raise t.ProbeError('no_system_window')
    time.sleep(3)
    status('pinned')
    previous=None
    for i in range(12):
        time.sleep(.88)
        rect=t.pip_rect()
        sample=p['locate'](p['frame']())
        if not sample or not rect:continue
        x,y,w,h,mark=sample
        l,top,r,b=rect
        scale=720/p['WIDTH']
        fx,fy=w*scale/(r-l),h*scale/(b-top)
        dx,dy=abs(x*scale-(l+r)/2)/(r-l),abs(y*scale-(top+b)/2)/(b-top)
        t.report('disc','SAMPLE',w=r-l,h=b-top,fill_x=round(fx,3),fill_y=round(fy,3),dx=round(dx,3),dy=round(dy,3))
        if previous is not None and abs(mark-previous)>.065:
            t.require(p['pinned']() and state()==3,'window_lost')
            t.require(.90<=fx<=1.07 and .87<=fy<=1.10 and max(dx,dy)<.08,'wrong_aspect')
            return dict(motion=1,pinned=1)
        previous=mark
    status('last_sample')
    raise t.ProbeError('motion_or_window_missing')

def visit():
    p['launch']()
    t.require(wait(lambda:focus('VideoActivity'),22),'video_lost')
    if state()==2:t.key('MEDIA_PLAY')
    p['motion']()
    t.key('BACK')
    t.require(wait(lambda:focus('MainActivity'),18),'no_home')
    time.sleep(6)
    status('before_pip')
    t.VIDEO = pkg + '/com.aritxonly.bdfun.MainActivity'
    p['pinned'] = disc_pinned
    return disc()


def menu(kind):
    rect=t.pip_rect()
    t.require(rect and disc_pinned(),'pip_gone')
    l,r,w,h=rect
    shell('input','tap',(l+w)//2,(r+h)//2)
    time.sleep(.32)
    menu=p['nodes']('com.android.systemui')
    ids,labels={
        'expand':(('expand_button','expand_container','pip_expand','pip_expand_button'),('Expand','Enter fullscreen','全屏','展开')),
        'close':(('dismiss','dismiss_button','close','pip_close','pip_dismiss','dismiss_container'),('Dismiss','Close','关闭','关闭画中画')),
        'pause':((),('暂停','Pause')),
        'play':((),('播放','Play','继续播放')),
    }[kind]
    item=next((n for n in menu if n.get('resource-id','').split('/')[-1] in ids or n.get('content-desc') in labels),None)
    t.require(item and disc_pinned(),kind+'_control_missing')
    shell('input','tap',*p['midpoint'](item))
def expand():
    menu('expand')
    t.require(wait(lambda:focus('MainActivity') and not disc_pinned(),18),'not_restored')
    time.sleep(2)
    t.require(state()==3 and first() is not None,'not_home_or_paused')
    return dict(home=1,playing=1)
def close():
    menu('close')
    t.require(wait(lambda:not disc_pinned(),18),'no_close')
    time.sleep(3)
    t.require(state()!=3,'playing_after_close')
    return dict(pinned=0,playing=0)
def toggle():
    shell('cmd','media_session','dispatch','pause')
    t.require(wait(lambda:state()==2,9) and disc_pinned(),'pause_failed')
    time.sleep(2)
    shell('cmd','media_session','dispatch','play')
    t.require(wait(lambda:state()==3,12) and disc_pinned(),'play_failed')
    return dict(paused=1,resumed=1)
shell('input','tap',*point)
check(wait(lambda:focus('VideoActivity'),30),'video not open')
p['motion']()
t.key('BACK')
t.require(wait(lambda:focus('MainActivity'),18),'no_home')
time.sleep(5)
t.VIDEO = pkg + '/com.aritxonly.bdfun.MainActivity'
p['pinned'] = disc_pinned
t.verify('first',disc)
if disc_pinned():
    t.verify('toggle',toggle)
    t.verify('expand',expand)
    if not disc_pinned() and focus('MainActivity'):
        t.verify('second',disc)
    if disc_pinned(): t.verify('close',close)
if t.failures:raise SystemExit(1)
