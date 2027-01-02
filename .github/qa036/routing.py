"""Synthetic offline assistant commands from stopped and active app, and direct PiP."""
import time,os,runpy
assert os.getenv('VBFUN_DISPOSABLE_TEST')=='yes' and os.getenv('GITHUB_ACTIONS')=='true'
from guest import p,ui,pkg,point,first,shell,check
from PIL import Image
import io
assert shell('getprop','ro.kernel.qemu')=='1' or shell('getprop','ro.boot.qemu')=='1'
import device as t
ctrl=runpy.run_path('tools/emu27_controls.py')
wait,focus=p['wait_until'],p['focused']
t.p,t.shell,t.wait,t.focused,t.state,t.asleep,t.width,t.height=p,shell,wait,focus,ctrl['state'],ctrl['asleep'],720,1584
def rotate():
    try:
        shell('wm','user-rotation','lock','1')
        time.sleep(6)
        win=shell('dumpsys','window','displays')
        screen=Image.open(io.BytesIO(p['run']('adb','exec-out','screencap','-p'))).size
        right=max([p['midpoint'](n)[0] for n in ui['focused_tree']()]+[0])
        t.report('rotate','SIZE',w=screen[0],h=screen[1],right=right)
        t.require(focus('MainActivity') and right>720 and screen==(1584,720),'rotation')
        return dict(w=1584,h=720)
    finally:
        shell('wm','user-rotation','lock','0')
        time.sleep(4)
def launch(command,token,mode):
    if mode=='cold':shell('am','force-stop',pkg)
    flags=['-f','0x20000000'] if mode=='top' else []
    out=shell('am','start','-W','-a',command,'-c','android.intent.category.DEFAULT','--es','query',token,'-p',pkg,*flags,timeout=45)
    time.sleep(4)
    for _ in range(3):
        tree=ui['focused_tree']()
        has=lambda q:any(q in n.get(k,'') for n in tree for k in ('text','content-desc'))
        if has(token):break
        time.sleep(1)
    t.report(mode+token,'STATE',ok=int('Status: ok' in out),reuse=int('task has been brought' in out),top=int('delivered' in out),fields=len(tree),visible=int(has(token)),search=int(has('搜索')),home=int(has('首页')),first=int(bool(first())),guide=int(has('轻松逛')))
    t.require(has(token),'absent')
    return dict(query_visible=1)
def direct():
    shell('am','force-stop',pkg)
    ui['launch']()
    time.sleep(4)
    xy=first()
    check(xy,'missing seeded card')
    shell('input','tap',*xy)
    check(wait(lambda:focus('VideoActivity'),22),'video not open')
    p['motion']()
    time.sleep(1)
    t.key('HOME')
    t.require(wait(p['pinned'],20),'not_pinned')
    time.sleep(2)
    x,y,w,h,_=p['motion'](small=True)
    rect=t.pip_rect()
    t.require(rect,'bounds_missing')
    l,top,r,b=rect
    scale=720/p['WIDTH']
    fx,fy=w*scale/(r-l),h*scale/(b-top)
    dx,dy=abs(x*scale-(l+r)/2)/(r-l),abs(y*scale-(top+b)/2)/(b-top)
    t.report('direct','SAMPLE',w=r-l,h=b-top,fill_x=round(fx,3),fill_y=round(fy,3),dx=round(dx,3),dy=round(dy,3))
    t.require(.90<=fx<=1.07 and .87<=fy<=1.10 and max(dx,dy)<.08,'fill')
    return dict(pinned=1,motion=1)
t.verify('rotate',rotate)
for mode in ['warm','cold','top']:
    for i,action in enumerate(('android.intent.action.SEARCH','android.media.action.MEDIA_PLAY_FROM_SEARCH')):
        token='query'+mode+str(i)
        t.verify(token,lambda:launch(action,token,mode))
t.verify('direct_pip',direct)
if t.failures:raise SystemExit(1)
