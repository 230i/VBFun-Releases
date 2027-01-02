#!/usr/bin/env python3
"""After qa035-style taps install, on a fresh isolated phone AVD only. No exported dumps or frames."""
import io
import os
import re
import subprocess
import sys
import time
from PIL import Image

PKG = 'com.vbfun.android.next.debug'
ACT = PKG + '/com.aritxonly.bdfun.TapFixtureActivity'


class Failure(Exception):
    pass


def check(ok, code):
    if not ok:
        raise Failure(code)


def adb(*args):
    return subprocess.run(['adb', *map(str, args)], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, timeout=35, check=True).stdout


def shell(*args):
    return adb('shell', *args).decode('utf-8', 'replace').strip()


def guard():
    check(os.getenv('VBFUN_DISPOSABLE_TEST') == 'yes', 'disposable_only')
    api = shell('getprop', 'ro.build.version.sdk')
    check(api in ('35', '36', '37') and os.getenv('API', api) == api, 'invalid_api')
    check(any(shell('getprop', p) == '1' for p in ('ro.boot.qemu', 'ro.kernel.qemu')), 'not_avd')
    check(shell('getprop', 'ro.hardware') in ('goldfish', 'ranchu'), 'not_emulator')
    check('versionName=0.36-debug' in shell('dumpsys', 'package', PKG).split(), 'wrong_debug_apk')
    check(shell('settings', 'get', 'global', 'airplane_mode_on') == '1', 'not_airplane')
    check(shell('settings', 'get', 'global', 'wifi_on') in ('0', '3'), 'wifi_enabled')
    net = re.search(r'Active default network:\s*(\S+)', shell('dumpsys', 'connectivity'), re.I)
    check(net[1].lower() in ('none', 'null', '0') if net else
          not re.search(r'^default\s', shell('ip', 'route', 'show', 'table', 'all'), re.M), 'network_active')
    return api


def snapshot():
    for target in (ACT, 'top'):
        s = shell('dumpsys', 'activity', target)
        density = re.search(r'QA31 density ([0-9.]+)', s)
        events = re.search(r'QA31 events[ \t]*([a-z0-9,-]*)', s)
        regions = {k: tuple(map(int, (x, y, w, h))) for k, x, y, w, h in
                   re.findall(r'QA31 region (\w+) (\d+) (\d+) (\d+) (\d+)', s)}
        if density and events and regions:
            return float(density[1]), regions, events[1].split(',') if events[1] else []
    return None


def launch(mode, key):
    shell('am', 'force-stop', PKG)
    result = shell('am', 'start', '-W', '-n', ACT, '--ez', 'disposable', 'true', '--es', 'probe', mode)
    check('Status: ok' in result, 'launch_failed')
    for _ in range(26):
        info = snapshot()
        if info and key in info[1]:
            time.sleep(0.85)
            if info == snapshot() and not info[2]:
                return info[0], info[1]
        time.sleep(.35)
    raise Failure('layout_missing')


def crop(rect):
    x, y, w, h = rect
    screen = Image.open(io.BytesIO(adb('exec-out', 'screencap', '-p'))).convert('RGB')
    check(0 <= x < x + w <= screen.width and 0 <= y < y + h <= screen.height, 'offscreen')
    return screen.crop((x, y, x+w, y+h))


def tap(x, y):
    shell('input', 'tap', round(x), round(y))
    time.sleep(.85)
    info = snapshot()
    check(info, 'fixture_lost')
    return info[1:]


def long_text():
    d, regions = launch('long', 'long')
    x, y, w, h = regions['long']
    point = (x + 96*d, y + 76*d)
    before = crop(regions['long']).convert('L')
    check(before.getextrema()[1] - before.getextrema()[0] > 65, 'empty_comment')
    after, events = tap(*point)
    height = after['long'][3]
    print('EXTRA036 long geometry', h, height, 'reply_count', events.count('long-reply'), flush=True)
    check(events == ['down'] and height > h + 65*d, 'first_tap_not_expansion')
    second, events = tap(*point)
    check(second['long'][3] == height and events == ['down', 'down', 'long-reply'], 'second_tap_not_reply')


