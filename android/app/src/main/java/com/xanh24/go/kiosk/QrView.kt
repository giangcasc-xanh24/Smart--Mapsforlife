package com.xanh24.go.kiosk

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.view.View
import org.json.JSONArray

/** Vẽ mã QR từ ma trận máy chủ gửi (mỗi dòng là chuỗi "0/1"), không cần thư viện QR trong app. */
class QrView(ctx: Context, private val rows: List<String>) : View(ctx) {
    private val dark = Paint().apply { color = Color.BLACK; isAntiAlias = false }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        if (rows.isEmpty()) return
        val n = rows.size + 8 // 4 ô viền trắng mỗi bên
        val side = minOf(width, height).toFloat()
        val cell = side / n
        val ox = (width - side) / 2f
        val oy = (height - side) / 2f
        canvas.drawColor(Color.TRANSPARENT)
        val bg = Paint().apply { color = Color.WHITE }
        canvas.drawRect(ox, oy, ox + side, oy + side, bg)
        rows.forEachIndexed { y, row ->
            row.forEachIndexed { x, ch ->
                if (ch == '1') {
                    val l = ox + (x + 4) * cell
                    val t = oy + (y + 4) * cell
                    canvas.drawRect(l, t, l + cell + 0.5f, t + cell + 0.5f, dark)
                }
            }
        }
    }

    companion object {
        fun parse(a: JSONArray?): List<String> {
            if (a == null) return emptyList()
            return (0 until a.length()).map { a.optString(it) }.filter { r -> r.isNotEmpty() && r.all { it == '0' || it == '1' } }
        }
    }
}
