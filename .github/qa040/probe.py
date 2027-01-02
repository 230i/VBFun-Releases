from pathlib import Path
import sys
script=Path('tools/check-download-notifications.sh')
s=script.read_text()
source=Path(sys.argv[1]).read_text()
assert '.NotifyCheck' in s and 'NotifyCheck.java OpenCache.java' in s
s=s.replace('</manifest>', ' <instrumentation android:name=".RangeCheck" android:targetPackage="com.vbfun.android.next.debug"/>\n</manifest>')
s=s.replace('mkdir classes dex',"cat > RangeCheck.java <<'JAVA'\n"+source+"\nJAVA\nmkdir classes dex")
s=s.replace('NotifyCheck.java OpenCache.java','NotifyCheck.java OpenCache.java RangeCheck.java')
script.write_text(s)
