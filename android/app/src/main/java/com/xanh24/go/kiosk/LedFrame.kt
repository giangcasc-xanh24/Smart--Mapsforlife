package com.xanh24.go.kiosk

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.view.View
import android.view.ViewGroup
import org.json.JSONObject

/**
 * Khung hình màn LED (cấu hình "display" do máy chủ gửi, đặt ở Admin → Đội màn hình).
 * Bộ điều khiển LED (Novastar, Colorlight…) thường chỉ lấy một vùng nhỏ của tín hiệu HDMI,
 * ví dụ 384×192 ở góc trên trái của khung 1920×1080. Khung này đặt nội dung đúng vào vùng đó
 * (toạ độ tính theo độ phân giải tín hiệu, tự quy đổi ra điểm ảnh thật của app), có thể xoay 90/180/270°.
 */
class LedDisplay(
    val baseW: Int, val baseH: Int,
    val x: Int, val y: Int, val w: Int, val h: Int,
    /** contain | cover | stretch */
    val fit: String,
    val rotate: Int,
    val qr: Boolean,
    val test: Boolean,
) {
    val hasRegion get() = w > 0 && h > 0 && baseW > 0 && baseH > 0

    companion object {
        fun parse(o: JSONObject?): LedDisplay {
            val d = o ?: JSONObject()
            val rot = d.optInt("rotate", 0).let { if (it in setOf(0, 90, 180, 270)) it else 0 }
            val fit = d.optString("fit", "contain").let { if (it in setOf("contain", "cover", "stretch")) it else "contain" }
            return LedDisplay(d.optInt("base_w", 0), d.optInt("base_h", 0), d.optInt("x", 0), d.optInt("y", 0),
                d.optInt("w", 0), d.optInt("h", 0), fit, rot, d.optBoolean("qr", true), d.optBoolean("test", false))
        }
    }
}

/** Chứa một view nội dung, đặt nó vào vùng LED (và xoay nếu cần). Phần ngoài vùng để đen. */
@SuppressLint("ViewConstructor")
class LedFrame(ctx: Context, private val d: LedDisplay) : ViewGroup(ctx) {
    init { setBackgroundColor(Color.BLACK); clipChildren = true }


    private val sideways get() = d.rotate == 90 || d.rotate == 270

    override fun onMeasure(wSpec: Int, hSpec: Int) {
        val W = MeasureSpec.getSize(wSpec); val H = MeasureSpec.getSize(hSpec)
        setMeasuredDimension(W, H)
        val rg = regionFor(W, H)
        val cw = if (sideways) rg[3] else rg[2]
        val ch = if (sideways) rg[2] else rg[3]
        for (i in 0 until childCount) {
            getChildAt(i).measure(MeasureSpec.makeMeasureSpec(cw, MeasureSpec.EXACTLY), MeasureSpec.makeMeasureSpec(ch, MeasureSpec.EXACTLY))
        }
    }

    private fun regionFor(W: Int, H: Int): IntArray {
        if (!d.hasRegion || W <= 0 || H <= 0) return intArrayOf(0, 0, W, H)
        val sx = W / d.baseW.toFloat(); val sy = H / d.baseH.toFloat()
        val l = Math.round(d.x * sx); val t = Math.round(d.y * sy)
        val r = minOf(W, Math.round((d.x + d.w) * sx)); val b = minOf(H, Math.round((d.y + d.h) * sy))
        return intArrayOf(l, t, maxOf(1, r - l), maxOf(1, b - t))
    }

    override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) {
        val rg = regionFor(r - l, b - t)
        val cx = rg[0] + rg[2] / 2f; val cy = rg[1] + rg[3] / 2f
        for (i in 0 until childCount) {
            val c = getChildAt(i)
            val cw = c.measuredWidth; val ch = c.measuredHeight
            val left = Math.round(cx - cw / 2f); val top = Math.round(cy - ch / 2f)
            c.layout(left, top, left + cw, top + ch)
            c.pivotX = cw / 2f; c.pivotY = ch / 2f
            c.rotation = d.rotate.toFloat()
        }
    }
}

/** Khung căn chỉnh: viền, lưới, đường chéo, kích thước — để chỉnh vùng LED cho khớp. */
class LedTestPattern(ctx: Context, private val d: LedDisplay) : View(ctx) {
    private val p = Paint(Paint.ANTI_ALIAS_FLAG)

    override fun onDraw(c: Canvas) {
        val w = width.toFloat(); val h = height.toFloat()
        if (w <= 0 || h <= 0) return
        c.drawColor(Color.rgb(13, 37, 84))
        // dải màu ở trên để kiểm tra màu sắc
        val bars = intArrayOf(Color.WHITE, Color.YELLOW, Color.CYAN, Color.GREEN, Color.MAGENTA, Color.RED, Color.BLUE, Color.BLACK)
        val bw = w / bars.size
        p.style = Paint.Style.FILL
        bars.forEachIndexed { i, col -> p.color = col; c.drawRect(i * bw, 0f, (i + 1) * bw, h * 0.18f, p) }
        // lưới 8×4
        p.style = Paint.Style.STROKE; p.strokeWidth = 1f; p.color = Color.argb(110, 255, 255, 255)
        for (i in 1 until 8) c.drawLine(w * i / 8, 0f, w * i / 8, h, p)
        for (i in 1 until 4) c.drawLine(0f, h * i / 4, w, h * i / 4, p)
        // chéo + tâm
        p.color = Color.argb(160, 34, 201, 138)
        c.drawLine(0f, 0f, w, h, p); c.drawLine(w, 0f, 0f, h, p)
        c.drawCircle(w / 2, h / 2, minOf(w, h) * 0.3f, p)
        // viền ngoài 2 lớp: đỏ sát mép, vàng lùi vào → thấy ngay mép nào bị cắt
        p.strokeWidth = maxOf(2f, minOf(w, h) / 60f)
        p.color = Color.RED; c.drawRect(p.strokeWidth / 2, p.strokeWidth / 2, w - p.strokeWidth / 2, h - p.strokeWidth / 2, p)
        val k = p.strokeWidth * 2.5f
        p.color = Color.YELLOW; c.drawRect(k, k, w - k, h - k, p)
        // chữ: kích thước thật đang vẽ + cấu hình
        p.style = Paint.Style.FILL; p.color = Color.WHITE; p.textAlign = Paint.Align.CENTER
        p.textSize = maxOf(10f, minOf(w / 14f, h / 7f))
        c.drawText("${width}×${height}", w / 2, h * 0.52f, p)
        p.textSize *= 0.5f
        val cfg = if (d.hasRegion) "Vùng ${d.w}×${d.h} @ ${d.x},${d.y} / ${d.baseW}×${d.baseH}" else "Toàn màn hình"
        c.drawText(cfg, w / 2, h * 0.52f + p.textSize * 1.6f, p)
        c.drawText("Xoay ${d.rotate}° · ${d.fit}", w / 2, h * 0.52f + p.textSize * 3.0f, p)
        // mũi tên "trên" ở góc trên trái để biết hướng
        p.textAlign = Paint.Align.LEFT
        c.drawText("▲ TRÊN", k * 1.5f, h * 0.18f + p.textSize * 1.3f, p)
    }
}
