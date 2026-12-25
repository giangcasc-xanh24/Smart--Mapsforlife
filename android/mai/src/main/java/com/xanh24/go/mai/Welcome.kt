package com.xanh24.go.mai

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.View
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView

/** Hình chào lúc mở app: Mai đứng trên điện thoại trò chuyện với bà (một khung hình của video 3D Mai tự giới thiệu). */
@SuppressLint("ViewConstructor")
class Welcome(ctx: Context) : FrameLayout(ctx) {
    init {
        val d = resources.displayMetrics.density
        isClickable = true // chạm trong lúc chào không rơi xuống nút phía dưới
        setBackgroundColor(Color.rgb(42, 58, 51))
        addView(Picture(ctx), LayoutParams(-1, -1))
        addView(View(ctx).apply { background = GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, intArrayOf(Color.TRANSPARENT, Color.argb(225, 12, 22, 18))) },
            LayoutParams(-1, (300 * d).toInt(), Gravity.BOTTOM))
        addView(LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding((24 * d).toInt(), 0, (24 * d).toInt(), (52 * d).toInt())
            addView(line("Xanh24 Go!\nCho ông bà", 38f, true))
            addView(line("Gọi “Mai ơi” là có Mai đây ạ", 23f, false).apply { setPadding(0, (6 * d).toInt(), 0, 0) })
        }, LayoutParams(-1, -2, Gravity.BOTTOM))
    }

    private fun line(s: String, size: Float, bold: Boolean) = TextView(context).apply {
        text = s; textSize = size; setTextColor(Color.WHITE); gravity = Gravity.CENTER
        if (bold) typeface = Typeface.DEFAULT_BOLD
    }

    /** Phủ kín màn hình. Màn ngang thì giữ phần có hai khuôn mặt, không cắt đều trên dưới. */
    @SuppressLint("AppCompatCustomView")
    private class Picture(ctx: Context) : ImageView(ctx) {
        init { setImageResource(R.drawable.chao); scaleType = ScaleType.MATRIX }

        override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) {
            super.onLayout(changed, l, t, r, b)
            val iw = drawable.intrinsicWidth.toFloat(); val ih = drawable.intrinsicHeight.toFloat()
            val w = (r - l).toFloat(); val h = (b - t).toFloat()
            val s = maxOf(w / iw, h / ih)
            imageMatrix = Matrix().apply {
                setScale(s, s)
                postTranslate((w - iw * s) / 2, (h / 2 - ih * s * 0.45f).coerceIn(h - ih * s, 0f))
            }
        }
    }
}
