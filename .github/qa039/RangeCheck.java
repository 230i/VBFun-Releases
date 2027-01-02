package local.test.vbfun.cache;
import android.app.*;
import android.content.Context;
import android.net.Uri;
import android.os.Bundle;
import java.io.InputStream;
import java.lang.reflect.*;
import java.util.concurrent.atomic.AtomicLong;

public final class RangeCheck extends Instrumentation {
  private final String prefix="androidx.media3.datasource.";
  private final byte[] bytes=new byte[3*1024*1024];
  private ClassLoader loader;
  private Class<?> data,factory,spec;
  private Object sourceFactory;
  private final AtomicLong fetched=new AtomicLong();
  private Uri uri;
  private Class<?> type(String name)throws Exception{return loader.loadClass(prefix+name);}
  private InputStream open(long pos,long len)throws Exception{
    Class<?> b=type("DataSpec$Builder");
    Object s=b.getConstructor().newInstance();
    b.getMethod("setUri",Uri.class).invoke(s,uri);
    b.getMethod("setPosition",long.class).invoke(s,pos);
    b.getMethod("setLength",long.class).invoke(s,len);
    Object source=factory.getMethod("createDataSource").invoke(sourceFactory);
    return (InputStream)type("DataSourceInputStream").getConstructor(data,spec).newInstance(source,b.getMethod("build").invoke(s));
  }
  private void check(InputStream in,int pos,int count)throws Exception{
    byte[] buf=new byte[16384];
    while(count>0){
      int n=in.read(buf,0,Math.min(count,buf.length));
      if(n<=0)throw new AssertionError("early end");
      for(int i=0;i<n;i++)if(buf[i]!=bytes[pos++])throw new AssertionError("wrong content");
      count-=n;
    }
  }
  public void onCreate(Bundle args){super.onCreate(args); start();}
  public void onStart(){
    Bundle out=new Bundle();
    int stage=0;
    try{
      Context c=getTargetContext();
      if(!"com.vbfun.android.next.debug".equals(c.getPackageName()))throw new AssertionError("wrong app");
      loader=c.getClassLoader();
      data=type("DataSource");factory=type("DataSource$Factory");spec=type("DataSpec");
      uri=Uri.parse("https://offline.invalid/synthetic/"+System.nanoTime());
      for(int i=0;i<bytes.length;i++)bytes[i]=(byte)(17*i+i/1024);
      stage=1;
      Object upstream=Proxy.newProxyInstance(loader,new Class[]{factory},(o,m,a)->{
        if(!m.getName().equals("createDataSource"))return m.invoke(this,a);
        Object mem=type("ByteArrayDataSource").getConstructor(byte[].class).newInstance((Object)bytes);
        return Proxy.newProxyInstance(loader,new Class[]{data},(proxy,fn,args)->{
          Object value=fn.invoke(mem,args);
          if(fn.getName().equals("read") && (int)value>0)fetched.addAndGet((int)value);
          return value;
        });
      });
      Class<?> cache=loader.loadClass("com.aritxonly.bdfun.infra.playback.PlaybackReplayCache");
      sourceFactory=cache.getMethod("wrap",Context.class,factory,loader.loadClass("kotlin.jvm.functions.Function0"))
          .invoke(cache.getField("INSTANCE").get(null),c,upstream,null);
      stage=2;
      long repeat;
      try(InputStream active=open(0,bytes.length)){
        check(active,0,2*1024*1024+32768);
        long before=fetched.get();
        stage=3;
        try(InputStream back=open(524288,131072)){check(back,524288,131072);}
        repeat=fetched.get()-before;
      }
      stage=4;
      long before=fetched.get();
      try(InputStream replay=open(524288,131072)){check(replay,524288,131072);}
      out.putString("range","PASS repeat="+repeat+" closed="+(fetched.get()-before));
      finish(Activity.RESULT_OK,out);
    }catch(Throwable ex){
      while(ex.getCause()!=null)ex=ex.getCause();
      out.putString("range","FAIL stage="+stage+" "+ex.getClass().getSimpleName());
      finish(Activity.RESULT_CANCELED,out);
    }
  }
}
