package com.xanh24.go.kiosk

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Matrix
import android.graphics.SurfaceTexture
import android.media.MediaPlayer
import android.view.Surface
import android.view.TextureView

/**
 * Phát video trên TextureView (thay VideoView/SurfaceView) để làm được hiệu ứng chuyển cảnh:
 * TextureView mờ dần, trượt, phóng, lật được như view thường, SurfaceView thì không.
 * Co giãn theo cấu hình khung hình LED (mặc định vừa khít, viền đen), luôn tắt tiếng.
 */
@SuppressLint("ViewConstructor")
class VideoTexture(
    ctx: Context,
    private val path: String,
    /** contain | cover | stretch */
    private val fitMode: String,
    /** Khung hình đầu tiên đã hiện: lúc này mới chạy hiệu ứng chuyển cảnh. */
    private val onFirstFrame: () -> Unit,
    private val onDone: () -> Unit,
    private val onError: (Int) -> Unit,
) : TextureView(ctx), TextureView.SurfaceTextureListener {

    private var mp: MediaPlayer? = null
    private var surface: Surface? = null
    private var vw = 0
    private var vh = 0
    private var shown = false
    private var released = false

    init { surfaceTextureListener = this }

    override fun onSurfaceTextureAvailable(st: SurfaceTexture, w: Int, h: Int) {
        if (released) return
        val s = Surface(st)
        surface = s
        val p = MediaPlayer()
        mp = p
        p.setSurface(s)
        p.setVolume(0f, 0f)
        p.setOnVideoSizeChangedListener { _, x, y -> vw = x; vh = y; fit() }
        p.setOnPreparedListener { it.isLooping = false; it.start() }
        p.setOnInfoListener { _, what, _ ->
            if (what == MediaPlayer.MEDIA_INFO_VIDEO_RENDERING_START && !shown) { shown = true; onFirstFrame() }
            false
        }
        p.setOnCompletionListener { onDone() }
        p.setOnErrorListener { _, what, _ -> onError(what); true }
        try {
            p.setDataSource(path)
            p.prepareAsync()
        } catch (e: Exception) {
            onError(-1)
        }
    }

    override fun onSurfaceTextureSizeChanged(st: SurfaceTexture, w: Int, h: Int) = fit()

    override fun onSurfaceTextureDestroyed(st: SurfaceTexture): Boolean { release(); return true }

    override fun onSurfaceTextureUpdated(st: SurfaceTexture) {}

    /** Co video theo [fitMode]: vừa khít (viền đen), lấp đầy (cắt mép) hoặc kéo giãn; căn giữa. */
    private fun fit() {
        if (vw <= 0 || vh <= 0 || width <= 0 || height <= 0) return
        if (fitMode == "stretch") { setTransform(Matrix()); return } // TextureView mặc định kéo hình phủ kín khung
        val kx = width / vw.toFloat(); val ky = height / vh.toFloat()
        val k = if (fitMode == "cover") maxOf(kx, ky) else minOf(kx, ky)
        setTransform(Matrix().apply { setScale(vw * k / width, vh * k / height, width / 2f, height / 2f) })
    }

    fun release() {
        if (released) return
        released = true
        mp?.let { p -> runCatching { p.setOnCompletionListener(null); p.setOnErrorListener(null); p.reset(); p.release() } }
        mp = null
        surface?.release()
        surface = null
    }
}
