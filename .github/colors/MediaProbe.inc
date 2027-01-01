 String request;
 public void onCreate(Bundle b){super.onCreate(b);request=b==null?null:b.getString("media");start();}
 void media(UiAutomation auto,Bundle out)throws Exception{
   if(request.startsWith("ui")){
     int bars=0,titles=0,wide=0,buttons=0;
     String range="";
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
              r.width()>260 && r.centerY()>300 && (!request.equals("ui-expanded") || r.centerY()>700);
          if((timeline||compose)&&r.width()>wide){
            wide=r.width();
            range=r.left+","+r.centerY()+","+r.right+","+(ri==null?0:(long)ri.getMax())+","+(n.isEnabled()?1:0);
          }
        }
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
