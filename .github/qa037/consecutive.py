"""Offline synthetic recommendation layout. No user data or full UI exported."""
import os,re,time
assert os.environ.get('VBFUN_DISPOSABLE_TEST')=='yes'
from guest import p,ui,shell,check,first
assert any(shell('getprop',k)=='1' for k in ('ro.boot.qemu','ro.kernel.qemu'))
from pathlib import Path
import io
from PIL import Image

import subprocess
from guest import pkg
start_pid=shell('pidof',pkg).strip()
check(start_pid,'not running')
def still_running():
    try:return bool(start_pid) and shell('pidof',pkg).strip()==start_pid
    except subprocess.SubprocessError:return False
def read_anchor():
    for attempt in range(3):
        try:return first()
        except subprocess.CalledProcessError:
            print('ROT036 probe failed same_process',int(still_running()),flush=True)
            if attempt==2:raise
            time.sleep(2)
            check(still_running(),'application process lost')
def layout(width,height,label):
    shell('wm','size',f'{height}x{width}')
    shell('wm','density','220')
    shell('wm','user-rotation','lock','1')
    time.sleep(6)
    cards={}
    for _ in range(4):
        for n in ui['focused_tree']():
            m=re.search(r'Test cover (\d\d)',n.get('text','')+' '+n.get('content-desc',''))
            if m:
                cards.setdefault(m.group(1),p['midpoint'](n))
        if '00' in cards and len(cards)>2:break
        time.sleep(1.2)
    dims=shell('dumpsys','window','displays')
    display=shell('dumpsys','display')
    actual = (width,height) if (f'cur={width}x{height}' in dims or
        f'real {width} x {height}' in display or f'logicalWidth={width}, logicalHeight={height}' in display) else (0,0)
    centers=[]
    for x,y in sorted(cards.values()):
        if not centers or x-centers[-1]>40:centers.append(x)
    cols=len(centers)
    print('ROT036',label,'centers',centers,flush=True)
    print('ROT036',label,'size',*actual,'columns',cols,'cards',len(cards),'anchor',cards.get('00'),flush=True)
    check(actual==(width,height),'unexpected orientation')
    check('00' in cards and cols>=3,'missing first card or narrow layout')
    check(all(0<x<width and 0<y<height for x,y in cards.values()),'out of bounds')
    before=read_anchor()
    print('ROT036',label,'anchor_check',before,flush=True)
    check(before and max(abs(x-y) for x,y in zip(cards['00'],before))<=5,'card not stable')
    shell('input','tap',*before)
    check(p['wait_until'](lambda:p['focused']('VideoActivity'),26),'no detail')
    images=[]
    for attempt in range(18):
        time.sleep(.75)
        raw=Image.open(io.BytesIO(p['run']('adb','exec-out','screencap','-p'))).convert('RGB')
        if attempt==0:print('ROT036',label,'video_source_size',raw.size,flush=True)
        im=raw.resize((p['WIDTH'],round(raw.height*p['WIDTH']/raw.width)))
        sample=p['locate'](im.tobytes())
        if not sample:continue
        if images and max(abs(v-u) for v,u in zip(images[-1][:4],sample[:4]))<=3 and abs(images[-1][4]-sample[4])>.065:
            print('ROT036',label,'moving video',sample[2],sample[3],flush=True)
            break
        images.append(sample)
    else:raise AssertionError('no moving video on tablet')
    for _ in range(4):
        if any('评论' in n.get('text','') for n in ui['focused_tree']()):break
        time.sleep(.9)
    shell('input','keyevent','BACK')
    check(p['wait_until'](lambda:p['focused']('MainActivity'),18),'single back failed')
    time.sleep(2.5)
    after=read_anchor()
    print('ROT036',label,'after',after,flush=True)
    check(after and max(abs(x-y) for x,y in zip(cards['00'],after))<=5,'card drift')
    p['check_crash']()
    check(still_running(),'application restarted')
    print('ROT036',label,'same_process',1,flush=True)
    print('ROT036',label,'PASS video,back,anchor',flush=True)
try:
    errors=[]
    for dims in ((1440,1080,'4x3'),(1728,1080,'16x10')):
        try:layout(*dims)
        except Exception as exc:
            print('ROT036',dims[2],'FAIL',type(exc).__name__,str(exc)[:40] if type(exc).__name__=='Failure' else '',flush=True)
            errors.append(exc)
    if errors:raise errors[0]
finally:
    shell('wm','user-rotation','lock','0')
    shell('wm','size','reset')
    shell('wm','density','reset')
