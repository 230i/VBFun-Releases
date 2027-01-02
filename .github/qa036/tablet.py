"""Offline synthetic recommendation layout. No user data or full UI exported."""
import os,re,time
assert os.environ.get('VBFUN_DISPOSABLE_TEST')=='yes'
from guest import p,ui,shell,check,first
assert any(shell('getprop',k)=='1' for k in ('ro.boot.qemu','ro.kernel.qemu'))
from pathlib import Path
import tempfile,struct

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
                cards[m.group(1)]=p['midpoint'](n)
        if '00' in cards and len(cards)>2:break
        time.sleep(1.2)
    with tempfile.TemporaryDirectory() as tmp:
        png=Path(tmp)/'probe.png'
        p['run']('adb','emu','screenrecord','screenshot',png,timeout=15)
        actual=struct.unpack('>II',png.read_bytes()[16:24])
    cols=len(set(x for x,y in cards.values()))
    print('ROT036',label,'size',*actual,'columns',cols,'cards',len(cards),'anchor',cards.get('00'),flush=True)
    check(actual==(width,height),'unexpected orientation')
    check('00' in cards and cols>=3,'missing first card or narrow layout')
    check(all(0<x<width and 0<y<height for x,y in cards.values()),'out of bounds')
    shell('input','tap',*cards['00'])
    check(p['wait_until'](lambda:p['focused']('VideoActivity'),26),'no detail')
    images=[]
    for attempt in range(18):
        time.sleep(.75)
        sample=p['locate'](p['frame']())
        if not sample:continue
        if images and max(abs(v-u) for v,u in zip(images[-1][:4],sample[:4]))<=3 and abs(images[-1][4]-sample[4])>.065:
            print('ROT036',label,'moving video',sample[2],sample[3],flush=True)
            break
        images.append(sample)
    else:raise AssertionError('no moving video on tablet')
    shell('input','keyevent','BACK')
    check(p['wait_until'](lambda:p['focused']('MainActivity'),18),'single back failed')
    time.sleep(2.5)
    after=first()
    check(after and max(abs(x-y) for x,y in zip(cards['00'],after))<=5,'card drift')
    p['check_crash']()
    print('ROT036',label,'PASS video,back,anchor',flush=True)
try:
    layout(1440,1080,'4x3')
    layout(1728,1080,'16x10')
finally:
    shell('wm','user-rotation','lock','0')
    shell('wm','size','reset')
    shell('wm','density','reset')
