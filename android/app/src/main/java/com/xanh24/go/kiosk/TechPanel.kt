package com.xanh24.go.kiosk

import android.app.Activity
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.CheckBox
import android.widget.FrameLayout
import android.widget.GridLayout
import android.widget.LinearLayout
import android.widget.NumberPicker
import android.widget.ScrollView
import android.widget.TextView

/**
 * Hộp thoại của menu kỹ thuật vẽ ngay trong cửa sổ app, xoay theo chiều nội dung trang kiosk.
 *
 * Trên OP-01 cửa sổ Android nằm ngang (tấm nền gắn dọc), trang tự xoay 90° bằng CSS. AlertDialog / TimePickerDialog /
 * bàn phím Android luôn hiện theo chiều cửa sổ nên nằm nghiêng và bàn phím che nửa màn. Ở đây mọi hộp thoại là View
 * xoay bằng View.rotation (Android tự đổi toạ độ chạm), nhập PIN bằng bàn phím số riêng, không dùng EditText → không
 * bao giờ bật bàn phím Android.
 */
class TechPanel(private val act: Activity, private val rotation: () -> Int) {
    private var layer: FrameLayout? = null
    private var toastView: View? = null
    private val dp = act.resources.displayMetrics.density

    val showing: Boolean get() = layer != null

    private fun px(v: Int) = (v * dp).toInt()

    private fun rot(): Int = rotation().let { if (it in setOf(0, 90, 180, 270)) it else 0 }

    /** Khung phủ toàn màn, bên trong là một khung đã xoay đúng chiều nội dung. */
    private fun frame(dim: Boolean, onOutside: (() -> Unit)?): Pair<FrameLayout, FrameLayout> {
        val decor = act.window.decorView as ViewGroup
        val w = decor.width.coerceAtLeast(1)
        val h = decor.height.coerceAtLeast(1)
        val r = rot()
        val side = r == 90 || r == 270
        val outer = FrameLayout(act).apply {
            if (dim) setBackgroundColor(0x99000000.toInt())
            isClickable = dim
            if (onOutside != null) setOnClickListener { onOutside() }
        }
        val inner = FrameLayout(act).apply {
            layoutParams = FrameLayout.LayoutParams(if (side) h else w, if (side) w else h, Gravity.CENTER)
            this.rotation = r.toFloat()
        }
        outer.addView(inner)
        act.addContentView(outer, ViewGroup.LayoutParams(-1, -1))
        return outer to inner
    }

