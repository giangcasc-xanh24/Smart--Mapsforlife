package com.xanh24.go.app

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Color
import android.graphics.Matrix
import android.widget.FrameLayout
import android.widget.ImageView

/** Ảnh khởi động: Mai với bản đồ AR trên tay trái, tay phải chỉ vào Địa điểm, Sự kiện, Ẩm thực. */
@SuppressLint("ViewConstructor")
class Welcome(ctx: Context) : FrameLayout(ctx) {
    init {
        isClickable = true // chạm trong lúc chào không rơi xuống trang phía dưới
        setBackgroundColor(Color.rgb(250, 240, 224))
        addView(Picture(ctx), LayoutParams(-1, -1))
    }

    /** Điện thoại dọc: phủ kín màn, cắt bớt trên dưới. Màn ngang, máy tính bảng: hiện trọn ảnh ở giữa để không mất Mai hay các ảnh nhỏ. */
    @SuppressLint("AppCompatCustomView")
    private class Picture(ctx: Context) : ImageView(ctx) {
        init { setImageResource(R.drawable.khoi_dong); scaleType = ScaleType.MATRIX }

        override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) {
            super.onLayout(changed, l, t, r, b)
            val iw = drawable.intrinsicWidth.toFloat(); val ih = drawable.intrinsicHeight.toFloat()
            val w = (r - l).toFloat(); val h = (b - t).toFloat()
            val cover = maxOf(w / iw, h / ih)
            val s = if (ih * cover * 0.8f <= h && iw * cover * 0.85f <= w) cover else minOf(w / iw, h / ih)
            imageMatrix = Matrix().apply {
                setScale(s, s)
                postTranslate((w - iw * s) / 2, if (ih * s > h) (h - ih * s) * 0.4f else (h - ih * s) / 2)
            }
        }
    }
}
