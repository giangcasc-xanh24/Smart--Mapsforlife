package com.xanh24.go.kiosk

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.net.ConnectivityManager
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.Gravity
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.VideoView

/**
 * Trình phát quảng cáo gốc (không cần trình duyệt cho ảnh/video):
 *  - ảnh, video: phát từ tệp đã tải về máy → chạy được khi mất mạng;
 *  - html: WebView nội bộ, không mạng ngoài;
 *  - url (trang Go!): WebView, chỉ khi có mạng và tên miền nằm trong danh sách cho phép.
 * Mỗi mục phát xong được ghi vào [PlayLog] (lượt phát có chữ ký, gửi lên máy chủ).
 * Mục ưu tiên cao phát trước, các mục cùng mức xoay vòng.
 */
@SuppressLint("ViewConstructor")
class PlayerView(
    ctx: Context,
    private val store: PlaylistStore,
    private val cache: MediaCache,
    private val allowedHosts: Set<String>,
    /** Gọi khi không còn mục nào phát được (màn hiện màn chờ + QR), hoặc có lại. */
    private val onEmpty: (Boolean) -> Unit,
) : FrameLayout(ctx) {

    private val ui = Handler(Looper.getMainLooper())
    private var idx = 0
    private var current: PlayItem? = null
    private var startedAt = 0L
    private var startedUp = 0L
    private var web: WebView? = null
    private var stopped = true
    private var lastEmpty: Boolean? = null
    var nowPlaying: String = ""
        private set

    init { setBackgroundColor(Color.BLACK) }

    fun start() {
        if (!stopped) return
        stopped = false
        next()
    }

    fun stop() {
        stopped = true
        ui.removeCallbacksAndMessages(null)
        finishCurrent(complete = false)
        clear()
    }

    private fun online(): Boolean {
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        @Suppress("DEPRECATION")
        return cm.activeNetworkInfo?.isConnected == true
    }

    private fun playable(it: PlayItem, net: Boolean): Boolean = when (it.kind) {
        "image", "video" -> it.url.startsWith("https://") && cache.has(it.url)
        "html" -> it.html.isNotBlank()
        "url" -> net && Uri.parse(it.url).let { u -> u.scheme == "https" && u.host?.lowercase() in allowedHosts }
        else -> false
    }

    /** Mục phát được lúc này, xếp theo ưu tiên. */
    fun queue(): List<PlayItem> {
        val t = System.currentTimeMillis() / 1000
        val net = online()
        val items = store.items().filter { it.activeAt(t) && playable(it, net) }
        val top = items.maxOfOrNull { it.priority } ?: return emptyList()
        // Ưu tiên cao (gói phát ngay) chiếm trọn lượt; còn lại xoay vòng
        return items.filter { it.priority == top }.sortedBy { it.id }
    }

    private fun next() {
        if (stopped) return
        finishCurrent(complete = true)
        val q = queue()
        val empty = q.isEmpty()
        if (empty != lastEmpty) { lastEmpty = empty; onEmpty(empty) }
        if (empty) {
            clear()
            nowPlaying = ""
            ui.postDelayed({ next() }, 15_000)
            return
        }
        idx = (idx + 1) % q.size
        play(q[idx])
    }

    private fun clear() {
        web?.let { removeView(it); it.destroy() }
        web = null
        removeAllViews()
    }

    private fun play(item: PlayItem) {
        clear()
        current = item
        ScreenShot.currentAdId = item.id
        startedAt = System.currentTimeMillis() / 1000
        startedUp = SystemClock.elapsedRealtime()
        nowPlaying = "${item.id}:${item.title}".take(120)
        val lp = LayoutParams(-1, -1, Gravity.CENTER)
        when (item.kind) {
            "image" -> {
                val bmp = decode(cache.fileFor(item.url).path)
                if (bmp == null) return skip(item, "image.decode")
                addView(ImageView(context).apply { scaleType = ImageView.ScaleType.FIT_CENTER; setImageBitmap(bmp) }, lp)
                ui.postDelayed({ next() }, item.durationSec * 1000L)
            }
            "video" -> {
                val v = VideoView(context)
                addView(v, lp)
                v.setVideoPath(cache.fileFor(item.url).path)
                v.setOnPreparedListener { mp -> mp.setVolume(0f, 0f); mp.isLooping = false; v.start() }
                v.setOnCompletionListener { next() }
                v.setOnErrorListener { _, what, _ -> skip(item, "video.error.$what"); true }
                // Phòng video treo: tối đa thời lượng khai báo + 60 giây
                ui.postDelayed({ if (current === item) next() }, item.durationSec * 1000L + 60_000L)
            }
            "html", "url" -> {
                val w = webView(item)
                addView(w, lp)
                web = w
                if (item.kind == "html") w.loadDataWithBaseURL(null, item.html, "text/html", "utf-8", null) else w.loadUrl(item.url)
                ui.postDelayed({ next() }, item.durationSec * 1000L)
            }
            else -> skip(item, "kind")
        }
    }

    private fun skip(item: PlayItem, why: String) {
        KioskService.logLater(context, "warn", "player.skip", "${item.id} $why")
        current = null
        ui.postDelayed({ next() }, 1000)
    }

    private fun finishCurrent(complete: Boolean) {
        val it = current ?: return
        current = null
        ScreenShot.currentAdId = 0
        val ms = SystemClock.elapsedRealtime() - startedUp
        // Chỉ tính lượt khi đã hiển thị ít nhất một nửa thời lượng và tối thiểu 3 giây
        if (complete && ms >= maxOf(3000L, it.durationSec * 500L)) {
            PlayLog.record(context, it.id, startedAt, ms, offline = !online())
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun webView(item: PlayItem): WebView = WebView(context).apply {
        settings.javaScriptEnabled = item.kind == "url"
        settings.domStorageEnabled = item.kind == "url"
        settings.mediaPlaybackRequiresUserGesture = false
        settings.allowFileAccess = false
        settings.allowContentAccess = false
        settings.setSupportMultipleWindows(false)
        isFocusable = false
        webChromeClient = NoPosterChrome()
        webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean = true // quảng cáo không được tự chuyển trang
        }
    }

    private fun decode(path: String): Bitmap? {
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(path, o)
        if (o.outWidth <= 0) return null
        val maxSide = maxOf(resources.displayMetrics.widthPixels, resources.displayMetrics.heightPixels).coerceAtLeast(1280)
        var s = 1
        while (maxOf(o.outWidth, o.outHeight) / (s * 2) >= maxSide) s *= 2
        return runCatching { BitmapFactory.decodeFile(path, BitmapFactory.Options().apply { inSampleSize = s }) }.getOrNull()
    }
}
