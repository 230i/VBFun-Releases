 String request;
 public void onCreate(Bundle b){super.onCreate(b);request=b==null?null:b.getString("media");start();}
 void media(UiAutomation auto,Bundle out)throws Exception{
   if(request.startsWith("ui")||request.startsWith("gesture-")){
     boolean gesture=request.startsWith("gesture-");
     int bars=0,titles=0,wide=0,buttons=0;
     String range=""; Rect track=null; AccessibilityNodeInfo slider=null;
     for(AccessibilityWindowInfo win:auto.getWindows()){
        AccessibilityNodeInfo root=win.getRoot();
        if(root==null||!"com.android.systemui".contentEquals(String.valueOf(root.getPackageName())))continue;
        JSONArray rows=new JSONArray(); visit(root,rows,0);
        boolean own=false;
        for(int i=0;i<rows.length();i++){
          String names=rows.getJSONObject(i).optString("text")+" "+rows.getJSONObject(i).optString("content-desc");
          if(names.contains("Test cover 00")||names.contains("VBFun offline test")||names.contains("VBFun"))own=true;
        }
        if(!own)continue;
        titles++;
        java.util.ArrayList<AccessibilityNodeInfo> q=new java.util.ArrayList<>();
        q.add(root);
        for(int i=0;i<q.size()&&i<700;i++){
          AccessibilityNodeInfo n=q.get(i);
          if(n==null)continue;
          for(int j=0;j<n.getChildCount();j++)q.add(n.getChild(j));
          if(!n.isVisibleToUser())continue;
          String id=String.valueOf(n.getViewIdResourceName()).toLowerCase(java.util.Locale.ROOT);
          if(id.contains("action")||id.contains("media_play"))buttons++;
          if(!"android.widget.SeekBar".contentEquals(String.valueOf(n.getClassName()))&&!id.contains("seekbar"))continue;
          bars++;
          if(id.contains("brightness")||id.contains("volume"))continue;
          Rect r=new Rect();n.getBoundsInScreen(r);
          AccessibilityNodeInfo.RangeInfo ri=n.getRangeInfo();
          boolean timeline=id.contains("seekbar")||id.contains("media")||(ri!=null&&ri.getMax()>150000);
          // Newer SystemUI uses a Compose slider without a stable resource ID.
          boolean compose="android.widget.SeekBar".contentEquals(String.valueOf(n.getClassName())) &&
              r.width()>260 && r.centerY()>300 && (!request.contains("expanded") || r.centerY()>700);
          if((timeline||compose)&&r.width()>wide){
            if(gesture && (!n.isEnabled() || ri==null || (ri.getMax()!=1f && Math.abs(ri.getMax()-180000f)>1000f)))continue;
            track=r; slider=n;
            wide=r.width();
            range=r.left+","+r.centerY()+","+r.right+","+(ri==null?0:(long)ri.getMax())+","+(n.isEnabled()?1:0);
          }
        }
     }
     if(gesture){
       gesture(auto,out,track,slider);
       return;
     }
     out.putString("probe",titles+","+bars+","+buttons+(range.isEmpty()?"":","+range));
     return;
   }
   auto.adoptShellPermissionIdentity("android.permission.MEDIA_CONTENT_CONTROL");
   try{
     android.media.session.MediaSessionManager mgr=getContext().getSystemService(android.media.session.MediaSessionManager.class);
     int sessions=0;
     for(android.media.session.MediaController c:mgr.getActiveSessions(null)){
       if(!"PKG_NAME".equals(c.getPackageName()))continue;
       sessions++;
       android.media.session.PlaybackState ps=c.getPlaybackState();
       android.media.MediaMetadata m=c.getMetadata();
       if(ps==null||m==null)continue;
       long duration=m.getLong(android.media.MediaMetadata.METADATA_KEY_DURATION);
       boolean art=m.getBitmap(android.media.MediaMetadata.METADATA_KEY_ALBUM_ART)!=null||m.getBitmap(android.media.MediaMetadata.METADATA_KEY_ART)!=null||m.getBitmap(android.media.MediaMetadata.METADATA_KEY_DISPLAY_ICON)!=null;
       long now=ps.getPosition();
       if(ps.getState()==3&&ps.getLastPositionUpdateTime()>0)now+=(long)((SystemClock.elapsedRealtime()-ps.getLastPositionUpdateTime())*ps.getPlaybackSpeed());
       out.putString("probe",ps.getState()+","+duration+","+ps.getPosition()+","+now+","+ps.getActions()+","+(art?1:0)+","+sessions);
       if(request.equals("seek")){ c.getTransportControls().seekTo(66000);SystemClock.sleep(2200); }
     }
     if(sessions==0)out.putString("probe","0,0,0,0,0,0,0");
   }finally{auto.dropShellPermissionIdentity();}
 }

 // Inject touchscreen events only over the visible synthetic player in SystemUI.
 // Keep the final location steady before lifting, even if a slow VM batches MOVE events.
 void gesture(UiAutomation auto,Bundle out,Rect track,AccessibilityNodeInfo slider) {
   String[] args=request.split("-");
   boolean lock="lock".equals(args[1]), tap="tap".equals(args[2]);
   KeyguardManager kg=getContext().getSystemService(KeyguardManager.class);
   PowerManager pm=getContext().getSystemService(PowerManager.class);
   out.putString("probe","0");
   if(track==null || track.left<0 || track.right>720 || track.width()<260 ||
      track.centerY()<270 || track.centerY()>1560 || !pm.isInteractive() || kg.isKeyguardLocked()!=lock)return;
   int from=Integer.parseInt(args[3]),goal=Integer.parseInt(args[4]);
   if(from<0 || from>180000 || goal<10 || goal>90)return;
   int inset=Math.round(getContext().getResources().getDisplayMetrics().density*(Build.VERSION.SDK_INT>=37?8:16));
   int start=track.left+inset+Math.round((track.width()-2*inset)*from/180000f);
   int end=track.left+Math.round(track.width()*goal/100f),y=track.centerY();
   if(tap)start=end;
   long stamp=SystemClock.elapsedRealtime(),down=SystemClock.uptimeMillis();
   boolean ok=touch(auto,down,android.view.MotionEvent.ACTION_DOWN,start,y);
   if(!tap){
     for(int i=1;i<=32;i++){
       SystemClock.sleep(25);
       ok&=touch(auto,down,android.view.MotionEvent.ACTION_MOVE,start+(end-start)*i/32f,y);
     }
     SystemClock.sleep(200);
     ok&=touch(auto,down,android.view.MotionEvent.ACTION_MOVE,end,y);
   }
   // Probe SystemUI's accessible thumb value before lift, independently of the touch fraction.
   SystemClock.sleep(65);
   int preview=-1;
   if(!tap && slider!=null && slider.refresh()){
     AccessibilityNodeInfo.RangeInfo ri=slider.getRangeInfo();
     if(ri!=null && ri.getMax()>ri.getMin()){
       preview=Math.round((ri.getCurrent()-ri.getMin())/(ri.getMax()-ri.getMin())*180000f);
     }
   }
   ok&=touch(auto,down,android.view.MotionEvent.ACTION_UP,end,y);
   ok&=pm.isInteractive() && kg.isKeyguardLocked()==lock;
   out.putString("probe",(ok?1:0)+","+stamp+","+track.left+","+track.right+","+y+","+start+","+end+","+preview);
 }
 boolean touch(UiAutomation auto,long down,int action,float x,float y){
   android.view.MotionEvent e=android.view.MotionEvent.obtain(down,SystemClock.uptimeMillis(),action,x,y,0);
   e.setSource(android.view.InputDevice.SOURCE_TOUCHSCREEN);
   try{return auto.injectInputEvent(e,true);} finally{e.recycle();}
 }
