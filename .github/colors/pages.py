"""Offline virtual devices only. Export numerical color evidence from known controls, never screen contents."""
import os,re,sys,io,json,time,traceback,colorsys,math
from PIL import Image
import numpy as np
from guest import ui,p,pkg,shell,run,first
import xml.etree.ElementTree as ET
assert os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("VBFUN_DISPOSABLE_TEST")=="yes"
assert pkg=="com.vbfun.android.next.debug"
assert shell('wm','size').endswith('720x1584')
point=ui["point"]
state=''
expected={}
prev={}
faults=[]
allow='首页 动态 我的 设置 登录 消息 收藏 我的收藏 关注 取消 缓存 历史记录 离线缓存 登录后可查看收藏与历史 默认排序 推荐 视频 视频搜索 筛选 搜索 已完成缓存 直播 弹 不限 全部 更多 全屏 弹幕设置 播放设置 自动连播 亮度 色彩风格 跟随系统 账号与我的 恢复默认 深色模式 浅色模式 外观与触感 紫色 蓝色 黄色 播放与手势 允许竖屏播放 稍后再看 系统通知 收到喜欢 回复与@ 选中 自然 返回'.split()
class Missing(Exception): pass
def box(n):return list(map(int,re.findall(r'-?\d+',n['bounds'])))
def tree():
    for _ in range(3):
        try:
            ns=ui['focused_tree']()
            if ns:return ns
        except (RuntimeError,ValueError):pass
        time.sleep(.7)
    raise Missing('tree')
def locate(ns,l):
    return next((n for n in ns if l in (n.get('text'),n.get('content-desc')) and 0<point(n)[0]<720 and 0<point(n)[1]<1584),None)
def got(l,timeout=12,ns=None):
    end=time.monotonic()+timeout
    while True:
        if ns is None:ns=tree()
        if locate(ns,l):return ns
        if time.monotonic()>=end:
            print('KNOWN',state,l,' '.join(y for y in allow if locate(ns,y)))
            raise Missing(l)
        time.sleep(.65);ns=None
def tap(l,ns=None):
    t=got(l,ns=ns)
    x,y=point(locate(t,l))
    shell('input','tap',x,y)
    time.sleep(1.3)
def back():
    shell('input','keyevent','BACK')
    time.sleep(1.4)
def focus():
    st=next((s for s in shell('dumpsys','window').splitlines() if 'mCurrentFocus=' in s),'')
    if pkg+'/' not in st:return '-'
    return st.split(pkg+'/',1)[1].split('}')[0].split(' ')[0].rsplit('.',1)[-1]
def shot():
    if focus()=='-':raise Missing('foreground')
    im=Image.open(io.BytesIO(run('adb','exec-out','screencap','-p'))).convert('RGB')
    if im.size!=(720,1584):raise Missing('rotation')
    return np.array(im,dtype=np.int16)
def snap():
    time.sleep(.55)
    return shot()
def code(c):return ''.join('%02x'%v for v in c)
def rgb(v):return tuple(bytes.fromhex(v))
def tone(c,lo,hi):
    def lum(x):
        f=lambda v:v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
        return sum(k*f(v/255) for k,v in zip([.2126,.7152,.0722],x))
    n=lum(c)
    if lo<=n<=hi:return c
    end=255 if n<lo else 0
    target=lo if n<lo else hi
    a,b=0.,1.
    for _ in range(10):
        t=(a+b)/2
        z=tuple(round(v+(end-v)*t) for v in c)
        if (lum(z)<target)==(end==255):a=t
        else:b=t
    return z
def theme(v,dark):
    h=(v>>14)&511;s=(v>>7)&127;b=v&127
    seed=tuple(round(k*255) for k in colorsys.hsv_to_rgb(h/360,s/100,b/100))
    fill=tone(seed,.105 if dark else 0,.82)
    return dict(fill=fill,ink=tone(seed,.36,.88) if dark else tone(seed,0,.117),media=tone(seed,.105,.82))
def prefs():
    # Read just the two numeric appearance settings from the synthetic test fixture in memory.
    data=ET.fromstring(run('adb','exec-out','run-as',pkg,'cat','shared_prefs/settings.xml'))
    return tuple(int(data.find("int[@name='%s']"%key).get('value')) if data.find("int[@name='%s']"%key) is not None else 0 for key in ('dark_mode','color_style'))
def say(row):print('CQA029 '+json.dumps(row,separators=(',',':'),ensure_ascii=False),flush=True)
def note(tag,why):
    faults.append((state,tag,why))
    say([state,tag,'MISSING',why])
def count(img,target,err=8):
    return int(np.count_nonzero(np.max(np.abs(img-np.asarray(target,dtype=np.int16)),axis=2)<=err))
