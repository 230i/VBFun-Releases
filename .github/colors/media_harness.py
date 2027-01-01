"""Only alter the throwaway test probe. No app permissions or application code are changed."""
from pathlib import Path
import os
assert os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("VBFUN_DISPOSABLE_TEST")=="yes"
p=Path('tools/vbfun027-verify.py')
s=p.read_text()
s=s.replace(' public void onCreate(Bundle b){super.onCreate(b);start();}',Path('.github/colors/MediaProbe.inc').read_text())
s=s.replace('   a.setServiceInfo(s);','''   s.flags|=AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;
   a.setServiceInfo(s);
   if(request!=null){ SystemClock.sleep(350);media(a,out);finish(Activity.RESULT_OK,out);return;}''')
assert s.count('void media(')==1 and s.count('media(a,out)')==1
p.write_text(s)
p=Path('tools/emu27_play.py')
s=p.read_text().replace("shell('pm', 'grant', PKG, 'android.permission.POST_NOTIFICATIONS')","shell('pm', 'revoke' if os.getenv('DENY')=='1' else 'grant', PKG, 'android.permission.POST_NOTIFICATIONS')")
assert s.count("'revoke'")==1
s=s.replace('background_play=True, background_pip=True', "background_play=not bool(os.getenv('NOBG')), background_pip=True")
assert "background_play=not bool(" in s
s=s.replace("cover='', coverPath=''", "cover='file:///data/user/0/'+PKG+'/files/unique.png', coverPath=home+'/files/unique.png'")
p.write_text(s)
