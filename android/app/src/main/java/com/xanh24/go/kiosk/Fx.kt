package com.xanh24.go.kiosk

import android.view.View
import android.view.animation.PathInterpolator

/**
 * Hiệu ứng chuyển cảnh giữa hai quảng cáo, chọn ngẫu nhiên mỗi lần (không lặp lại kiểu vừa dùng).
 * Cảnh mới nằm trên, vào cùng lúc cảnh cũ ra → không có khoảng đen hay giật cục.
 * Cùng bộ kiểu với trang kiosk web (web/sb/kiosk.html, map.css): mờ dần, trượt ngang/dọc, phóng to/thu nhỏ, lật, đẩy.
 */
object Fx {
    private val KINDS = listOf("fade", "slideL", "slideU", "zoomIn", "zoomOut", "flip", "push", "drop")
    private const val DUR = 900L
    private val EASE = PathInterpolator(0.4f, 0f, 0.2f, 1f)
    private var last = ""

    fun pick(): String {
        var k: String
        do { k = KINDS.random() } while (k == last)
        last = k
        return k
    }

    /** Đưa [nv] vào, đẩy [old] ra; xong thì gọi [done] (bỏ cảnh cũ). Không có cảnh cũ: chỉ hiện dần. */
    fun run(parent: View, nv: View, old: List<View>, done: () -> Unit) {
        val w = parent.width.coerceAtLeast(1).toFloat()
        val h = parent.height.coerceAtLeast(1).toFloat()
        old.forEach { it.animate().cancel() }
        reset(nv)
        if (old.isEmpty()) {
            nv.alpha = 0f
            nv.animate().alpha(1f).setDuration(400).withEndAction(done).start()
            return
        }
        fun outAnim(a: (View) -> Unit) = old.forEach { o -> o.animate().setDuration(DUR).setInterpolator(EASE); a(o); o.animate().start() }
        val inA = nv.animate().setDuration(DUR).setInterpolator(EASE)
        when (pick()) {
            "fade" -> { nv.alpha = 0f; inA.alpha(1f); outAnim { it.animate().alpha(0f) } }
            "slideL" -> { nv.translationX = w; inA.translationX(0f); outAnim { it.animate().translationX(-w * .35f).alpha(.4f) } }
            "slideU" -> { nv.translationY = h; inA.translationY(0f); outAnim { it.animate().translationY(-h * .35f).alpha(.4f) } }
            "zoomIn" -> { nv.alpha = 0f; nv.scaleX = 1.18f; nv.scaleY = 1.18f; inA.alpha(1f).scaleX(1f).scaleY(1f); outAnim { it.animate().alpha(0f).scaleX(.9f).scaleY(.9f) } }
            "zoomOut" -> { nv.alpha = 0f; nv.scaleX = .82f; nv.scaleY = .82f; inA.alpha(1f).scaleX(1f).scaleY(1f); outAnim { it.animate().alpha(0f).scaleX(1.12f).scaleY(1.12f) } }
            "flip" -> {
                val cam = 8000 * parent.resources.displayMetrics.density
                nv.cameraDistance = cam; nv.alpha = 0f; nv.rotationY = 70f; inA.alpha(1f).rotationY(0f)
                outAnim { it.cameraDistance = cam; it.animate().alpha(0f).rotationY(-70f) }
            }
            "push" -> { nv.translationX = -w; inA.translationX(0f); outAnim { it.animate().translationX(w) } }
            else -> { nv.alpha = 0f; nv.translationY = -h * .25f; inA.alpha(1f).translationY(0f); outAnim { it.animate().alpha(0f).scaleX(.94f).scaleY(.94f) } }
        }
        inA.withEndAction(done).start()
    }

    fun reset(v: View) {
        v.animate().cancel()
        v.alpha = 1f; v.translationX = 0f; v.translationY = 0f; v.scaleX = 1f; v.scaleY = 1f; v.rotationY = 0f
    }
}
