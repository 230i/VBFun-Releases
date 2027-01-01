diff --git a/.github/workflows/vbfun-compatibility.yml b/.github/workflows/vbfun-compatibility.yml
index 461fe50..d72ca8b 100644
--- a/.github/workflows/vbfun-compatibility.yml
+++ b/.github/workflows/vbfun-compatibility.yml
@@ -226,7 +226,7 @@ jobs:
             if adb logcat -d -s ActivityManager | grep -F "ANR in $app"; then diagnose; exit 1; fi
             echo "PASS API $API x86_64 $step" | tee -a "$GITHUB_STEP_SUMMARY"
           done
-          echo "2007bdeebad91331a2cd56b38c9324adb58053f83abae020dc386ad04c9fc0aa  tools/vbfun027-verify.py" | sha256sum -c -
+          echo "02a295bc947b96ecf4d3ef9919a54029edf9f49d88328e8adbe8e329c30c9f24  tools/vbfun027-verify.py" | sha256sum -c -
           status=0
           /usr/bin/python3 -u tools/vbfun027-verify.py || status=$?
           if adb logcat -b crash -d | grep -F "Process: $app," || adb logcat -d -s ActivityManager | grep -F "ANR in $app"; then diagnose; exit 1; fi
diff --git a/app/src/test/kotlin/com/aritxonly/bdfun/presentation/common/AuthorNameTargetTest.kt b/app/src/test/kotlin/com/aritxonly/bdfun/presentation/common/AuthorNameTargetTest.kt
index 7d7abf7..e439919 100644
--- a/app/src/test/kotlin/com/aritxonly/bdfun/presentation/common/AuthorNameTargetTest.kt
+++ b/app/src/test/kotlin/com/aritxonly/bdfun/presentation/common/AuthorNameTargetTest.kt
@@ -58,7 +58,7 @@ class AuthorNameTargetTest {
             assertEquals(IntSize(12, 16), measured)
             fun checkTap(x: Float, y: Float, action: String, hold: Long = 30L) {
                 actions.clear()
-                touch(view, x, y, hold)
+                touch(view, x, y, hold) { actions.isNotEmpty() }
                 assertEquals("tap ($x, $y)", listOf(action), actions)
             }
             checkTap(50f, 50f, "author")
@@ -68,14 +68,17 @@ class AuthorNameTargetTest {
             checkTap(50f, 61f, "row")
             checkTap(43f, 50f, "row")
             checkTap(57f, 50f, "row")
-            checkTap(50f, 61f, "menu", hold = 800L)
+            // 等上一轮手势结束，用平台的长按超时，避免依赖测试设备预设的辅助功能时长。
+            shadowOf(Looper.getMainLooper()).idleFor(1, TimeUnit.SECONDS)
+            val timeout = android.view.ViewConfiguration.getLongPressTimeout().toLong()
+            checkTap(50f, 61f, "menu", hold = timeout + 500L)
         } finally {
             view.disposeComposition()
             controller.pause().stop().destroy()
         }
     }
 
-    private fun touch(view: ComposeView, x: Float, y: Float, hold: Long) {
+    private fun touch(view: ComposeView, x: Float, y: Float, hold: Long, fired: () -> Boolean) {
         val started = SystemClock.uptimeMillis()
         // Compose 仅对手指输入外扩最小热区，默认的未知工具类型会漏测这个问题。
         val finger = MotionEvent.PointerProperties().apply {
@@ -94,7 +97,17 @@ class AuthorNameTargetTest {
             )
             try { view.dispatchTouchEvent(event) } finally { event.recycle() }
             val wait = if (action == MotionEvent.ACTION_DOWN) hold else 40L
-            shadowOf(Looper.getMainLooper()).idleFor(wait, TimeUnit.MILLISECONDS)
+            val main = shadowOf(Looper.getMainLooper())
+            main.idleFor(wait, TimeUnit.MILLISECONDS)
+            if (action == MotionEvent.ACTION_DOWN && hold > 100L) {
+                // Compose 的协程可能由 DefaultExecutor 计时，Robolectric 虚拟时钟无法推进它。
+                // 等待按下期间的回调，不重发事件。抬手后仍断言仅收到一次长按。
+                val end = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(hold + 500)
+                while (!fired() && System.nanoTime() < end) {
+                    Thread.sleep(10)
+                    main.idleFor(10, TimeUnit.MILLISECONDS)
+                }
+            }
         }
     }
 }
