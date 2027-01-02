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
def status(k):
    s=shell('dumpsys','activity','services',pkg)
    w=shell('dumpsys','window')
    log=shell('logcat','-d','-t','900','-s','ActivityTaskManager:I','ActivityManager:I','MediaSessionService:I','AudioService:I','MediaFocusControl:I')
    lines=[l for l in log.splitlines() if pkg in l]
    t.report(k,'STATE',playing=state(),asleep=int(asleep()),main=int(focus('MainActivity')),video=int(focus('VideoActivity')),pinned=int(p['pinned']()),service=int('BackgroundPlaybackService' in s),fg=int('isForeground=true' in s),locked=int('mShowingLockscreen=true' in w),land=int('cur=1584x720' in w),bal=sum('BAL_BLOCK' in l or 'Background activity launch blocked' in l for l in lines),fgs=sum('not allowed' in l.lower() or 'denied' in l.lower() for l in lines),audio=sum('requestAudioFocus' in l for l in lines))
def inspectsearch(act,token):
    out=shell('am','start','-W','-a',act,'-c','android.intent.category.DEFAULT','--es','query',token,'-p',pkg,timeout=45)
    time.sleep(3)
    tree=ui['focused_tree']()
    has=lambda q:any(q in n.get(k,'') for n in tree for k in ('text','content-desc'))
    t.report(token,'STATE',ok=int('Status: ok' in out),fields=len(tree),visible=int(has(token)),search=int(has('搜索')),home=int(has('首页')),guide=int(has('轻松逛')))
    t.require(has(token),'absent')
    return dict(query_visible=1)
def rotate():
    try:
        shell('wm','user-rotation','lock','1')
        time.sleep(5)
        status('rotate')
        height=len(p['frame']())//(3*p['WIDTH'])
        tree=ui['focused_tree']()
        right=max([p['midpoint'](n)[0] for n in tree]+[0])
        t.report('rotate','SIZE',sample_h=height,right=right)
        t.require(focus('MainActivity') and right>720 and height<p['WIDTH'],'rotation')
        return dict(w=1584,h=720)
    finally:
        shell('wm','user-rotation','lock','0')
        time.sleep(4)
def resume():
    t.key('MEDIA_PAUSE')
    t.require(wait(lambda:state()==2,10),'cannot_pause')
    t.key('HOME')
    time.sleep(4)
    status('before_sleep')
    t.key('SLEEP')
    t.require(wait(asleep,8),'not_asleep')
    time.sleep(2)
    status('paused')
    try:
        for k in ('MEDIA_PLAY','dispatch','session','MEDIA_PLAY_PAUSE'):
            if k=='dispatch':shell('cmd','media_session','dispatch','play')
            elif k=='session':
                sessions=shell('cmd','media_session','list-sessions')
                tag=next((line.split('tag=',1)[1].split(',',1)[0].strip() for line in sessions.splitlines() if pkg in line and 'tag=' in line),None)
                if tag and re.fullmatch('[A-Za-z0-9_.:-]+',tag):shell('echo play | cmd media_session monitor '+tag)
            else:t.key(k)
            time.sleep(4)
            status(k)
            if state()==3: return dict(actual=k,screen_off=int(asleep()))
        raise t.ProbeError('paused')
    finally:t.wake()
def visit():
    p['launch']()
    t.require(wait(lambda:focus('VideoActivity'),15),'video_lost')
    if state()==2:t.key('MEDIA_PLAY')
    p['motion']()
    t.key('BACK')
    t.require(wait(lambda:focus('MainActivity'),15),'no_home')
    time.sleep(5)
    status('before_pip')
    return t.disc_pip()
status('start')
t.verify('rotate',rotate)
for action,token in [('android.intent.action.SEARCH','qa36search'),('android.media.action.MEDIA_PLAY_FROM_SEARCH','qa36media')]:
    t.verify(token,lambda:inspectsearch(action,token))
    for _ in range(4):
        if first() and focus('MainActivity'):break
        t.key('BACK')
        time.sleep(2)
        if not focus('MainActivity'):p['launch']()
shell('am','force-stop',pkg)
ui['launch']()
time.sleep(4)
xy=first()
check(xy,'missing guest card')
shell('input','tap',*xy)
check(wait(lambda:focus('VideoActivity'),30),'video not open')
p['motion']()
status('start_video')
t.verify('paused_home',resume)
t.verify('pip',visit)
status('after_pip')
if t.failures:raise SystemExit(1)
