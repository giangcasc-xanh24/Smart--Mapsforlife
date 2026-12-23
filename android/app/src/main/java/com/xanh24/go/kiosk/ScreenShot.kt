package com.xanh24.go.kiosk

import android.app.Activity
import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Build
import android.os.Handler
import android.util.Base64
import android.view.PixelCopy
import android.view.SurfaceView
import android.view.View
import android.view.ViewGroup
import org.json.JSONObject
import java.io.ByteArrayOutputStream

/**
 * Ảnh chụp màn hình. Ba loại: "watch" (định kỳ, để quản trị xem màn đang chạy thế nào), "request" (quản trị bấm "Chụp ngay")
 * và "proof" (bằng chứng phát: chụp vài giây sau khi một quảng cáo đã lên lịch bắt đầu hiện, gắn đúng mã quảng cáo đó). Chỉ chụp cửa sổ của chính app (không cần quyền chụp màn hình hệ thống),
 * thu nhỏ còn cạnh dài 720 px, JPEG ≤ ~380 KB. Video trong PlayerView phát bằng TextureView nên nằm sẵn trong ảnh cửa sổ; SurfaceView (nếu có, vd video trong WebView) được chụp riêng rồi ghép vào.
 */
object ScreenShot {
    private const val MAX_SIDE = 720f
    private const val MAX_BYTES = 380 * 1024

    /** Mã quảng cáo đang hiển thị (trình phát gốc hoặc trang kiosk báo qua cầu nối JS); 0 = không có. */
    @Volatile var currentAdId: Long = 0

    /**
     * Góc trang kiosk đang xoay nội dung (0/90/180/270; -1 = trang chưa báo). Màn LCD ngang dựng đứng: cửa sổ vẫn ngang,
     * trang tự xoay 90°, nên ảnh cửa sổ bị nằm ngang. Máy chủ xoay lại ảnh theo góc này.
     */
    @Volatile var contentRot: Int = -1

    /** Gọi khi một quảng cáo bắt đầu hiện (0 = không có), để MainActivity hẹn chụp bằng chứng phát. */
    @Volatile var onAdShown: ((Long) -> Unit)? = null

    fun adShown(adId: Long) {
        currentAdId = adId
        runCatching { onAdShown?.invoke(adId) }
    }

    /** Ảnh đã chụp, chờ KioskService gửi lên (tối đa vài ảnh, mất mạng thì gửi sau). */
    private val queue = ArrayDeque<Pending>()

    class Pending(val jpeg: ByteArray, val at: Long, val adId: Long, val kind: String, val rot: Int)

    fun capture(activity: Activity, root: View, ui: Handler, kind: String) {
        val adId = currentAdId
        val at = System.currentTimeMillis() / 1000
        val rot = contentRot
        // Thu nhỏ sau khi chụp đủ cỡ: ảnh lưu làm bằng chứng cần nét
        compose(activity, root, ui, 1f) { full ->
            val p = full?.let { runCatching { Pending(encode(it), at, adId, kind, rot) }.getOrNull().also { _ -> it.recycle() } }
            if (p != null) {
                synchronized(queue) {
                    queue.addLast(p)
                    while (queue.size > 6) queue.removeFirst()
                }
                KioskService.send(activity, KioskService.ACTION_SHOT)
            }
        }
    }

    /**
     * Ảnh nhỏ cho "Xem trực tiếp": chụp thẳng vào bitmap cạnh dài [side] px (GPU tự thu nhỏ), nhẹ hơn nhiều lần so với chụp đủ cỡ,
     * vì phải lặp lại vài giây một lần trên box yếu. [done] được gọi trên luồng giao diện; null = không chụp được.
     */
    fun grab(activity: Activity, root: View, ui: Handler, side: Int, quality: Int, done: (ByteArray?) -> Unit) {
        val scale = minOf(1f, side.toFloat() / maxOf(root.width, root.height, 1))
        compose(activity, root, ui, scale) { bmp ->
            val jpeg = bmp?.let {
                runCatching { ByteArrayOutputStream().also { o -> it.compress(Bitmap.CompressFormat.JPEG, quality, o) }.toByteArray() }
                    .getOrNull().also { _ -> it.recycle() }
            }
            done(jpeg?.takeIf { it.size <= MAX_BYTES })
        }
    }

