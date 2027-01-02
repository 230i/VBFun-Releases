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

def system_control():
    import inspect
    from pathlib import Path
    reader=runpy.run_path("tools/vbfun027-verify.py")['focused_tree']
    src=inspect.getsource(reader).replace('local.test.vbfun.tree','local.test.vbfun.pip').replace('local/test/vbfun/tree','local/test/vbfun/pip').replace('vbfun25-probe-ready','vbfun37-pip-ready')
    src=src.replace("def focused_tree():","def focused_tree(kind):").replace("'-r',target","'-r','-e','op',kind,target")
    src=src.replace(' public void onCreate(Bundle b){super.onCreate(b);start();}', ' String op; public void onCreate(Bundle b){super.onCreate(b);op=b.getString("op");start();}')
    src=src[:src.index(" void visit(")]+src[src.index(" public void onStart()"):]
    src=src[:src.index("   for(int t=0;")]+"""

   SystemClock.sleep(500);
   boolean go=!"prepare".equals(op);
   boolean ok=true;
   if(go){
    int steps=16,dt=13;
    long start=SystemClock.uptimeMillis();
    for(int i=0;i<=steps;i++){
     long time=start+i*dt;
     SystemClock.sleep(Math.max(0,time-SystemClock.uptimeMillis()));
     float p=(float)i/steps;
     float y=1579-(Float.parseFloat(op)*p*(0.55f+0.45f*p));
     android.view.MotionEvent ev=android.view.MotionEvent.obtain(start,time,i==0?0:(i==steps?1:2),360f,y,0);
     ev.setSource(android.view.InputDevice.SOURCE_TOUCHSCREEN);
     ok &= a.injectInputEvent(ev,false);
     ev.recycle();
    }
   }
   JSONArray result=new JSONArray();result.put(go);result.put(ok);
   out.putString("tree64",android.util.Base64.encodeToString(result.toString().getBytes("UTF-8"),android.util.Base64.NO_WRAP));
""" +src[src.index("  }catch(Exception e)"):]
    env=dict(reader.__globals__,pkg=pkg)
    exec(compile(src,'system-control','exec'),env)
    return env['focused_tree']
pip_control=system_control()
pip_control('prepare')
def situation(key):
    w=shell('dumpsys','window')
    top=next((v for v in w.splitlines() if 'mCurrentFocus=' in v),'').lower()
    acts=shell('dumpsys','activity','activities')
    quick=shell('dumpsys activity service TouchInteractionService 2>/dev/null; true')
    app=[ln for ln in acts.splitlines() if 'autoenter' in ln.lower()]
    targets=re.findall(r'(?:endTarget|end target)(?:\s*[:=]\s*|\s+)(HOME|RECENTS|LAST_TASK|NEW_TASK)',quick,re.I)
    t.report(key,'STATUS',launcher=int('launcher' in top or 'nexuslauncher' in top),recents=int('recents' in top),app=int(pkg in top),auto=int(any(re.search('autoenter[^,]{0,20}true',ln,re.I) for ln in app)),declared=len(app),home=sum(k.upper()=='HOME' for k in targets),recent=sum(k.upper()=='RECENTS' for k in targets))

