"""Only a freshly installed offline debug package on a disposable AVD. Emit numbers only."""
import os,runpy,time,xml.etree.ElementTree as ET
from pathlib import Path
assert os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('VBFUN_DISPOSABLE_TEST')=='yes'
enabled=int(os.environ['LONG_TERM'])
assert enabled in (0,1)
fixture=Path('tools/emu27_play.py')
source=fixture.read_text()
assert 'background_play=True, background_pip=True' in source and '    rows=[row]' in source
# Both entries point at the same local synthetic clip. Their IDs and item keys differ.
source=source.replace('background_play=True, background_pip=True',
                      'background_play=bool(int(os.environ["LONG_TERM"])), background_pip=False')
source=source.replace('    rows=[row]', '''    rows=[row,dict(row, id="BV17x411w001_2502_80", bvid="BV17x411w001",
        aid=AID+1,cid=2502,title="Second offline video")]''')
# Only the test harness is edited; never change APK code or the production data path.
original=fixture.read_text()
fixture.write_text(source)
try:
    from guest import ui,p,point,pkg,shell,check
    ctrl=runpy.run_path('tools/emu27_controls.py')
finally:
    fixture.write_text(original)
assert pkg=='com.vbfun.android.next.debug'
assert shell('getprop','ro.boot.qemu')=='1' or shell('getprop','ro.kernel.qemu')=='1'
wait,focus,state,asleep=p['wait_until'],p['focused'],ctrl['state'],ctrl['asleep']
def button(label):
    for node in ui['focused_tree']():
        if label in (node.get('text','')+node.get('content-desc','')):
            return p['midpoint'](node)
def tap(pt):
    shell('input','tap',*pt)
def key(code):
    shell('input','keyevent','KEYCODE_'+code)
def pref(tag):
    root=ET.fromstring(shell('run-as',pkg,'cat','shared_prefs/settings.xml'))
    item=root.find("./boolean[@name='background_play']")
    check(item is not None,'fixture pref missing')
    actual=int(item.get('value')=='true')
    print('LISTEN040',enabled,tag,actual,flush=True)
    check(enabled==actual,'persistent setting changed')
def start(pt):
    tap(pt)
    check(wait(lambda:focus('VideoActivity') and state()==3,32),'video did not start')
    time.sleep(1.8)
def sleep_test(label,expect):
    key('SLEEP')
    check(wait(asleep,10),'screen still on')
    time.sleep(3.5)
    actual=state()
    print('LISTEN040',enabled,label,actual,flush=True)
    check(actual==expect,'wrong screen-off state')
    key('WAKEUP');key('MENU')
    check(wait(lambda:focus('VideoActivity'),16),'video not visible')
    time.sleep(1.5)
pref('start')
start(point)
for i in range(3):
    pip=button('小窗播放')
    if pip:break
    tap((350,208));time.sleep(.6)
check(pip is not None,'no inline controls')
# The headphone is the preceding 34dp slot, with a 6dp gap at 280dpi.
tap((pip[0]-70,pip[1]))
check(wait(lambda:button('退出听视频') is not None,15),'headphone did not enter listening')
pref('listening')
sleep_test('listenAsleep',3)
exit_pt=button('退出听视频')
check(exit_pt is not None,'listen state lost on lock')
tap(exit_pt)
check(wait(lambda:button('退出听视频') is None,12),'did not leave listening')
pref('afterExit')
key('BACK')
check(wait(lambda:focus('MainActivity'),20),'home not shown')
time.sleep(2)
second=button('Test cover 01')
check(second is not None,'second offline card missing')
start(second)
check(button('退出听视频') is None,'audio mode leaked')
pref('next')
sleep_test('nextAsleep',3 if enabled else 2)
pref('end')
ui['health']()
print('LISTEN040',enabled,'pass',1,flush=True)
