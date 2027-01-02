"""Disposable emulator only. Compare gestures, session commands and paused ExoPlayer positions."""
import json
import os
import re
import time

if os.getenv('GITHUB_ACTIONS') != 'true' or os.getenv('VBFUN_DISPOSABLE_TEST') != 'yes':
    raise RuntimeError('requires disposable CI emulator')
from guest import ui, p, pkg, shell, point, check

check(pkg == 'com.vbfun.android.next.debug', 'debug package')
granted = bool(re.search(r'android.permission.POST_NOTIFICATIONS: granted=true',
                         shell('dumpsys', 'package', pkg)))
check(granted == (os.getenv('DENY') != '1'), 'notification grant')
pid = shell('pidof', pkg)
check(pid.isdigit(), 'no unique process')


def record(tag, values):
    print('MQA030', int(granted), tag, json.dumps(values, separators=(',', ':')), flush=True)


def probe(k='state'):
    r = shell('am', 'instrument', '-w', '-r', '-e', 'media', k,
              'local.test.vbfun.tree/.Probe', timeout=45)
    m = re.search(r'probe=([0-9,-]+)', r)
    check(m, 'missing probe result')
    return list(map(int, m[1].split(',')))


def key(k):
    shell('input', 'keyevent', 'KEYCODE_' + k)


def asleep():
    return bool(re.search(r'\bmWakefulness\s*=\s*Asleep\b', shell('dumpsys', 'power')))


def trace(since):
    # Filter on the device by PID and tag. Export only numbers after the guest's down event.
    rows = shell('logcat', '-d', '-b', 'main', '-v', 'raw', '--pid=' + pid, '-s', 'VBSeekQA:D')
    requests, positions = [], []
    for kind, stamp, ms in re.findall(r'(?m)^([QP]),(\d+),(-?\d+)\s*$', rows):
        if int(stamp) < since:
            continue
        if kind == 'Q':
            requests.append(int(ms))
            positions.clear()
        elif requests:
            positions.append(int(ms))
    return requests, positions


def paused():
    for _ in range(5):
        s = probe()
        if s[0] == 2 and s[1] == 180000 and s[4] & 256 and s[6] == 1:
            return s
        record('pause-state', s)
        time.sleep(.65)
    raise RuntimeError('not paused on seekable test clip')


def gesture(label, kind, old):
    # UI bounds include the thumb and padding. The percentage is an input coordinate only.
    goal = 70 if old[2] < 90000 else 25
    for attempt in range(3):
        if label == 'lock':
            if asleep():
                key('WAKEUP')
                time.sleep(1.45)
            key('WAKEUP')
        touch = probe(f'gesture-{label}-{kind}-{old[2]}-{goal}')
        record(label + '-' + kind + '-touch', [attempt, *touch])
        if len(touch) != 8:
            time.sleep(.9)
            continue
        time.sleep(.85)
        settled = paused()
        time.sleep(1.15)
        held = paused()
        qs, ps = trace(touch[1])
        # A slow emulator may report a request before the player is ready.
        for tick in range(4):
            if not qs or ps: break
            time.sleep(1)
            held = paused()
            qs, ps = trace(touch[1])
        request = qs[-1] if qs else -1
        player = ps[-1] if ps else -1
        moved = (request - old[2]) * (goal * 1800 - old[2]) > 0 and abs(request - old[2]) > 14000
        # At 20 fps the allowance is two frames. Never compare against raw width * percentage.
        ok = bool(touch[0] and moved and ps and abs(request - player) <= 100
                  and abs(player - held[2]) <= 100 and held[2] == settled[2])
        record(label + '-' + kind, dict(before=old[2], nominal=goal * 1800, count=len(qs),
               preview=touch[7], request=request, player=player, session=settled[2], held=held[2],
               inputDelta=request-goal*1800 if qs else None,
               playerDelta=player-request if ps else None, ok=int(ok)))
        # Retry an unhandled touch only. A delivered command with a wrong landing is a failure.
        if qs or held[2] != old[2]:
            return ok, held
        old = held
    return False, old


def attempt(label):
    key('MEDIA_PAUSE')
    time.sleep(.8)
    old = paused()
    record(label + '-paused', old)
    if label == 'lock':
        key('WAKEUP')
        time.sleep(1.6)
    else:
        shell('cmd', 'statusbar', 'expand-notifications' if label == 'notify' else 'expand-settings')
        time.sleep(2.2)
    for _ in range(3):
        card = probe('ui-' + label)
        if len(card) == 8 and card[-1]:
            break
        time.sleep(.85)
    record(label + '-card', card)
    if len(card) != 8 or not card[-1]:
        return None
    first, now = gesture(label, 'drag', old)
    drag, now = gesture(label, 'drag', now)
    tap, now = gesture(label, 'tap', now)
    key('MEDIA_PLAY')
    time.sleep(2)
    after = probe()
    resume = after[0] == 3 and 1000 < after[3] - now[2] < 18000
    record(label + '-resume', [now[2], after[0], after[3], int(resume)])
    return first and tap and drag and resume


def main():
    shell('input', 'tap', *point)
    check(p['wait_until'](lambda: p['focused']('VideoActivity'), 22), 'missing page')
    for _ in range(12):
        state = probe()
        if state[0] == 3 and state[1] == 180000 and state[4] & 256 and state[6] == 1:
            break
        time.sleep(1.25)
    else:
        record('unavailable', state)
        raise RuntimeError('missing test session')
    record('start', state)
    time.sleep(2)
    key('SLEEP')
    check(p['wait_until'](asleep, 10), 'screen still on')
    time.sleep(2)
    lock = attempt('lock')
    key('WAKEUP')
    key('MENU')
    time.sleep(1.6)
    shade = attempt('notify')
    if shade is None:
        shell('cmd', 'statusbar', 'collapse')
        time.sleep(1)
        shade = attempt('expanded')
    shell('cmd', 'statusbar', 'collapse')
    check(lock and shade, 'timeline')
    key('SLEEP')
    check(p['wait_until'](asleep, 10), 'stress: screen still on')
    for cycle in range(3):
        key('MEDIA_PAUSE')
        time.sleep(.8)
        anchor = paused()
        key('MEDIA_PAUSE')
        time.sleep(1.2)
        held = paused()
        record('pause-hold', [cycle, anchor[0], anchor[2], held[0], held[2], int(asleep())])
        check(abs(held[2]-anchor[2]) <= 250 and asleep(), 'pause was not retained')
        key('MEDIA_PLAY')
        time.sleep(2)
        state = probe()
        record('pause-replay', [cycle, state[0], state[3], int(asleep())])
        check(state[0] == 3 and state[3] > held[2] + 500, 'explicit play')
    key('WAKEUP')
    key('MENU')
    ui['health']()
    record('scrub-result', [int(bool(lock)), int(bool(shade))])


shell('setprop', 'log.tag.VBSeekQA', 'VERBOSE')
try:
    check(shell('getprop', 'log.tag.VBSeekQA') == 'VERBOSE', 'trace disabled')
    main()
finally:
    shell('setprop', 'log.tag.VBSeekQA', 'SILENT')