def sample(key,im,rect,role='ink',minimum=10):
    x1,y1,x2,y2=rect
    rect=[max(x1,0),max(y1,0),min(x2,720),min(y2,1584)]
    x1,y1,x2,y2=rect
    part=im[y1:y2,x1:x2]
    if part.size==0:return note(key,'empty')
    target=expected[role]
    hit=count(part,target)
    old={code(c):count(part,c) for c in set(prev.values()) if all(max(abs(y-x) for x,y in zip(c,v))>18 for v in expected.values())}
    old={k:v for k,v in old.items() if v>=6}
    # Most frequent chromatic color and its support, to distinguish translucency from stale hue.
    px=part.reshape(-1,3)
    px=px[(px.max(1)-px.min(1))>=38]
    dominant=''
    top=0
    if len(px):
        vs,cs=np.unique(px.astype('uint8').view('V3').ravel(),return_counts=True)
        top=int(cs.max())
        dominant=bytes(vs[cs.argmax()]).hex()
    verdict='STALE?' if old else ('OK' if hit>=minimum else 'REVIEW')
    say([state,key,verdict,role,code(target),hit,old,dominant,top,rect])
def region(key,im,ns,l,role='ink',pad=3,minpx=10,icon=False):
    n=locate(ns,l)
    if key.endswith('-bar'):
        n=next((v for v in ns if l in (v.get('text'),v.get('content-desc')) and point(v)[1]>1260),None)
    if n is None:return note(key,l)
    x,y=point(n)
    a,b,c,d=box(n)
    if icon:rect=(x-36,b-88,x+36,b+1)
    else:rect=(a-pad,b-pad,c+pad,d+pad)
    sample(key,im,rect,role,minpx)
def atmain():
    for _ in range(5):
        if focus()=='MainActivity':
            ns=tree()
            if locate(ns,'我的') and locate(ns,'首页'):return ns
        back()
    ui['launch']()
    return got('我的')
def nav(tab):
    ns=atmain()
    if tab=='首页' and locate(ns,'推荐') and first():return ns
    if tab=='我的' and locate(ns,'设置'):return ns
    tap(tab,ns)
    return got({'我的':'设置','动态':'登录','首页':'推荐'}[tab])
def appearance(dark,kind):
    global expected,prev,state
    state=('D-' if dark else 'L-')+kind
    ns=nav('我的')
    tap('设置',ns)
    ns=got('账号与我的',25)
    ui['section']('外观与触感')
    mode='深色模式' if dark else '浅色模式'
    ns=got(mode,20)
    tap(mode,ns)
    time.sleep(1)
    ns=got(mode)
    label={'P':'紫色','Y':'黄色','C':'蓝色'}[kind]
    for _ in range(7):
        hit=locate(ns,label)
        if hit and 310<point(hit)[1]<1190:break
        if hit and point(hit)[1]<311:ui['swipe'](.31,.47)
        else:ui['swipe'](.74,.53)
        ns=tree()
    tap(label,ns)
    ns=got(label)
    if kind=='C':
        n=locate(ns,'饱和度')
        if n and point(n)[1]<1410:
            shell('input','tap',373,point(n)[1])
            time.sleep(1.8)
            ns=got(label)
    md,v=prefs()
    print("PREF",state,md,v,flush=True)
    assert md==(2 if dark else 1) and v>>23==1 and (v>>14)&511=={'P':267,'Y':48,'C':215}[kind]
    prev={**prev,**{str(len(prev))+k:value for k,value in expected.items()}}
    expected=theme(v,dark)
    im=snap()
    lum=int(np.median(im[170:1415:4,10:710:4]))
    say([state,'settings','MODE',md,v,lum,{k:code(t) for k,t in expected.items()}])
    if (lum<128)!=dark:note('settings-mode','unexpected background')
    region('reset',im,ns,'恢复默认')
    samples=[point(n) for n in ns if n.get('text')=='选中']
    preview=expected
    for i,(x,y) in enumerate(sorted(samples)[:2]):
        expected=theme(v,i==1)
        sample('preview'+str(i),im,(x-28,y-10,x+28,y+10),'fill',60)
    expected=preview
    if len(samples)!=2:note('previews','选中')
    for _ in range(4):
        if locate(ns,mode) and point(locate(ns,mode))[1]>350:break
        ui['swipe'](.30,.84);ns=tree()
    im=snap()
    region('theme-mode',im,ns,mode)
    n=locate(ns,mode)
    if n:
        x,y=point(n)
        b=box(n)
        lo,hi=(b[1],b[3]-50) if b[3]-b[1]>100 else (y-240,y-19)
        sample('theme-frame',im,(x-110,lo-4,x+110,hi+2),'fill',40)
    back()
    if focus()!='MainActivity':back()
    got('设置',16)
def mine():
    ns=got('设置')
    im=snap()
    if locate(ns,'离线缓存'):
        for i,l in enumerate(['离线缓存','历史记录','我的收藏','稍后再看']):
            region('mine'+str(i),im,ns,l,icon=True,minpx=45)
    region('mine-login',im,ns,'登录','fill',9,40)
    region('mine-bar',im,ns,'我的','ink',13)
def cache():
    ns=nav('我的')
    tap('设置',ns)
    ns=got('账号与我的',22)
    ns=ui['section']('存储与诊断')
    ns=ui['reach']('管理离线缓存',ns)
    tap('管理离线缓存',ns)
    ns=got('VBFun offline test',20)
    im=snap()
    region('cache',im,ns,'已完成缓存')
    back()
    atmain()
