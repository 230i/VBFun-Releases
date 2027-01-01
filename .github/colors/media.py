"""Synthetic VOD playback on an offline emulator. Export only test counters."""
from guest import ui,p,pkg,shell,run,point,check
import time,re,os,json
assert os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get("VBFUN_DISPOSABLE_TEST")=="yes"
assert pkg=='com.vbfun.android.next.debug'
granted=bool(re.search(r'android.permission.POST_NOTIFICATIONS: granted=true',shell('dumpsys','package',pkg)))
def show(key,res):
    print('MQA029',int(granted),key,json.dumps(res,separators=(',',':')),flush=True)
def probe(k='state'):
    for _ in range(2):
        x=shell('am','instrument','-w','-r','-e','media',k,'local.test.vbfun.tree/.Probe',timeout=45)
        v=re.search(r'probe=([0-9,-]+)',x)
        if v:return [int(f) for f in v[1].split(',')]
        time.sleep(.65)
    raise RuntimeError('no synthetic state returned')
def wait(key,test,timeout=13):
    end=time.monotonic()+timeout
    while True:
        state=probe()
        if test(state) or time.monotonic()>=end:
            show(key,state)
            return test(state)
        time.sleep(.7)
def asleep():
    return bool(re.search(r'\bmWakefulness\s*=\s*Asleep\b',shell('dumpsys','power')))
def key(k):
    shell('input','keyevent','KEYCODE_'+k)
def visible(label):
    time.sleep(2)
    for attempt in range(4):
        info=probe('ui-'+label)
        if len(info)==8:break
        time.sleep(1)
    show(label,info)
    if len(info)==8:
        _,_,_,left,y,right,maximum,enabled=info
        if enabled and 0<y<1584 and 0<=left<right<=720 and right-left>=256:
            # The control may expose fractional units. Use 180s from the active media session.
            maximum=probe()[1]
            if not 179000<=maximum<=181000:return False
            x=lambda t:round(left+(right-left)*t)
            key('MEDIA_PAUSE')
            time.sleep(.75)
            old=probe()[2]
            target=.38 if label=='wake' else .74 if label=='shade' else .25
            if abs(old/maximum-target)<.17:target=.77 if target<.5 else .23
            time.sleep(.9)
            shell('input','swipe',x(min(.90,max(.05,old/180000))),y,x(target),y,800)
            time.sleep(1.6)
            new=probe()
            show(label+'-drag',[old,*new])
            time.sleep(1.2)
            hold=probe()
            valid=new[0]==2 and abs(new[2]-old)>14000 and abs(new[2]-target*maximum)<18000 and hold[0]==2 and hold[2]==new[2]
            key('MEDIA_PLAY')
            time.sleep(2)
            after=probe()
            valid=valid and after[0]==3 and 1000<after[3]-hold[2]<18000
            show(label+'-real',[int(valid),old,new[2],hold[2],after[3]])
            return valid
    return False
def visit(playing):
    pos=probe()[3]
    ns=ui['focused_tree']()
    candidates=[n for n in ns if any(x in n.get('text','') for x in ['Sample','Offline']) and ui['point'](n)[1]>340]
    show('creator-matches',len(candidates))
    if not candidates:return False
    target=min(candidates,key=lambda n:ui['point'](n)[1])
    shell('input','tap',*ui['point'](target))
    if not p['wait_until'](lambda:p['focused']('SpaceActivity'),12):
        show('creator-activity',0)
        return False
    time.sleep(2.5)
    state=probe()
    show('creator-open' if playing else 'creator-paused',[pos,*state])
    ok=(state[0]==3 and pos+1300<state[3]<pos+30000) if playing else (state[0]==2 and abs(state[3]-pos)<1000)
    if playing and os.getenv('NOBG'):
        key('SLEEP')
        try:
            time.sleep(2.6)
            ok=wait('creator-hidden',lambda x:x[0]==2) and asleep() and ok
        finally:key('WAKEUP')
        return ok
    key('BACK')
    if not p['wait_until'](lambda:p['focused']('VideoActivity'),10):return False
    time.sleep(2)
    now=probe()
    show('creator-return' if playing else 'paused-return',now)
    if playing:return ok and now[0]==3 and state[3]+1000<now[3]<state[3]+30000
    return ok and now[0]==2 and abs(now[2]-pos)<1000
show('grant',int(granted))
check(granted==(os.environ.get('DENY')!='1'),'unexpected permission')
shell('input','tap',*point)
check(p["wait_until"](lambda:p["focused"]("VideoActivity"),22),'missing playback page')
checks=[]
checks.append(wait('start',lambda x:x[0]==3 and 179000<=x[1]<=181000 and (x[4]&256)>0 and x[6]==1,30))
time.sleep(2)
if os.getenv('NOBG'):
    checks.append(visit(True))
    show('creator-tests',checks)
    check(all(checks),'creator background guard')
    raise SystemExit()
if not granted:
    before=visit(True)
    show('creator-continuity',int(before))
    if not os.getenv('BASELINE'):checks.append(before)
    key('MEDIA_PAUSE')
    checks.append(wait('pause-before-visit',lambda x:x[0]==2))
    checks.append(visit(False))
    key('MEDIA_PLAY')
    checks.append(wait('play-after-visit',lambda x:x[0]==3))
key('SLEEP')
try:
    checks.append(p['wait_until'](asleep,10))
    time.sleep(2.3)
    checks.append(wait('asleep-playing',lambda x:x[0]==3))
    key('MEDIA_PAUSE')
    checks.append(wait('paused',lambda x:x[0]==2))
    # Separate optional control-client compatibility from a real SystemUI drag.
    probe('seek')
    sample=probe()
    show('controller-66s',[int(sample[0]==2 and abs(sample[2]-66000)<1000),sample[2]])
    time.sleep(1.65)
    checks.append(wait('hold',lambda x:x[0]==2 and abs(x[2]-sample[2])<1000))
    key('MEDIA_PLAY')
    time.sleep(2)
    checks.append(wait('resumed',lambda x:x[0]==3 and 1000<x[3]-sample[2]<24000))
    checks.append(asleep())
finally:
    key('WAKEUP')
time.sleep(2)
locked=bool(re.search(r'(?:mShowingLockscreen|isStatusBarKeyguard|mKeyguardShowing|showing)\s*=\s*true\b',shell('dumpsys','window','policy')))
show('keyguard',int(locked))
checks.append(locked and visible('wake'))
key('MENU')
time.sleep(1)
shell('cmd','statusbar','expand-notifications')
shade=visible('shade')
shell('cmd','statusbar','expand-settings')
expanded=visible('expanded')
checks.append(shade or expanded)
shell('cmd','statusbar','collapse')
time.sleep(1)
ui['health']()
show('tests',checks)
check(all(checks),'media controls')
