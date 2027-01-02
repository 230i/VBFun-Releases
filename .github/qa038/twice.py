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
        shell('input','swipe',360,1582,357,680,280)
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


# SystemUI's transient PiP overlay is not the foreground Activity. Inspect only
# PiP accessibility actions on a disposable AVD. No application text is collected.
def system_control():
    import inspect
    from pathlib import Path
    reader=runpy.run_path("tools/vbfun027-verify.py")['focused_tree']
    src=inspect.getsource(reader).replace('local.test.vbfun.tree','local.test.vbfun.pip').replace('local/test/vbfun/tree','local/test/vbfun/pip').replace('vbfun25-probe-ready','vbfun37-pip-ready')
    src=src.replace("def focused_tree():","def focused_tree(kind):").replace("'-r',target","'-r','-e','op',kind,target")
    src=src.replace(' public void onCreate(Bundle b){super.onCreate(b);start();}', ' String op; public void onCreate(Bundle b){super.onCreate(b);op=b.getString("op");start();}')
    src=src[:src.index(" void visit(")]+src[src.index(" public void onStart()"):]
    src=src[:src.index("   for(int t=0;")]+"""
   SystemClock.sleep(360);
   int n=0,found=0;
   boolean done=false;
   for(AccessibilityWindowInfo w:a.getWindows()){
     if(!w.isInPictureInPictureMode())continue;
     n++;
     AccessibilityNodeInfo root=w.getRoot();
     if(root==null)continue;
     int action="expand".equals(op)?AccessibilityNodeInfo.ACTION_EXPAND:
         "close".equals(op)?AccessibilityNodeInfo.ACTION_DISMISS:0;
     if(action!=0 && (root.getActions() & action)!=0){
        found++;
        if(root.performAction(action)){done=true; break;}
     }
   }
   JSONArray result=new JSONArray();result.put(n);result.put(found);result.put(done);
   out.putString("tree64",android.util.Base64.encodeToString(result.toString().getBytes("UTF-8"),android.util.Base64.NO_WRAP));
""" +src[src.index("  }catch(Exception e)"):]
    env=dict(reader.__globals__,pkg=pkg)
    exec(compile(src,'system-control','exec'),env)
    return env['focused_tree']
pip_control=system_control()
pip_control('prepare')
def menu(kind):
    rect=t.pip_rect()
    t.require(rect and disc_pinned(),'pip_gone')
    count,found,done=pip_control(kind)
    t.report(kind,'ACTION',windows=count,reported=found,accepted=int(done))
    if done or not disc_pinned():return
    # On AVD images without an accessible action, tap the system menu.
    shell('settings','put','secure','accessibility_interactive_ui_timeout_ms','18000')
    l,top,r,b=rect
    shell('input','tap',(l+r)//2,(top+b)//2)
    time.sleep(1.2)
    l,top,r,b=t.pip_rect() or rect
    t.require(disc_pinned(),'pip_gone_before_tap')
    inset=round(int(re.findall(r"\d+",shell('wm','density'))[-1])*24/160)
    x,y=((l+r)//2,(top+b)//2) if kind=='expand' else (r-inset,top+inset)
    t.report(kind,'TAP',x=x,y=y)
    shell('input','tap',x,y)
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
    status('closed')
    t.require(not focus('MainActivity') and not disc_pinned() and state()!=3,'playing_or_foreground_after_close')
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