def library():
    shell('am','instrument','-e','destination','library','local.test.vbfun.cache/.OpenCache')
    try:
        if not p['wait_until'](lambda:p['focused']('LibraryActivity'),15):raise Missing('library')
        ns=got('登录',13)
        region('library',snap(),ns,'登录','fill',10,35)
    finally:shell('am','force-stop',pkg)
def feed():
    ns=nav('动态')
    im=snap()
    region('dynamic-login',im,ns,'登录','fill',10,40)
    region('dynamic-bar',im,ns,'动态','ink',15)
def home():
    ns=nav('首页')
    im=snap()
    region('home-label',im,ns,'推荐',minpx=9)
    region('home-bar',im,ns,'首页','ink',15)
def messages():
    ns=got('推荐')
    tap('消息',ns)
    ns=got('系统通知',15)
    im=snap()
    for i,l in enumerate(['回复与@','收到喜欢','系统通知']):
        region('msg'+str(i),im,ns,l,icon=True,minpx=20)
    region('msg-login',im,ns,'登录','fill',10,35)
    back()
def search():
    ns=nav('首页')
    tap('搜索' if locate(ns,'搜索') else '视频搜索',ns)
    time.sleep(1.3)
    shell('input','text','test')
    time.sleep(.65)
    shell('input','keyevent','ENTER')
    ns=got('筛选',15)
    tap('筛选',ns)
    ns=got('默认排序')
    im=snap()
    region('filter',im,ns,'默认排序','fill',8,70)
    region('filter-time',im,ns,'不限','fill',6,60)
    for option in ('全部时长','0-10 分钟','8K','最近一天','新发布'):
        if locate(ns,option):
            tap(option,ns)
            ns=tree()
            if locate(ns,option):region('change-'+option,snap(),ns,option,'fill',7,45)
    back()
    atmain()
def video():
    ns=nav('首页')
    n=next((n for n in ns if 'Test cover 00' in n.get('text','')),None)
    xy=point(n) if n else first()
    if xy is None:raise Missing('card')
    shell('input','tap',*xy)
    if not p['wait_until'](lambda:p['focused']('VideoActivity'),18):raise Missing('play')
    time.sleep(4)
    ns=tree()
    im=snap()
    sample('video-tabs',im,(0,425,719,600),'fill',60)
    if locate(ns,'弹'):region('danmaku',im,ns,'弹','fill',9,25)
    else:note('danmaku','弹')
    shell('input','keyevent','KEYCODE_MEDIA_FAST_FORWARD')
    time.sleep(.9)
    ns=tree()
    if not locate(ns,'全屏'):
        shell('input','tap',355,227);time.sleep(.73)
    imgs=[shot() for _ in range(2)]
    im=max(imgs,key=lambda m:count(m[320:488,:],expected['media']))
    sample('player-seek',im,(0,320,719,488),'media',8)
    ns=tree()
    if locate(ns,'全屏'):
        hits=[n for n in ns if n.get('clickable')=='true' and point(n)[0]>635 and 28<point(n)[1]<187]
        if hits:
            shell('input','tap',*point(hits[0]))
            time.sleep(2)
            ns=tree()
            if locate(ns,'倍速'):
                im=snap()
                region('speed',im,ns,'1',minpx=3)
                region('loop',im,ns,'不循环',minpx=7)
                back()
    back()
    atmain()
def live():
    # The separate test-only instrumentation starts a non-exported activity with dummy room ID 1.
    shell('am','instrument','local.test.vbfun.cache/.OpenCache')
    try:
        if not p['wait_until'](lambda:p['focused']('LiveRoomActivity'),15):raise Missing('room')
        ns=tree()
        if not locate(ns,'关注'):
            shell('input','tap',350,256)
            time.sleep(.6);ns=tree()
        region('live-follow',shot(),ns,'关注','media',7,28)
    finally:
        shell('am','force-stop',pkg)
def attempt(fn,*args):
    try:
        fn(*args)
        return True
    except Exception as e:
        frame=traceback.extract_tb(e.__traceback__)[-1]
        why=str(e) if isinstance(e,Missing) else type(e).__name__+'@'+str(frame.lineno)
        note(fn.__name__,why+' '+focus())
        return False
for dark in (False,True):
    for kind in ('P','Y','C'):
        if os.getenv('PILOT') and (dark,kind) not in ((False,'P'),(True,'C')): continue
        if not attempt(appearance,dark,kind):
            if not attempt(appearance,dark,kind):continue
        for step in (mine,feed,home,messages,search,video,cache):
            attempt(step)
        ui['health']()
        if kind=='C':
            attempt(library)
            attempt(live)
            ui['launch']()
            ns=nav('我的')
            region('restart-login',snap(),ns,'登录','fill',10,40)
            ui['health']()
print('CQAEND',len(faults),flush=True)
assert expected and state=='D-C', 'missing last theme'
