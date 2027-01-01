"""Offline only. Assert focused destination, back count, source and no stale overlay on interrupted launches."""
import os,time,re
from guest import ui,p,pkg,shell,point,first,check
assert os.getenv("VBFUN_DISPOSABLE_TEST")=="yes" and os.getenv('GITHUB_ACTIONS')=='true'
wait=p["wait_until"]
def focused(name):
    return p["focused"](name+'Activity')
def find(label):
    for n in ui["focused_tree"]():
        if any(label in n.get(k,'') for k in ('text','content-desc')):
            return p["midpoint"](n)
def open_player():
    shell("input","tap",*point)
    check(wait(lambda:focused("Video"),28),"video focus")
def leave(key):
    shell('input','keyevent','BACK')
    check(wait(lambda:focused("Main"),25),"expected single back "+key)
    time.sleep(2.8)
    here=first()
    check(here and max(abs(x-y) for x,y in zip(point,here))<=4,'source card moved '+key)
    p['check_crash']()
    print('EDGE032',key,'single_back=ok source=ok',flush=True)
if os.environ.get('ORIENTATION')=='portrait':
    open_player()
    check(wait(lambda:find('详情页'),36),'portrait details action absent')
    leave("portrait")
else:
    open_player()
    leave('early-back')
    open_player()
    for label in ('评论','简介'):
        check(wait(lambda:find(label),25),'missing tab '+label)
        target=find(label)
        check(target is not None,'lost tab')
        shell("input","tap",*target)
        time.sleep(2.1)
        check(focused('Video'),'tab left video')
        p['check_crash']()
    print('EDGE032 tabs tapped_and_video_focused',flush=True)
    leave("after-tabs")
