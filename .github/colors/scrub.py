"""Isolated system timeline verification without changing the test build."""
from guest import ui,p,pkg,shell,point,check
import os,re,json,time
assert os.getenv("VBFUN_DISPOSABLE_TEST")=="yes" and os.getenv('GITHUB_ACTIONS')=='true'
assert pkg=='com.vbfun.android.next.debug'
granted=bool(re.search(r'android.permission.POST_NOTIFICATIONS: granted=true',shell('dumpsys','package',pkg)))
check(granted==(os.getenv('DENY')!='1'),'grant')
def record(tag,values):
    print('MQA029',int(granted),tag,json.dumps(values,separators=(',',':')),flush=True)
def probe(k='state'):
    r=shell('am','instrument','-w','-r','-e','media',k,'local.test.vbfun.tree/.Probe',timeout=45)
    m=re.search(r'probe=([0-9,-]+)',r)
    check(m,'no state')
    return list(map(int,m[1].split(',')))
def key(k):shell('input','keyevent','KEYCODE_'+k)
def asleep():return bool(re.search(r'\bmWakefulness\s*=\s*Asleep\b',shell('dumpsys','power')))
def locked():return bool(re.search(r'(?:mShowingLockscreen|isStatusBarKeyguard|mKeyguardShowing|showing)\s*=\s*true\b',shell('dumpsys','window','policy')))
def wake():
    key('WAKEUP')
    time.sleep(1.45)
def attempt(label):
    key('MEDIA_PAUSE')
    time.sleep(1)
    old=probe()
    check(old[0]==2 and 179000<=old[1]<=181000,'duration and pause')
    goal=.70 if old[2]<80000 else .25
    if label=='lock':wake()
    else:
        shell('cmd','statusbar','expand-notifications' if label=='notify' else 'expand-settings')
        time.sleep(2.2)
    for _ in range(3):
        card=probe('ui-'+label)
        if len(card)==8:break
        if label=='lock':wake()
        else:time.sleep(1)
    record(label+'-card',card)
    if len(card)!=8 or not card[-1]:return False
    x,y,right=card[3:6]
    width=right-x
    if not(0<=x<right<=720 and 270<y<1560 and width>260):return False
    aim=int(x+width*goal)
    for step in range(3):
        if label=='lock':
            if asleep():wake()
            key('WAKEUP')
            if not locked():return False
        pos=old[2]/old[1]
        start=round(x+18+(width-36)*pos)
        down=not asleep()
        if step==0:shell('input','swipe',start,y,aim,y,1250)
        elif step==1:shell('input','tap',aim,y)
        else:shell('input','swipe',round(x+.5*width),y,aim,y,900)
        lit=not asleep()
        time.sleep(.8)
        shifted=probe()
        time.sleep(.95)
        held=probe()
        valid=down and lit and shifted[0]==2 and abs(shifted[2]-old[2])>14000 and held[0]==2 and held[2]==shifted[2]
        record(label+'-input',[step,int(down),int(lit),old[2],round(goal*old[1]),shifted[2],held[2],int(valid)])
        if valid:
            key('MEDIA_PLAY')
            time.sleep(1.8)
            after=probe()
            ok=after[0]==3 and 1000<after[3]-held[2]<18000
            record(label+'-resume',[after[0],after[3],int(ok)])
            return ok
        old=held
    return False
shell('input','tap',*point)
check(p["wait_until"](lambda:p["focused"]("VideoActivity"),22),'missing page')
for n in range(10):
    state=probe()
    if state[0]==3 and state[1]>175000:break
    time.sleep(1.5)
record('start',state)
check(state[0]==3 and state[4]&256,'no seek')
time.sleep(2)
key('SLEEP')
check(p['wait_until'](asleep,10),'screen still on')
time.sleep(2)
done=attempt('lock')
wake()
key('MENU')
time.sleep(1.6)
shade=attempt('notify')
if not shade:
    shell('cmd','statusbar','collapse')
    time.sleep(1)
    shade=attempt('expanded')
shell('cmd','statusbar','collapse')
ui['health']()
record('scrub-result',[int(done),int(shade)])
check(done and shade,'timeline')
