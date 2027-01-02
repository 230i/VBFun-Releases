package com.aritxonly.bdfun

import android.content.Intent
import android.view.DragEvent
import androidx.compose.foundation.layout.height
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.viewinterop.AndroidView
import com.aritxonly.bdfun.ui.CommandPlayerChrome
import com.aritxonly.bdfun.ui.DanmakuCommandHost
import com.aritxonly.bdfun.ui.DanmakuCommandSession
import com.aritxonly.bdfun.ui.PhotoThumbCache
import com.aritxonly.bdfun.ui.VideoInteractionActions
import com.aritxonly.bdfun.core.common.Outcome
import com.aritxonly.bdfun.core.domain.VideoMetadataRepository
import com.aritxonly.bdfun.core.domain.DanmakuCommandSelection
import com.aritxonly.bdfun.core.model.video.DanmakuCommand
import com.aritxonly.bdfun.core.model.video.DanmakuCommandOption
import com.aritxonly.bdfun.core.model.video.DanmakuCommandKind
import com.aritxonly.bdfun.feature.video.application.DanmakuModerationStateHolder
import android.os.Build
import android.os.Bundle
import android.view.MotionEvent
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionOnScreen
import androidx.compose.ui.unit.dp
import com.aritxonly.bdfun.core.model.comment.CommentExtras
import com.aritxonly.bdfun.core.model.comment.CommentItem
import com.aritxonly.bdfun.core.model.comment.CommentMention
import com.aritxonly.bdfun.core.model.video.VideoItem
import com.aritxonly.bdfun.core.navigation.Route
import com.aritxonly.bdfun.navigation.readRouteIntent
import com.aritxonly.bdfun.ui.CommentRow
import com.aritxonly.bdfun.ui.CommentRowActions
import com.aritxonly.bdfun.ui.LocalVideoPageState
import com.aritxonly.bdfun.ui.PhotoViewerRoot
import com.aritxonly.bdfun.ui.TeakBareTheme
import com.aritxonly.bdfun.ui.VideoGridCard
import com.aritxonly.bdfun.ui.VideoLargeCard
import com.aritxonly.bdfun.ui.rememberOneTakeAnchor
import java.io.FileDescriptor
import java.io.PrintWriter
import kotlin.math.roundToInt
import top.yukonga.miuix.kmp.theme.MiuixTheme

