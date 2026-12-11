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
import android.view.View
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.ImageView

/**
 * Trình phát quảng cáo gốc (không cần trình duyệt cho ảnh/video):
 *  - ảnh, video: phát từ tệp đã tải về máy → chạy được khi mất mạng;
 *  - html: WebView nội bộ, không mạng ngoài;
 *  - url (trang Go!): WebView, chỉ khi có mạng và tên miền nằm trong danh sách cho phép.
 * Mỗi mục phát xong được ghi vào [PlayLog] (lượt phát có chữ ký, gửi lên máy chủ).
 * Chuyển cảnh: mục mới nằm trên mục cũ, chỉ hiện khi đã có hình (video có khung đầu, trang web tải xong),
 * rồi chạy một hiệu ứng ngẫu nhiên ([Fx]) → không chớp đen, không giật.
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
    private var stopped = true
    private var lastEmpty: Boolean? = null
    var nowPlaying: String = ""
        private set
    /** Cách co giãn ảnh/video trong khung: contain (vừa khít), cover (lấp đầy, cắt mép), stretch (kéo giãn). */
    var fit: String = "contain"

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
        for (i in childCount - 1 downTo 0) dispose(getChildAt(i))
        removeAllViews()
    }

    private fun dispose(v: View) {
        v.animate().cancel()
        when (v) {
            is WebView -> { removeView(v); v.destroy() }
            is VideoTexture -> { v.release(); removeView(v) }
            else -> removeView(v)
        }
    }

    /** Thêm [nv] lên trên cảnh đang chiếu; gọi hàm trả về khi [nv] đã có hình để chuyển cảnh (gọi lại nhiều lần cũng chỉ chạy một lần). */
    private fun stageIn(nv: View, item: PlayItem): () -> Unit {
        val old = (0 until childCount).map { getChildAt(it) }
        nv.alpha = 0f
        addView(nv, LayoutParams(-1, -1, Gravity.CENTER))
        var done = false
        val reveal = {
            if (!done && current === item && nv.parent === this) {
                done = true
                Fx.run(this, nv, old) { old.forEach { if (it.parent === this) dispose(it) } }
            }
        }
        ui.postDelayed({ reveal() }, 3000) // mạng/máy chậm: vẫn chuyển sau 3 giây
        return reveal
    }

    private fun play(item: PlayItem) {
        current = item
        ScreenShot.adShown(item.id)
        startedAt = System.currentTimeMillis() / 1000
        startedUp = SystemClock.elapsedRealtime()
        nowPlaying = "${item.id}:${item.title}".take(120)
        when (item.kind) {
            "image" -> {
                val bmp = decode(cache.fileFor(item.url).path)
                if (bmp == null) return skip(item, "image.decode")
                val iv = ImageView(context).apply {
                    scaleType = when (fit) { "cover" -> ImageView.ScaleType.CENTER_CROP; "stretch" -> ImageView.ScaleType.FIT_XY; else -> ImageView.ScaleType.FIT_CENTER }
                    setImageBitmap(bmp); setBackgroundColor(Color.BLACK) }
                val reveal = stageIn(iv, item)
                iv.post { reveal() }
                ui.postDelayed({ next() }, item.durationSec * 1000L)
            }
            "video" -> {
                lateinit var reveal: () -> Unit
                val v = VideoTexture(context, cache.fileFor(item.url).path, fit,
                    onFirstFrame = { ui.post { reveal() } },
                    onDone = { ui.post { if (current === item) next() } },
                    onError = { what -> ui.post { if (current === item) skip(item, "video.error.$what") } })
                reveal = stageIn(v, item)
                // Phòng video treo: tối đa thời lượng khai báo + 60 giây
                ui.postDelayed({ if (current === item) next() }, item.durationSec * 1000L + 60_000L)
            }
            "html", "url" -> {
                val w = webView(item)
                w.setBackgroundColor(Color.BLACK)
                val reveal = stageIn(w, item)
                w.webViewClient = object : WebViewClient() {
                    override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean = true // quảng cáo không được tự chuyển trang
                    override fun onPageFinished(view: WebView, url: String?) { ui.postDelayed({ reveal() }, 250) }
                }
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
        ScreenShot.adShown(0)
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