    private fun card(inner: FrameLayout, title: String, body: View, buttons: List<Pair<String, () -> Unit>>) {
        val frameW = (inner.layoutParams as FrameLayout.LayoutParams).width
        val frameH = (inner.layoutParams as FrameLayout.LayoutParams).height
        val c = LinearLayout(act).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(px(24), px(20), px(24), px(12))
            background = GradientDrawable().apply { setColor(Color.WHITE); cornerRadius = px(18).toFloat() }
            isClickable = true // chạm trong hộp không đóng hộp
            elevation = px(12).toFloat()
        }
        c.addView(TextView(act).apply {
            text = title; textSize = 22f; setTypeface(typeface, Typeface.BOLD); setTextColor(0xFF0F1E2E.toInt())
            setPadding(0, 0, 0, px(12))
        })
        val scroll = ScrollView(act).apply { addView(body) }
        c.addView(scroll, LinearLayout.LayoutParams(-1, -2))
        if (buttons.isNotEmpty()) {
            val row = LinearLayout(act).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.END; setPadding(0, px(8), 0, 0) }
            buttons.forEach { (label, fn) ->
                row.addView(Button(act).apply {
                    text = label; textSize = 18f; isAllCaps = false; minWidth = px(110)
                    setOnClickListener { fn() }
                })
            }
            c.addView(row)
        }
        // Thẻ không cao quá 86% khung; nội dung dài thì cuộn trong ScrollView ở giữa.
        val cw = minOf((frameW * 0.86f).toInt(), px(560))
        val lp = FrameLayout.LayoutParams(cw, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER)
        c.measure(View.MeasureSpec.makeMeasureSpec(cw, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED))
        val maxH = (frameH * 0.86f).toInt()
        if (c.measuredHeight > maxH) {
            lp.height = maxH
            scroll.layoutParams = LinearLayout.LayoutParams(-1, 0, 1f)
        }
        inner.addView(c, lp)
    }

    fun close() {
        layer?.let { (it.parent as? ViewGroup)?.removeView(it) }
        layer = null
    }

    /** Mở hộp mới (đóng hộp cũ). [buttons] tự đóng hộp trước khi chạy, trừ khi hàm trả về false qua [keepOpen]. */
    fun show(title: String, body: View, buttons: List<Pair<String, () -> Unit>> = listOf("Đóng" to {}), keepOpen: Set<String> = emptySet()) {
        close()
        val (outer, inner) = frame(dim = true) { close() }
        card(inner, title, body, buttons.map { (l, fn) -> l to { if (l !in keepOpen) close(); fn() } })
        layer = outer
    }

    fun message(title: String, text: String, buttons: List<Pair<String, () -> Unit>> = listOf("Đóng" to {})) =
        show(title, label(text, 18f), buttons)

    fun list(title: String, items: List<Pair<String, () -> Unit>>) {
        val box = LinearLayout(act).apply { orientation = LinearLayout.VERTICAL }
        items.forEach { (l, fn) ->
            box.addView(TextView(act).apply {
                text = l; textSize = 20f; setTextColor(0xFF0F1E2E.toInt())
                setPadding(px(8), px(14), px(8), px(14))
                isClickable = true; isFocusable = true
                background = android.util.TypedValue().let { tv ->
                    act.theme.resolveAttribute(android.R.attr.selectableItemBackground, tv, true)
                    act.getDrawable(tv.resourceId)
                }
                setOnClickListener { close(); fn() }
            })
        }
        show(title, box, listOf("Đóng" to {}))
    }

    /** Nhập PIN bằng bàn phím số vẽ sẵn (không dùng bàn phím Android). */
    fun pin(title: String, onDone: (String) -> Unit) {
        val pin = StringBuilder()
        val shown = label("– – – – – –", 32f).apply { gravity = Gravity.CENTER; setPadding(0, px(4), 0, px(12)) }
        fun refresh() { shown.text = if (pin.isEmpty()) "– – – – – –" else "●".repeat(pin.length) }
        val grid = GridLayout(act).apply { columnCount = 3 }
        listOf("1", "2", "3", "4", "5", "6", "7", "8", "9", "Xoá", "0", "Mở").forEach { k ->
            grid.addView(Button(act).apply {
                text = k; textSize = 24f; isAllCaps = false
                setOnClickListener {
                    when (k) {
                        "Xoá" -> if (pin.isNotEmpty()) pin.setLength(pin.length - 1)
                        "Mở" -> { close(); onDone(pin.toString()); return@setOnClickListener }
                        else -> if (pin.length < 12) pin.append(k)
                    }
                    refresh()
                }
            }, GridLayout.LayoutParams(GridLayout.spec(GridLayout.UNDEFINED, 1f), GridLayout.spec(GridLayout.UNDEFINED, 1f)).apply {
                width = 0; height = px(68); setMargins(px(4), px(4), px(4), px(4))
            })
        }
        val box = LinearLayout(act).apply {
            orientation = LinearLayout.VERTICAL
            addView(shown, LinearLayout.LayoutParams(-1, -2))
            addView(grid, LinearLayout.LayoutParams(-1, -2))
        }
        show(title, box, listOf("Huỷ" to {}))
    }

    /** Chọn giờ:phút bằng hai bánh xe số (không mở ô nhập chữ). */
    fun timeRow(caption: String, value: String, onChange: () -> Unit = {}): Pair<View, () -> String> {
        val p = value.split(":")
        fun wheel(max: Int, v: Int) = NumberPicker(act).apply {
            minValue = 0; maxValue = max
            displayedValues = Array(max + 1) { "%02d".format(it) }
            this.value = v.coerceIn(0, max)
            setOnValueChangedListener { _, _, _ -> onChange() }
            wrapSelectorWheel = true
            descendantFocusability = ViewGroup.FOCUS_BLOCK_DESCENDANTS // chặn ô sửa số → không bật bàn phím
        }
        val hh = wheel(23, p.getOrNull(0)?.toIntOrNull() ?: 7)
        val mm = wheel(59, p.getOrNull(1)?.toIntOrNull() ?: 0)
        val row = LinearLayout(act).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            addView(label(caption, 18f), LinearLayout.LayoutParams(0, -2, 1f))
            addView(hh); addView(label(" : ", 22f)); addView(mm)
        }
        return row to { "%02d:%02d".format(hh.value, mm.value) }
    }

    fun label(text: String, size: Float) = TextView(act).apply { this.text = text; textSize = size; setTextColor(0xFF22313F.toInt()) }

    fun check(text: String, checked: Boolean) = CheckBox(act).apply { this.text = text; textSize = 18f; isChecked = checked; setTextColor(0xFF22313F.toInt()) }

    /** Thông báo ngắn, xoay đúng chiều, tự tắt sau 3,5 giây (Toast của Android nằm theo chiều cửa sổ). */
    fun toast(text: String) {
        toastView?.let { (it.parent as? ViewGroup)?.removeView(it) }
        val (outer, inner) = frame(dim = false, onOutside = null)
        outer.isClickable = false; outer.isFocusable = false
        val t = TextView(act).apply {
            this.text = text; textSize = 18f; setTextColor(Color.WHITE)
            setPadding(px(20), px(12), px(20), px(12))
            background = GradientDrawable().apply { setColor(0xE60F1E2E.toInt()); cornerRadius = px(22).toFloat() }
        }
        inner.addView(t, FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL).apply { bottomMargin = px(64) })
        toastView = outer
        outer.postDelayed({ if (toastView === outer) { (outer.parent as? ViewGroup)?.removeView(outer); toastView = null } }, 3500)
    }
}
