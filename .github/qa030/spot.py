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


def stable_login():
    a.shell('am','instrument','-e','destination','library','local.test.vbfun.cache/.OpenCache')
    try:
        if not a.p['wait_until'](lambda:a.p['focused']('LibraryActivity'),15):
            raise a.Missing('library')
        a.got('登录',13)
        time.sleep(2.0)
        for index in range(3):
            before=a.got('登录',6)
            rect=a.box(a.locate(before, '登录'))
            image=a.snap()
            after=a.got('登录',6)
            if a.box(a.locate(after,'登录')) != rect:
                raise a.Missing('login moved during capture')
            a.region('fixed-login-'+str(index), image,before,'登录','fill',10,35)
            time.sleep(.65)
    finally:
        a.shell('am','force-stop',a.pkg)

for phase, dark in [('first',True),('light',False),('return',True)]:
    reference=None
    assert a.attempt(a.appearance,dark,'C') or a.attempt(a.appearance,dark,'C')
    assert a.attempt(stable_login) or a.attempt(stable_login)
    a.ui['health']()
    for key in ('theme-mode','preview1','reset','fixed-login-0','fixed-login-1','fixed-login-2'):
        assert (phase,a.state,key) in recorded
print('CQAEND',len(a.faults),flush=True)
