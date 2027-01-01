"""Make a test-only cold launch into an offline live room without exporting activities."""
from pathlib import Path
s=Path('tools/check-download-notifications.sh')
code=s.read_text()
assert code.count('com.aritxonly.bdfun.CacheActivity')==1
s.write_text(code.replace('com.aritxonly.bdfun.CacheActivity','com.aritxonly.bdfun.LiveRoomActivity').replace('.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK', '.putExtra("room_id",1L).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK').replace('480000','55000'))