def image_drag():
    d, regions = launch('image', 'target')
    # Uri.fromFile percent-encodes @. Materialize the local @240w variant
    # requested by the production thumbnail loader. Source is our synthetic PNG.
    shell('am','force-stop',PKG)
    for variant in ['qa36@synthetic.png@240w.webp','qa36%40synthetic.png@240w.webp','qa36%40synthetic.png']:
        shell('run-as',PKG,'cp','cache/qa36@synthetic.png','cache/'+variant)
    d, regions = launch('image', 'target')
    time.sleep(2)
    x, y, w, h = regions['image']
    print('EXTRA036 layout',regions['image'],regions['target'],flush=True)
    # The synthetic PNG is the sole turquoise object. Stay in the first 96dp cell.
    frame = crop(regions['image']).crop((int(54*d), 0, int(147*d), h))
    points = [(i % frame.width, i // frame.width) for i, (r, g, b) in enumerate(frame.getdata())
              if r < 58 and 160 < g < 245 and 115 < b < 201]
    print('EXTRA036 pixels',len(points),flush=True)
    if len(points)<=60*60*d*d:
        # Still test event handling independently, using the row geometry.
        px, py = round(x+104*d),round(y+115*d)
        points2=[(i%frame.width,i//frame.width) for i,(r,g,b) in enumerate(frame.getdata()) if g-r>70 and g-b>10]
        print('EXTRA036 chroma',len(points2),flush=True)
    else:
        px = x + int(54*d) + sum(p[0] for p in points)//len(points)
        py = y + sum(p[1] for p in points)//len(points)
    tx, ty, tw, th = regions['target']
    shell('input', 'draganddrop', px, py, tx+tw//2, ty+th//2, 2100)
    time.sleep(.85)
    info = snapshot()
    check(info, 'drag_fixture_lost')
    events = info[2]
    print('EXTRA036 image start', events.count('drag-start'), 'drop', events.count('drop-local'),
          'ended', events.count('drag-ok'), 'row_menu', events.count('image-long'), flush=True)
    check(events == ['down','drag-start','drop-local','drag-ok'],'drag_or_local_drop_failed')
    check(len(points)>60*60*d*d,'local_thumbnail_not_visible')


def command(mode):
    d, regions = launch(mode, 'player')
    rect = regions['player']
    def card():
        mask = crop(rect).convert('L').point(lambda lum: 255 if lum < 165 else 0)
        bounds = mask.getbbox()
        if bounds is None:
            return None
        l, t, r, b = bounds
        return rect[0]+l, rect[1]+t, r-l, b-t
    small = card()
    check(small, 'missing_compact')
    x, y, w, h = small
    check(125 <= w/d <= 210 and 41 <= h/d <= 56, 'bad_compact_size')
    _, events = tap(x+30*d, y+h/2)
    check(events == ['down'], 'compact_submitted')
    expanded = card()
    check(expanded, 'missing_expanded')
    left, top, width, height = expanded
    print('EXTRA036', mode, 'compact_px', w, h, 'expanded_px', width, height, flush=True)
    check(width > w+30*d and height > h+24*d, 'not_expanded')
    # Actual player is fit 16:9 inside the fixture. Require both states to stay in it.
    inset = (rect[3] - rect[2]*9/16) / 2
    for l, t, cw, ch in (small, expanded):
        check(l >= rect[0]+6*d and l+cw <= rect[0]+rect[2]-6*d and
              t >= rect[1]+inset+6*d and t+ch <= rect[1]+rect[3]-inset-6*d, 'overlaps_video_edge')
    expected = 'submit-1' if mode == 'vote' else 'submit-6'
    _, events = tap(left+width/2, top+54*d)
    check(events == ['down', 'down', expected], 'wrong_selection')
    _, events = tap(left+width/2, top+54*d)
    check(events.count(expected) == 1 and events.count('down') == 3, 'duplicate_submit')
    _, events = tap(left+width-16*d, top+16*d)
    check(card() is None and events.count(expected) == 1, 'dismiss_failed')


def run():
    api = guard()
    failures = 0
    try:
        for name, test in [('long', long_text), ('image', image_drag),
                           ('vote', lambda: command('vote')), ('grade', lambda: command('grade'))]:
            try:
                test()
                print('EXTRA036', api, name, 'PASS', flush=True)
            except Exception as exc:
                failures += 1
                print('EXTRA036', api, name, 'FAIL',
                      str(exc) if isinstance(exc, Failure) else type(exc).__name__, flush=True)
    finally:
        shell('am', 'force-stop', PKG)
    print('EXTRA036 summary', api, 'passed', 4-failures, 'failed', failures, flush=True)
    return int(bool(failures))


if __name__ == '__main__':
    try:
        sys.exit(run())
    except Exception as error:
        print('EXTRA036 blocked', str(error) if isinstance(error, Failure) else type(error).__name__)
        sys.exit(1)
