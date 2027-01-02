#!/usr/bin/env python3
"""From VBFun root, after prepare-playback on a fresh disposable API 35–37 phone:
VBFUN_DISPOSABLE_TEST=yes python3 -u /path/to/device.py

Requires platform tools, Android SDK + JDK, emulator console and ffmpeg/libx264.
No real media, account, network, uploaded images, hierarchy, dumps or raw logs.
"""
import contextlib
import io
import os
from pathlib import Path
import re
import runpy
import sys
import time
import xml.etree.ElementTree as ET

PKG = 'com.vbfun.android.next.debug'
VIDEO = PKG + '/com.aritxonly.bdfun.VideoActivity'
TOOLS = Path('tools')
failures = []


class ProbeError(Exception):
    pass


def require(ok, code):
    if not ok:
        raise ProbeError(code)


def report(name, outcome, **fields):
    # Callers pass only fixed codes, booleans and numeric measurements.
    print('QA036', name, outcome, *(f'{k}={v}' for k, v in fields.items()), flush=True)


def verify(name, probe):
    try:
        data = probe()
        p['check_crash']()
        report(name, 'PASS', **data)
    except Exception as exc:
        failures.append(name)
        report(name, 'FAIL', reason=str(exc) if isinstance(exc, ProbeError) else type(exc).__name__)


class SeedOptions:
    # Configure the synthetic fixture *before* the stock seed's exclusive first
    # write. No replacement of a fixture, existing preferences or media files.
    Element = staticmethod(ET.Element)
    SubElement = staticmethod(ET.SubElement)

    @staticmethod
    def tostring(tree):
        background = tree.find("boolean[@name='background_pip']")
        if background is not None:
            background.set('value', 'false')
            ET.SubElement(tree, 'boolean', name='show_disc_after_video', value='true')
            ET.SubElement(tree, 'int', name='exit_video_control', value='1')
        return ET.tostring(tree)


def setup():
    global p, shell, wait, focused, state, asleep, width, height
    require(os.getenv('VBFUN_DISPOSABLE_TEST') == 'yes', 'disposable_only')
    require(bool(os.getenv('ANDROID_HOME')), 'missing_sdk')
    require(not os.getenv('VBFUN_SCROLL_SAMPLE'), 'single_sample_only')
    # Keep the harness's progress and any device diagnostics out of CI output.
    os.environ.pop('GITHUB_STEP_SUMMARY', None)
    controls = runpy.run_path(str(TOOLS / 'emu27_controls.py'))
    p = controls['test']
    require(p['PKG'] == PKG, 'unexpected_package')
    shell, wait, focused = p['shell'], p['wait_until'], p['focused']
    state, asleep = controls['state'], controls['asleep']
    with contextlib.redirect_stdout(io.StringIO()):
        p['prepare']()
        require(re.search(r'local\.test\.vbfun\.cache/(?:local\.test\.vbfun\.cache)?\.OpenCache\b',
                          shell('pm', 'list', 'instrumentation')),
                'missing_prepare_playback')
        width, height = map(int, re.findall(r'(\d+)x(\d+)', shell('wm', 'size'))[-1])
        require(height > width, 'portrait_phone_required')
        p['ET'] = SeedOptions
        try:
            p['seed']()
        finally:
            p['ET'] = ET
        p['start_playback']()
        p['motion']()
    require(focused('VideoActivity') and wait(lambda: state() == 3, 15), 'no_active_session')
    report('offline', 'PASS', api=int(shell('getprop', 'ro.build.version.sdk')), w=width, h=height)


def key(name):
    shell('input', 'keyevent', 'KEYCODE_' + name)


def wake():
    key('WAKEUP')
    shell('wm', 'dismiss-keyguard')
    key('MENU')


def pause_lock_play():
    key('MEDIA_PAUSE')
    require(wait(lambda: state() == 2, 12), 'pause_not_observed')
    key('HOME')
    require(wait(lambda: not focused('VideoActivity'), 10), 'home_failed')
    time.sleep(2)
    require(state() == 2 and not p['pinned'](), 'paused_session_lost_or_pinned')
    try:
        key('SLEEP')
        require(wait(asleep, 10), 'not_asleep')
        time.sleep(2)
        require(asleep() and state() == 2, 'paused_session_lost_before_key')
        start = time.monotonic()
        key('MEDIA_PLAY')
        require(wait(lambda: state() == 3, 12) and asleep(), 'play_failed_while_asleep')
        latency = round((time.monotonic() - start) * 1000)
        time.sleep(1.5)
        require(asleep() and state() == 3, 'play_not_sustained')
    finally:
        wake()
    return dict(before=2, after=3, asleep=1, key_ms=latency)


def return_to_main():
    if not focused('VideoActivity'):
        p['launch']()
    require(wait(lambda: focused('VideoActivity') and not p['pinned'](), 20), 'no_video_after_wake')
    if state() == 2:
        key('MEDIA_PLAY')
    with contextlib.redirect_stdout(io.StringIO()):
        p['motion']()
    key('BACK')
    require(wait(lambda: focused('CacheActivity'), 18), 'no_cache_after_back')
    time.sleep(1.5)
    # Normal settings navigation can leave two nested pages over the home tab.
    for _ in range(5):
        if focused('MainActivity'):
            break
        if any(focused(name) for name in ('CacheActivity', 'SettingsActivity')):
            key('BACK')
        else:
            p['launch']()
        time.sleep(1.7)
    require(wait(lambda: focused('MainActivity'), 15), 'no_main_after_back')
    require(not p['pinned']() and wait(lambda: state() == 3, 15), 'disc_not_playing')
    return dict(active=1, pinned=0)