/** 只向 adb 的 activity dump 返回合成数据的布局和回调，点按仍走真实 Android 输入分发。 */
class TapFixtureActivity : ComponentActivity() {
    private val regions = mutableMapOf<String, String>()
    private val events = mutableListOf<String>()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (!BuildConfig.DEBUG || Build.HARDWARE !in setOf("ranchu", "goldfish") ||
            !intent.getBooleanExtra("disposable", false)
        ) {
            finish()
            return
        }
        AppGraph.ensure(this)
        val large = intent.getBooleanExtra("large", false)
        setContent {
            TeakBareTheme(AppGraph.settings) { _, _ ->
                val scope = rememberCoroutineScope()
                val page = remember(scope) { AppGraph.videoPageState(scope) }
                CompositionLocalProvider(LocalVideoPageState provides page) {
                    PhotoViewerRoot(animationsEnabled = false) {
                        when (intent.getStringExtra("probe")) {
                            "long", "image", "vote", "grade" -> ExtraFixture(intent.getStringExtra("probe").orEmpty())
                            else -> Fixture(large)
                        }
                    }
                }
            }
        }
    }

    // 截获真实的空间路由，校验目标用户，同时避免在离线夹具中加载个人资料。
    override fun startActivity(intent: Intent) {
        val route = readRouteIntent(intent)
        record(if (route is Route.Space) "space-${route.mid}" else "unexpected-route")
    }

    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        if (ev.actionMasked == MotionEvent.ACTION_DOWN) record("down")
        return super.dispatchTouchEvent(ev)
    }

    private fun record(action: String) {
        if (events.size < 256) events.add(action)
    }

    override fun dump(prefix: String, fd: FileDescriptor?, writer: PrintWriter, args: Array<out String>?) {
        writer.appendLine("QA31 density ${resources.displayMetrics.density}")
        for ((key, value) in regions) writer.appendLine("QA31 region $key $value")
        writer.appendLine("QA31 events " + events.joinToString(","))
    }

    private fun Modifier.region(key: String) = onGloballyPositioned {
        val p = it.positionOnScreen()
        regions[key] = "${p.x.roundToInt()} ${p.y.roundToInt()} ${it.size.width} ${it.size.height}"
    }

    @Composable
    private fun ExtraFixture(mode: String) {
        Column(Modifier.fillMaxSize().background(MiuixTheme.colorScheme.background).padding(top = 64.dp)) {
            when (mode) {
                "long" -> Box(Modifier.region("long")) {
                    val body = (1..11).joinToString("\n") { "第${it}行测试正文展开与回复" }
                    CommentRow(comment(36, "测试", body, CommentExtras(mid = 101)), false, actions("long"))
                }
                "image" -> ImageFixture()
                else -> CommandFixture(mode == "grade")
            }
        }
    }

    @Composable
    private fun ImageFixture() {
        // 仅本地生成图像，@ 阻止缩略图地址重写。用真实评论行同时覆盖父层长按冲突。
        val image = remember {
            val file = java.io.File(cacheDir, "qa36@synthetic.png")
            val bitmap = android.graphics.Bitmap.createBitmap(96, 96, android.graphics.Bitmap.Config.ARGB_8888)
            bitmap.eraseColor(0xff0ccda1.toInt())
            file.outputStream().use { bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
            android.net.Uri.fromFile(file).toString().also { PhotoThumbCache.put(it, bitmap) }
        }
        Box(Modifier.region("image")) {
            val extras = CommentExtras(mid = 101, pictures = listOf(image, image))
            CommentRow(comment(37, "测试", "评论图片", extras), false, actions("image"))
        }
        AndroidView(
            modifier = Modifier.padding(top = 60.dp).width(320.dp).height(132.dp).region("target"),
            factory = { context ->
                android.view.View(context).apply {
                    setBackgroundColor(0xff6c4792.toInt())
                    setOnDragListener { _, event ->
                        when (event.action) {
                            DragEvent.ACTION_DRAG_STARTED -> {
                                val accepts = event.clipDescription?.hasMimeType("image/png") == true
                                if (accepts) record("drag-start")
                                accepts
                            }
                            DragEvent.ACTION_DROP -> {
                                val clip = event.clipData
                                val uri = if (clip?.itemCount == 1) clip.getItemAt(0).uri else null
                                val ours = uri?.scheme == "content" && uri.authority == context.packageName + ".fileprovider"
                                record(if (ours) "drop-local" else "drop-rejected")
                                ours
                            }
                            DragEvent.ACTION_DRAG_ENDED -> {
                                record(if (event.result) "drag-ok" else "drag-cancel")
                                true
                            }
                            else -> true
                        }
                    }
                }
            },
        )
    }

    @Composable
    private fun CommandFixture(grade: Boolean) {
        val scope = rememberCoroutineScope()
        val command = remember {
            val kind = if (grade) DanmakuCommandKind.Grade else DanmakuCommandKind.Vote
            DanmakuCommand(38L, kind, if (grade) "评价这段视频" else "选择一个选项",
                0L, 60000L, interactionId = 36L,
                options = (1..(if (grade) 5 else 3)).map {
                    DanmakuCommandOption(if (grade) it * 2 else it, "选项$it")
                })
        }
        val session = remember {
            // 保留真实宿主、指令校验及提交状态。只允许三个本地仓储调用，不注入生产仓储。
            val api = VideoMetadataRepository::class.java
            val repo = java.lang.reflect.Proxy.newProxyInstance(api.classLoader, arrayOf(api)) { _, method, args ->
                when (method.name) {
                    "submitDanmakuCommand" -> {
                        val selection = args!![0] as DanmakuCommandSelection
                        record("submit-${selection.value}")
                        Outcome.Success(Unit)
                    }
                    "danmakuVoteCounts" -> Outcome.Success(mapOf(1 to 1L, 2 to 2L, 3 to 3L))
                    "danmakuCommands" -> Outcome.Success(listOf(command))
                    else -> error("Unsupported fixture call")
                }
            } as VideoMetadataRepository
            DanmakuCommandSession(DanmakuModerationStateHolder(repo), 31L, 36L, scope) { record("error") }
        }
        val actions = remember {
            VideoInteractionActions({}, {}, {}, {}, {}, onToggleFolder = {}, onRequestFavorites = {}, onAddWatchLater = {})
        }
        Box(Modifier.width(352.dp).height(288.dp).background(Color.White).region("player")) {
            if (command.id !in session.dismissed) DanmakuCommandHost(
                command, session, 1920, 1080, actions, false,
                chrome = CommandPlayerChrome(fullscreen = false, controlsVisible = false, modalVisible = false),
            )
        }
    }

    @Composable
    private fun Fixture(large: Boolean) {
        val child = comment(2, "子乙", "回复正文", CommentExtras(mid = 202, root = 1))
        val parent = comment(1, "主甲", "测试正文 @丙丁 结束", CommentExtras(
            mid = 101, previewReplies = listOf(child), mentions = listOf(CommentMention(303, "丙丁")),
        ))
        Column(Modifier.fillMaxSize().background(MiuixTheme.colorScheme.background).padding(top = 56.dp)) {
            Box(Modifier.padding(start = 12.dp).width(if (large) 360.dp else 180.dp)) {
                HomeCard(large)
            }
            Box(Modifier.region("comment")) { CommentRow(parent, false, actions("comment")) }
            // 楼中楼和主评论共享 CommentRow，单独提供回复目标以区分两个回调。
            Box(Modifier.region("thread")) { CommentRow(child, false, actions("thread")) }
        }
    }

    @Composable
    private fun HomeCard(large: Boolean) {
        val video = VideoItem(
            bvid = "OFFLINE31", aid = 31, title = "测试标题", cover = "",
            ownerName = "甲", ownerFace = "", ownerMid = 404, play = 12,
            danmaku = 3, duration = 60, pubdate = 1700000000,
        )
        val anchor = rememberOneTakeAnchor()
        val source = remember(anchor) { HomeCardSource(video.bvid, anchor) }
        val modifier = Modifier.region("home")
        CompositionLocalProvider(LocalHomeSource provides source) {
            if (large) {
                VideoLargeCard(video, { record("open") }, modifier,
                    onLongClick = { record("long") }, onMoreClick = { record("more") })
            } else {
                VideoGridCard(video, { record("open") }, modifier,
                    onLongClick = { record("long") }, onMoreClick = { record("more") })
            }
        }
    }

    private fun comment(id: Long, name: String, text: String, extras: CommentExtras) = CommentItem(
        rpid = id, uname = name, message = text, avatar = "", like = 0, ctime = 1700000000,
        level = 3, isUp = false, isTop = false, replyCount = extras.previewReplies.size, extras = extras,
    )

    private fun actions(row: String) = CommentRowActions(
        onLike = { record("$row-like") }, onDislike = { record("$row-dislike") },
        onReply = { record("$row-reply") }, onLongPress = { _, _ -> record("$row-long") },
        onMore = { _, _ -> record("$row-more") }, onOpenReplies = { record("expand") },
        onReplyToReply = { record("preview-${it.rpid}") },
        onLongPressReply = { _, _, _ -> record("preview-long") },
        onPreviewLike = { record("preview-like") },
    )
}
