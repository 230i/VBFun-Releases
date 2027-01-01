"""Offline debug fixture. Run as follow.py with the main loop removed from pages.py.
Only aggregate pixel counts, named controls and fixture dimensions leave the device.
"""
import json
import time
import numpy as np
import pages as a

# Do not depend on the history of previous themes. MODE is emitted by appearance()
# immediately after validating the selected preference and BEFORE sampling reset.
original_say = a.say
original_sample = a.sample
phase = 'first'
reference = None
recorded = set()
api = int(a.shell('getprop', 'ro.build.version.sdk').strip())
assert api in (35, 36, 37)

def emit(**values):
    print('CQA030 ' + json.dumps(dict(api=api, phase=phase, state=a.state, **values),
                                 ensure_ascii=False, separators=(',', ':')), flush=True)

def log(row):
    global reference
    if row[2] == 'MODE':
        reference = a.theme(row[4], False)['ink']
        a.prev = {'light-ink': reference} if row[3] == 2 else {}
        emit(key='settings', mode=row[3], style=row[4], median=row[5],
             expected=row[6], ref=a.code(reference))
    if row[2] == 'MISSING':
        emit(key=row[1], missing=row[3])
    # Keep the old array format, with R-* reserved for the final return to dark.
    original_say([('R-' + row[0][-1]) if phase == 'return' else row[0], *row[1:]])

def expand(mask):
    """One Chebyshev pixel in any direction, clipped to the sampled rectangle."""
    h, w = mask.shape
    pad = np.pad(mask, 1)
    return np.logical_or.reduce([pad[i:i+h,j:j+w] for i in range(3) for j in range(3)])

def sample(key, im, rect, role='ink', minimum=10):
    assert reference is not None
    original_sample(key, im, rect, role, minimum)
    x1,y1,x2,y2 = rect
    box = [max(x1,0), max(y1,0), min(x2,720), min(y2,1584)]
    x1,y1,x2,y2 = box
    pixels = im[y1:y2,x1:x2]
    if not pixels.size:
        return
    target = a.expected[role]
    def delta(c):
        return np.max(np.abs(pixels - np.asarray(c, dtype=np.int16)), axis=2)
    dt, dr = delta(target), delta(reference)
    t, r = dt <= 8, dr <= 8
    near = expand(t)
    core = r[:-1,:-1] & r[1:,:-1] & r[:-1,1:] & r[1:,1:]
    emit(key=key, role=role, box=box, minimum=minimum,
         target=a.code(target), hit=int(t.sum()), exact=int((dt==0).sum()),
         ref=a.code(reference), matches=int(r.sum()), refExact=int((dr==0).sum()),
         near1=int((r & near).sum()), near2=int((r & expand(near)).sum()),
         refSquares=int(core.sum()))
    recorded.add((phase, a.state, key))

a.say = log
a.sample = sample

def movie():
    a.nav('首页')
    xy = a.first()
    if not xy:
        raise a.Missing('card')
    a.shell('input','tap',*xy)
    if not a.p['wait_until'](lambda:a.p['focused']('VideoActivity'),20):
        raise a.Missing('play')
    time.sleep(4)
    ns = a.got('弹', 10)
    im = a.snap()
    # Original region includes the bottom of the video and part of the danmaku control.
    sample('video-tabs', im, (0,425,719,600), 'fill', 60)
    a.region('danmaku', im, ns, '弹', 'fill', 9, 25)
    # Secondary, separate crop around the left tab, never counted as a 47th item.
    tab = a.locate(ns, '简介')
    if tab and 0 < a.point(tab)[0] < 260:
        x,y = a.point(tab)
        sample('intro-only', im, (x-65,y-25,x+65,y+25), 'fill', 24)
    else:
        y = a.point(a.locate(ns,'弹'))[1]
        sample('intro-anchor', im, (30,y-25,165,y+25), 'fill', 24)

    a.shell('input','keyevent','KEYCODE_MEDIA_FAST_FORWARD')
    time.sleep(.9)
    for _ in range(3):
        ns = a.tree()
        if a.locate(ns, '倍速') and a.locate(ns, '不循环'):
            break
        if not a.locate(ns, '全屏'):
            a.shell('input','tap',355,227)
            time.sleep(.73)
            ns = a.tree()
        if a.locate(ns, '全屏'):
            buttons = [n for n in ns if n.get('clickable')=='true' and
                       a.point(n)[0]>635 and 28<a.point(n)[1]<187]
            if buttons:
                a.shell('input','tap',*a.point(buttons[0]))
                time.sleep(2)
    ns = a.got('不循环', 6)
    if not a.locate(ns,'倍速') or not a.locate(ns,'1'):
        raise a.Missing('speed')
    im = a.snap()
    a.region('speed', im, ns, '1', minpx=3)
    a.region('loop', im, ns, '不循环', minpx=7)
    a.back()
    a.back()
    a.atmain()

def restart():
    a.ui['launch']()
    ns = a.nav('我的')
    a.region('restart-login', a.snap(), ns, '登录', 'fill', 10, 40)

def run():
    global phase, reference
    for phase, dark, colors in [('first',True,'CYP'), ('light',False,'PYC'),
                                ('return',True,'CYP')]:
        for kind in colors:
            reference = None
            if not a.attempt(a.appearance, dark, kind):
                if not a.attempt(a.appearance, dark, kind):
                    continue
            for step in [movie] + ([a.library, a.live, restart] if kind=='C' else []):
                if not a.attempt(step):
                    if step == movie:
                        a.attempt(a.atmain)
                    a.attempt(step)
            a.ui['health']()
    missing = []
    for stage, prefix in [('first','D-'), ('light','L-'), ('return','D-')]:
        for kind in 'CYP':
            keys = ['video-tabs', 'danmaku']
            if kind == 'C':
                keys += ['reset', 'theme-mode', 'preview1', 'loop', 'library',
                         'live-follow', 'restart-login']
                if api == 37:
                    keys += ['speed']
            if kind == 'Y':
                keys += ['preview1', 'speed']
            missing.extend((stage,prefix+kind,k) for k in keys
                           if (stage,prefix+kind,k) not in recorded)
    emit(key='end', faults=len(a.faults), captured=len(recorded), absent=missing)
    print('CQAEND', len(a.faults), flush=True)
    assert not missing, 'incomplete color run'

if __name__ == '__main__':
    run()
