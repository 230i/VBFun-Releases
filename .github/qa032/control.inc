diff --git a/app/src/main/kotlin/com/aritxonly/bdfun/ui/video/VideoActivityContent.kt b/app/src/main/kotlin/com/aritxonly/bdfun/ui/video/VideoActivityContent.kt
index 9f88a16..eb61e36 100644
--- a/app/src/main/kotlin/com/aritxonly/bdfun/ui/video/VideoActivityContent.kt
+++ b/app/src/main/kotlin/com/aritxonly/bdfun/ui/video/VideoActivityContent.kt
@@ -22,6 +22,7 @@ import androidx.lifecycle.LifecycleEventObserver
 import androidx.lifecycle.compose.LocalLifecycleOwner
 import com.aritxonly.bdfun.TeakOneTake
 import com.aritxonly.bdfun.VideoActivity
+import com.aritxonly.bdfun.isHomeCardTransition
 import com.aritxonly.bdfun.appPageBackground
 import com.aritxonly.bdfun.discardTransitionParents
 import com.aritxonly.bdfun.core.model.video.VideoItem
@@ -95,7 +96,10 @@ internal fun VideoActivityContent(
     PortraitVideoPager(video, browsing, pipMode, host.isCellular, settings, isLoggedIn, directFeed, back,
         allowPreferredMode = allowsPortraitPreference(video, commentRequest.first, commentRequest.second,
             commentRequest.third, session.visits.size)) {
-        CompositionLocalProvider(LocalVideoDetailListState provides detailList) {
+        val deferComments = activity?.isHomeCardTransition() == true && session.visits.size <= 1 &&
+            directFeed == null && commentRequest.first == 0L && commentRequest.second == 0L && !pipMode
+        CompositionLocalProvider(LocalVideoDetailListState provides detailList,
+            LocalDeferOffscreenComments provides deferComments) {
             VideoBrowsingScene(isLoggedIn, settings, scene, pipMode, host, ui, navigation, session, multiWindowMode) { item, bounds, dismiss ->
                 val next = browsing.snapshotAfterOpen(item, forceAutoPlay = true)
                 when {
diff --git a/feature/video/src/main/kotlin/com/aritxonly/bdfun/feature/video/presentation/CommentPrefetch.kt b/feature/video/src/main/kotlin/com/aritxonly/bdfun/feature/video/presentation/CommentPrefetch.kt
new file mode 100644
index 0000000..c0b66f2
--- /dev/null
+++ b/feature/video/src/main/kotlin/com/aritxonly/bdfun/feature/video/presentation/CommentPrefetch.kt
@@ -0,0 +1,47 @@
+package com.aritxonly.bdfun.ui
+
+import androidx.compose.foundation.pager.PagerState
+import androidx.compose.runtime.Composable
+import androidx.compose.runtime.LaunchedEffect
+import androidx.compose.runtime.SideEffect
+import androidx.compose.runtime.getValue
+import androidx.compose.runtime.mutableStateOf
+import androidx.compose.runtime.remember
+import androidx.compose.runtime.setValue
+import androidx.compose.runtime.staticCompositionLocalOf
+import androidx.compose.runtime.withFrameNanos
+
+val LocalDeferOffscreenComments = staticCompositionLocalOf { false }
+
+/** 时间来自同一个显示时钟，连续流畅三帧后才预排。慢设备也不会无限等待。 */
+internal class CommentFrameBudget(private val start: Long) {
+    private var last = start
+    private var steady = 0
+    fun ready(now: Long): Boolean {
+        val dt = now - last
+        if (dt <= 0) return false
+        last = now
+        steady = if (dt <= 20_000_000L) steady + 1 else 0
+        return steady >= 3 || now - start >= 800_000_000L
+    }
+}
+
+@Composable
+internal fun commentPrefetchCount(pager: PagerState, state: VideoDetailPaneState): Int {
+    val defer = LocalDeferOffscreenComments.current
+    var ready by remember(pager) { mutableStateOf(!defer) }
+    if (ready) return 1
+    if (!defer || state.splitPanes || state.pictureInPicture || state.fullscreen || state.freeformCanvas ||
+        pager.currentPage != 0 || pager.targetPage != 0 || pager.isScrollInProgress
+    ) {
+        SideEffect { ready = true }
+        return 1
+    }
+    LaunchedEffect(pager) {
+        android.util.Log.i("VBControl", "deferred")
+        val budget = CommentFrameBudget(withFrameNanos { it })
+        while (!budget.ready(withFrameNanos { it })) { /* 只在显示帧回调里前进 */ }
+        ready = true
+    }
+    return 0
+}
diff --git a/feature/video/src/main/kotlin/com/aritxonly/bdfun/feature/video/presentation/VideoDetailPager.kt b/feature/video/src/main/kotlin/com/aritxonly/bdfun/feature/video/presentation/VideoDetailPager.kt
index fd6091d..e4527e9 100644
--- a/feature/video/src/main/kotlin/com/aritxonly/bdfun/feature/video/presentation/VideoDetailPager.kt
+++ b/feature/video/src/main/kotlin/com/aritxonly/bdfun/feature/video/presentation/VideoDetailPager.kt
@@ -158,8 +158,8 @@ private fun VideoDetailPagerContent(
             pageNestedScrollConnection = androidx.compose.runtime.remember {
                 object : androidx.compose.ui.input.nestedscroll.NestedScrollConnection {}
             },
-            // 两页都保持 compose：切到简介再回来，评论列表不重载
-            beyondViewportPageCount = 1,
+            // 仅推迟首次屏外预排。主动滑动、跳评论时立即恢复，之后不再卸载评论。
+            beyondViewportPageCount = commentPrefetchCount(pager, state),
             // 只有两页：到边后再往外滑不要任何回弹动画
             overscrollEffect = null,
             // 允许左右滑动；tab 直接读 pager.currentPage，会跟着一起动