def pip_rect():
    # Associate the frame with VideoActivity itself. Never use the full display,
    # Launcher window, SystemUI menu or an unrelated task as the denominator.
    windows = shell('dumpsys', 'window', 'windows')
    blocks = re.split(r'(?m)^\s*Window #\d+\s+', windows)[1:]
    for block in blocks:
        if VIDEO not in block.splitlines()[0]:
            continue
        for m in re.finditer(r'\b(?:mFrame|frame)=\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]', block):
            left, top, right, bottom = map(int, m.groups())
            if 0 <= left < right <= width and 0 <= top < bottom <= height and right-left < .82*width:
                return left, top, right, bottom
    tasks = shell('dumpsys', 'activity', 'activities')
    for block in re.split(r'(?m)^\s*\* (?:RootTask|Task)\{', tasks)[1:]:
        if VIDEO not in block or not re.search(r'(?i)(?:mode|windowingmode)=pinned\b', block):
            continue
        for m in re.finditer(r'\bmBounds=Rect\((-?\d+),\s*(-?\d+) - (-?\d+),\s*(-?\d+)\)', block):
            left, top, right, bottom = map(int, m.groups())
            if 0 <= left < right <= width and 0 <= top < bottom <= height and right-left < .82*width:
                return left, top, right, bottom
    return None


def disc_pip():
    require(focused('MainActivity') and not p['pinned'](), 'not_main_before_home')
    key('HOME')
    require(wait(p['pinned'], 24), 'disc_pip_missing')
    time.sleep(2)
    with contextlib.redirect_stdout(io.StringIO()):
        x, y, w, h, _ = p['motion'](small=True)
    bounds = pip_rect()
    require(bounds is not None and p['pinned'](), 'missing_video_window_geometry')
    l, t, r, b = bounds
    scale = width / p['WIDTH']
    fill_x, fill_y = w * scale / (r-l), h * scale / (b-t)
    dx, dy = abs(x*scale - (l+r)/2) / (r-l), abs(y*scale - (t+b)/2) / (b-t)
    report('disc_bounds', 'SAMPLE', window_w=r-l, window_h=b-t, video_w=round(w*scale),
           video_h=round(h*scale), fill_x=round(fill_x, 3), fill_y=round(fill_y, 3),
           dx=round(dx, 3), dy=round(dy, 3))
    # Downsampling and rounded PiP corners can trim a few pixels of color bars.
    require(.90 <= fill_x <= 1.07 and .87 <= fill_y <= 1.10 and max(dx, dy) < .08,
            'video_does_not_fill_window')
    require(abs((r-l)/(b-t) - 16/9) < .09, 'window_aspect')
    return dict(pinned=1, motion=1)


def query(action, token):
    shell('am', 'start', '-W', '-a', action, '-c', 'android.intent.category.DEFAULT',
          '--es', 'query', token, '-p', PKG, timeout=40)
    require(wait(lambda: focused('MainActivity'), 18), 'search_not_in_main')
    def visible():
        with contextlib.redirect_stdout(io.StringIO()):
            tree = p['nodes'](PKG, retry=True)
        return any(token in n.get(k, '') for n in tree for k in ('text', 'content-desc'))
    require(wait(visible, 24), 'query_not_rendered')
    require(focused('MainActivity'), 'unexpected_playback')
    return dict(query_visible=1, main_focused=1)


def landscape():
    require(focused('MainActivity'), 'main_not_focused')
    old_mode = shell('settings', 'get', 'system', 'accelerometer_rotation')
    old_rotation = shell('settings', 'get', 'system', 'user_rotation')
    if old_rotation == 'null':
        old_rotation = '0'
    require(old_mode in {'0', '1', 'null'} and old_rotation in {'0', '1', '2', '3'}, 'rotation_unknown')
    def sample():
        # Unlike wm size (natural orientation), the console frame is rotated.
        raw = p['frame']()
        return len(raw) // (3 * p['WIDTH'])
    try:
        shell('wm', 'user-rotation', 'lock', '1')
        require(wait(lambda: sample() < p['WIDTH'], 18), 'landscape_not_reached')
        time.sleep(2)
        require(focused('MainActivity'), 'landscape_lost_focus')
        with contextlib.redirect_stdout(io.StringIO()):
            nodes = p['nodes'](PKG, retry=True)
        # Confirm content extends past the phone's portrait width.
        x2 = [int(re.findall(r'-?\d+', n['bounds'])[2]) for n in nodes
              if n.get('bounds') and (n.get('text') or n.get('content-desc'))]
        require(max(x2, default=0) > width, 'no_wide_content')
        return dict(scaled_w=p['WIDTH'], scaled_h=sample(), rightmost=max(x2))
    finally:
        shell('wm', 'user-rotation', 'lock', old_rotation)
        if old_mode != '0':
            shell('wm', 'user-rotation', 'free')


def main():
    setup()
    verify('paused_home_sleep_play', pause_lock_play)
    verify('source_to_main_disc', return_to_main)
    verify('main_disc_pip', disc_pip)
    verify('assistant_search', lambda: query('android.intent.action.SEARCH', 'qa36search'))
    verify('assistant_play_from_search',
           lambda: query('android.media.action.MEDIA_PLAY_FROM_SEARCH', 'qa36media'))
    verify('main_landscape', landscape)
    report('summary', 'FAIL' if failures else 'PASS', failed=len(failures))
    return int(bool(failures))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        report('setup', 'FAIL', reason=str(exc) if isinstance(exc, ProbeError) else type(exc).__name__)
        sys.exit(1)
