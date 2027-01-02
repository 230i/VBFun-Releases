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
    import tempfile,pathlib
    with tempfile.TemporaryDirectory() as d:
        path=pathlib.Path(d)/'probe.png'
        run('adb','emu','screenrecord','screenshot',path,timeout=15)
        im=Image.open(path).convert('RGB')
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
def count(img,target,err=8):
    return int(np.count_nonzero(np.max(np.abs(img-np.asarray(target,dtype=np.int16)),axis=2)<=err))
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
    label={'P':'紫色','F':'粉色','Y':'黄色','C':'蓝色'}[kind]
    for _ in range(7):
        hit=locate(ns,label)
        if hit and 310<point(hit)[1]<1190:break
        if hit and point(hit)[1]<311:ui['swipe'](.31,.47)
        else:ui['swipe'](.74,.53)
        ns=tree()
    tap(label,ns)
    ns=got(label)
    md,v=prefs()
    print("PREF",state,md,v,flush=True)
    assert md==(2 if dark else 1) and v>>23==1 and (v>>14)&511=={'P':267,'F':339,'Y':48,'C':215}[kind]

    back()
    if focus()!='MainActivity':back()
    ns=got('我的',20)
    got('设置',15)
    time.sleep(1.3)
    ns=got('离线缓存',20)
    image=snap()
    target=theme(v,dark)['fill']
    old=expected.get('fill')
    expected=theme(v,dark)
    for label in ['离线缓存','历史记录','我的收藏','稍后再看','我的']:
        n=locate(ns,label)
        if n is None:raise Missing(label)
        x,y=point(n)
        top,bottom=max(0,y-98),min(1584,y+30)
        region=image[top:bottom,max(0,x-52):min(720,x+52)]
        found=count(region,target)
        stale=count(region,old) if old and target!=old else 0
        print('COLOR040',state,label,code(target),found,stale,flush=True)
        if found<20 or stale>10:faults.append((state,label,found,stale))
    ui['health']()
# Render only sample profile data, with Wi-Fi and mobile data already off.
assert shell('getprop','ro.boot.qemu')=='1' or shell('getprop','ro.kernel.qemu')=='1'
shell('am','instrument','local.test.vbfun.cache/.MineFixture')
time.sleep(7)
assert p['wait_until'](lambda:p['focused']('MainActivity'),20)
for dark,kind in [(False,'F'),(False,'P'),(True,'P'),(True,'F')]:
    appearance(dark,kind)
if faults: raise AssertionError(faults)