    /** Vẽ cửa sổ app (và các SurfaceView nằm trong) vào một bitmap cỡ [k] lần so với màn. */
    private fun compose(activity: Activity, root: View, ui: Handler, k: Float, done: (Bitmap?) -> Unit) {
        val w = (root.width * k).toInt()
        val h = (root.height * k).toInt()
        val full = if (w > 0 && h > 0) runCatching { Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888) }.getOrNull() else null
        if (full == null) { done(null); return }
        val draw = { runCatching { root.draw(Canvas(full).apply { scale(k, k) }) } }
        val finish = { overlaySurfaces(root, ui, full, k, done) }
        if (Build.VERSION.SDK_INT >= 26) {
            runCatching {
                PixelCopy.request(activity.window, full, { r ->
                    if (r != PixelCopy.SUCCESS) draw()
                    finish()
                }, ui)
            }.onFailure { draw(); finish() }
        } else {
            draw()
            finish()
        }
    }

    /** Ghép khung hình của các SurfaceView (VideoView) vào ảnh. */
    private fun overlaySurfaces(root: View, ui: Handler, full: Bitmap, k: Float, done: (Bitmap?) -> Unit) {
        val surfaces = mutableListOf<SurfaceView>()
        collect(root, surfaces)
        val canvas = Canvas(full)
        val rootLoc = IntArray(2).also { root.getLocationInWindow(it) }
        var left = surfaces.size
        if (left == 0) { done(full); return }
        for (sv in surfaces) {
            val bw = (sv.width * k).toInt()
            val bh = (sv.height * k).toInt()
            val part = if (bw > 0 && bh > 0) runCatching { Bitmap.createBitmap(bw, bh, Bitmap.Config.ARGB_8888) }.getOrNull() else null
            val one = {
                left -= 1
                if (left == 0) done(full)
            }
            if (part == null || !sv.holder.surface.isValid) { one(); continue }
            runCatching {
                PixelCopy.request(sv, part, { r ->
                    if (r == PixelCopy.SUCCESS) {
                        val loc = IntArray(2).also { sv.getLocationInWindow(it) }
                        canvas.drawBitmap(part, (loc[0] - rootLoc[0]) * k, (loc[1] - rootLoc[1]) * k, null)
                    }
                    part.recycle()
                    one()
                }, ui)
            }.onFailure { part.recycle(); one() }
        }
    }

    private fun collect(v: View, out: MutableList<SurfaceView>) {
        if (v.visibility != View.VISIBLE) return
        if (v is SurfaceView) out.add(v)
        if (v is ViewGroup) for (i in 0 until v.childCount) collect(v.getChildAt(i), out)
    }

    private fun encode(full: Bitmap): ByteArray {
        val s = minOf(1f, MAX_SIDE / maxOf(full.width, full.height))
        val small = if (s < 1f) Bitmap.createScaledBitmap(full, (full.width * s).toInt().coerceAtLeast(1), (full.height * s).toInt().coerceAtLeast(1), true) else full
        var q = 70
        var out: ByteArray
        do {
            val bos = ByteArrayOutputStream()
            small.compress(Bitmap.CompressFormat.JPEG, q, bos)
            out = bos.toByteArray()
            q -= 15
        } while (out.size > MAX_BYTES && q >= 25)
        if (small !== full) small.recycle()
        return out
    }

    /** Gửi các ảnh đang chờ (gọi trên luồng nền của KioskService). */
    fun upload(api: Api, uid: String): Boolean {
        while (true) {
            val p = synchronized(queue) { queue.firstOrNull() } ?: return true
            val body = JSONObject()
                .put("at", p.at)
                .put("ad_id", p.adId)
                .put("requested", p.kind == "request")
                .put("proof", p.kind == "proof")
                .put("kind", p.kind)
                .put("jpeg", Base64.encodeToString(p.jpeg, Base64.NO_WRAP))
            if (p.rot >= 0) body.put("rot", p.rot)
            val r = api.postSigned("/api/device/v1/shot", body, uid)
            // lỗi dữ liệu/quá dày: bỏ ảnh này, không gửi lại mãi; lỗi mạng/máy chủ: giữ lại gửi sau
            if (r.ok || r.status in 400..499) synchronized(queue) { queue.remove(p) }
            if (!r.ok) return false
        }
    }
}