def inner_bands(raw,rect):
    # The full-screen detector can include similarly coloured wallpaper. Directly
    # measure the five transitions INSIDE the player. Cropping alone cannot pass.
    import statistics
    rate=p['WIDTH']/720
    l,top,r,b=[round(i*rate) for i in rect]
    sw=p['WIDTH']
    rows=[]
    isolated=bytearray(len(raw))
    for y in range(top,b):
        start=3*(sw*y+l)
        end=3*(sw*y+r)
        isolated[start:end]=raw[start:end]
        if not (.08<(y-top)/(b-top)<.28 or .72<(y-top)/(b-top)<.92): continue
        flags=[]
        for x in range(l,r):
            j=3*(sw*y+x)
            red,green,blue=raw[j:j+3]
            mid=(max(red,green,blue)+min(red,green,blue))/2
            flags.append(((red>mid)*4+(green>mid)*2+(blue>mid)) if max(red,green,blue)-min(red,green,blue)>55 else 0)
        cuts=[]
        for before,after in [(4,6),(6,2),(2,3),(3,1),(1,5)]:
            cut=next((x for x in range(2,len(flags)-2) if flags[x-2:x]==[before]*2 and flags[x+1:x+3]==[after]*2),None)
            if cut is None:break
            cuts.append(cut+int(flags[cut]==before))
        if len(cuts)==5: rows.append(cuts)
    if len(rows)<8:return None
    cuts=[statistics.median(col) for col in zip(*rows)]
    pitch=(cuts[4]-cuts[0])/4
    span=r-l
    worst=max(abs(c-span*i/6)/span for i,c in enumerate(cuts,1))
    measured=p['locate'](bytes(isolated))
    original=p['locate'](raw)
    t.report('stripes','MEASURE',window=span,external=original[2] if original else -1,
        internal=measured[2] if measured else -1,estimated=round(6*pitch,2),error=round(worst,3),rows=len(rows))
    t.require(.94<=6*pitch/span<=1.06 and worst<.035,'stripe_geometry')
    return measured

def early():
    # Measure only the actual pinned bounds, with rounded corners excluded.
    # Do not count a coloured loading placeholder as a decoded frame.
    t0=time.monotonic()
    first=None
    seen=0
    dark=0
    for i in range(14):
        rect=t.pip_rect()
        if not rect:time.sleep(.10);continue
        raw=p['frame']()
        ms=round((time.monotonic()-t0)*1000)
        sw=p['WIDTH']
        l,top,r,b=[round(i*sw/720) for i in rect]
        if r-l<20 or b-top<10 or b>len(raw)//(3*sw):continue
        seen+=1
        cropped=bytearray(len(raw))
        low=n=0
        for y in range(top+2,b-2):
            start=3*(sw*y+l+3)
            end=3*(sw*y+r-3)
            cropped[start:end]=raw[start:end]
            for j in range(start,end,3):
                n+=1
                if max(raw[j:j+3])<=22:low+=1
        sample=p['locate'](bytes(cropped))
        if sample and first is None:first=ms
        dark+=int(low/n>.92)
        t.report('early','SAMPLE',ms=ms,black=round(low/n,3),video=int(bool(sample)),w=r-l,h=b-top)
        if ms>=4200 and seen>=4:break
    log=shell('logcat','-d','-s','DiscPip:D')
    t.report('early','SUMMARY',seen=seen,dark=dark,first=first if first is not None else -1,
        retries=log.count('retry='),render=log.count('frame=true'))
    t.require(seen>0,'missing_bounds')

def disc():
    t.require(focus('MainActivity') and not p['pinned']() and state()==3, 'main_disc_not_active')
    if os.environ['LEAVE']=='gesture':
        # Only send another gesture if the foreground application did not actually change.
        t.require(shell('settings','get','secure','navigation_mode').strip()=='2','wrong_nav')
        for attempt,(x,y,duration) in enumerate(((360,1040,208),(360,880,208),(360,680,208)),start=1):
            situation('start_'+str(attempt))
            sent,ok=pip_control(str(1579-y))
            t.require(sent and ok,'input_not_sent')
            wait(lambda:p['pinned']() or not focus('MainActivity'),6)
            if not p['pinned']():time.sleep(.5)
            if p['pinned']() or not focus('MainActivity'):break
        t.require(not focus('MainActivity') or p['pinned'](),'did_not_leave_app')
    else:t.key('HOME')
    if not wait(p['pinned'],15):
        status('home')
        raise t.ProbeError('no_system_window')
    early()
    status('pinned')
    previous=None
    for i in range(12):
        time.sleep(.88)
        rect=t.pip_rect()
        sample=inner_bands(p['frame'](),rect) if rect else None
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

shell('input','tap',*point)
check(wait(lambda:focus('VideoActivity'),30),'video not open')
p['motion']()
t.key('BACK')
t.require(wait(lambda:focus('MainActivity'),18),'no_home')
time.sleep(6)
t.VIDEO = pkg + '/com.aritxonly.bdfun.MainActivity'
p['pinned'] = disc_pinned
t.verify('direct_gesture',disc)
if t.failures:raise SystemExit(1)
