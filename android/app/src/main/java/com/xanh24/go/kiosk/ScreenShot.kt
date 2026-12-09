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
 * Ảnh chụp màn hình làm bằng chứng phát. Chỉ chụp cửa sổ của chính app (không cần quyền chụp màn hình hệ thống),
 * thu nhỏ còn cạnh dài 720 px, JPEG ≤ ~380 KB. Video trong PlayerView phát bằng TextureView nên nằm sẵn trong ảnh cửa sổ; SurfaceView (nếu có, vd video trong WebView) được chụp riêng rồi ghép vào.
 */
object ScreenShot {
    private const val MAX_SIDE = 720f
    private const val MAX_BYTES = 380 * 1024

    /** Mã quảng cáo đang hiển thị (trình phát gốc hoặc trang kiosk báo qua cầu nối JS); 0 = không có. */
    @Volatile var currentAdId: Long = 0

    /** Ảnh đã chụp, chờ KioskService gửi lên: (jpeg, thời điểm giây, mã QC, do quản trị yêu cầu). */
    @Volatile var pending: Pending? = null

    class Pending(val jpeg: ByteArray, val at: Long, val adId: Long, val requested: Boolean)

    fun capture(activity: Activity, root: View, ui: Handler, requested: Boolean) {
        val w = root.width
        val h = root.height
        if (w <= 0 || h <= 0) return
        val full = runCatching { Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888) }.getOrNull() ?: return
        val adId = currentAdId
        val at = System.currentTimeMillis() / 1000
        val finish = { finish(activity, root, ui, full, adId, at, requested) }
        if (Build.VERSION.SDK_INT >= 26) {
            runCatching {
                PixelCopy.request(activity.window, full, { r ->
                    if (r != PixelCopy.SUCCESS) runCatching { root.draw(Canvas(full)) }
                    finish()
                }, ui)
            }.onFailure { runCatching { root.draw(Canvas(full)) }; finish() }
        } else {
            runCatching { root.draw(Canvas(full)) }
            finish()
        }
    }

    /** Ghép khung hình của các SurfaceView (VideoView) vào ảnh rồi nén và xếp hàng gửi. */
    private fun finish(activity: Activity, root: View, ui: Handler, full: Bitmap, adId: Long, at: Long, requested: Boolean) {
        val surfaces = mutableListOf<SurfaceView>()
        collect(root, surfaces)
        val canvas = Canvas(full)
        val rootLoc = IntArray(2).also { root.getLocationInWindow(it) }
        var left = surfaces.size
        val done = {
            pending = runCatching { Pending(encode(full), at, adId, requested) }.getOrNull()
            full.recycle()
            if (pending != null) KioskService.send(activity, KioskService.ACTION_SHOT)
        }
        if (left == 0) { done(); return }
        for (sv in surfaces) {
            val bw = sv.width
            val bh = sv.height
            val part = if (bw > 0 && bh > 0) runCatching { Bitmap.createBitmap(bw, bh, Bitmap.Config.ARGB_8888) }.getOrNull() else null
            val one = {
                left -= 1
                if (left == 0) done()
            }
            if (part == null || !sv.holder.surface.isValid) { one(); continue }
            runCatching {
                PixelCopy.request(sv, part, { r ->
                    if (r == PixelCopy.SUCCESS) {
                        val loc = IntArray(2).also { sv.getLocationInWindow(it) }
                        canvas.drawBitmap(part, (loc[0] - rootLoc[0]).toFloat(), (loc[1] - rootLoc[1]).toFloat(), null)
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

    /** Gửi ảnh đang chờ (gọi trên luồng nền của KioskService). */
    fun upload(api: Api, uid: String): Boolean {
        val p = pending ?: return true
        val body = JSONObject()
            .put("at", p.at)
            .put("ad_id", p.adId)
            .put("requested", p.requested)
            .put("jpeg", Base64.encodeToString(p.jpeg, Base64.NO_WRAP))
        val r = api.postSigned("/api/device/v1/shot", body, uid)
        if (r.ok || r.status in 400..499) pending = null // lỗi dữ liệu/quá dày: bỏ ảnh này, không gửi lại mãi
        return r.ok
    }
}
