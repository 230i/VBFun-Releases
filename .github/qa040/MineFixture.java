package local.test.vbfun.cache;
import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.os.Bundle;
import android.os.SystemClock;

/** Render the signed-in layout with an in-memory sample profile on the offline test emulator.
 * No login, account store, cookies, permissions or production server requests. */
public final class MineFixture extends Instrumentation {
    @Override public void onCreate(Bundle args) { super.onCreate(args); start(); }
    @Override public void onStart() {
        final Context c=getTargetContext();
        if (!"com.vbfun.android.next.debug".equals(c.getPackageName()) ||
            (c.getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE)==0) {
            finish(Activity.RESULT_CANCELED,new Bundle());
            return;
        }
        Intent main=new Intent().setClassName(c.getPackageName(),"com.aritxonly.bdfun.MainActivity")
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TASK);
        startActivitySync(main);
        SystemClock.sleep(2500);
        runOnMainSync(() -> {
            try {
                String prefix="com.aritxonly.bdfun.";
                ClassLoader loader=c.getClassLoader();
                Class<?> graph=loader.loadClass(prefix+"AppGraph");
                Object projection=graph.getMethod("getSession").invoke(graph.getField("INSTANCE").get(null));
                String models=prefix+"core.model.user.UserProfile";
                Class<?> user=loader.loadClass(models);
                Class<?> stats=loader.loadClass(models+"Stats");
                Class<?> decoration=loader.loadClass(models+"Decoration");
                Class<?> exp=loader.loadClass(models+"Experience");
                Object sample=user.getConstructor(long.class,String.class,String.class,String.class,int.class,
                        double.class,boolean.class,String.class,stats,decoration,exp)
                    .newInstance(1L,"Sample","","",1,0.0,false,"",stats.getConstructor().newInstance(),
                            decoration.getConstructor().newInstance(),exp.getConstructor().newInstance());
                projection.getClass().getMethod("setValue",user).invoke(projection,sample);
            } catch (ReflectiveOperationException ex) {throw new AssertionError(ex);}
        });
        SystemClock.sleep(690000);
        finish(Activity.RESULT_OK,new Bundle());
    }
}
