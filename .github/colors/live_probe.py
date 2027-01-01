"""Make a test-only cold launch into an offline live room without exporting activities."""
from pathlib import Path
s=Path('tools/check-download-notifications.sh')
code=s.read_text()
assert code.count('com.aritxonly.bdfun.CacheActivity')==1
start=code.index('public class OpenCache')
prefix,reader=code[:start],code[start:]
reader=reader.replace('public class OpenCache extends Instrumentation {','public class OpenCache extends Instrumentation { boolean library;')
reader=reader.replace('super.onCreate(args);start();}', 'super.onCreate(args);library=args!=null&&"library".equals(args.getString("destination"));start();}')
reader=reader.replace('"com.aritxonly.bdfun.CacheActivity"','library?"com.aritxonly.bdfun.LibraryActivity":"com.aritxonly.bdfun.LiveRoomActivity"')
s.write_text(prefix+reader.replace('.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK', '.putExtra("room_id",1L).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK').replace('480000','55000'))
