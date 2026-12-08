package com.xanh24.go.kiosk

import android.app.Activity
import android.app.AlertDialog
import android.graphics.Color
import android.view.Gravity
import android.view.KeyEvent
import android.widget.Button
import android.widget.GridLayout
import android.widget.LinearLayout
import android.widget.TextView

/**
 * Bàn phím PIN cho Android box điều khiển bằng remote: các nút số chọn bằng mũi tên + OK,
 * hoặc bấm thẳng phím số trên remote. Không cần bàn phím ảo.
 */
object PinPad {
    fun show(act: Activity, onDone: (String) -> Unit) {
        val pin = StringBuilder()
        val shown = TextView(act).apply {
            textSize = 34f; gravity = Gravity.CENTER; setTextColor(Color.BLACK); text = "– – – – – –"
            setPadding(0, 16, 0, 16)
        }
        fun refresh() { shown.text = if (pin.isEmpty()) "– – – – – –" else "●".repeat(pin.length) }
        lateinit var dlg: AlertDialog
        val grid = GridLayout(act).apply { columnCount = 3; useDefaultMargins = true }
        val keys = listOf("1", "2", "3", "4", "5", "6", "7", "8", "9", "Xoá", "0", "OK")
        val buttons = keys.map { k ->
            Button(act).apply {
                text = k; textSize = 24f; isFocusable = true; isFocusableInTouchMode = true
                minWidth = 160; minHeight = 110
                setOnClickListener {
                    when (k) {
                        "Xoá" -> if (pin.isNotEmpty()) pin.setLength(pin.length - 1)
                        "OK" -> { dlg.dismiss(); onDone(pin.toString()); return@setOnClickListener }
                        else -> if (pin.length < 12) pin.append(k)
                    }
                    refresh()
                }
            }.also { grid.addView(it) }
        }
        val box = LinearLayout(act).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL
            setPadding(24, 8, 24, 8)
            addView(shown); addView(grid)
        }
        dlg = AlertDialog.Builder(act).setTitle("PIN menu kỹ thuật").setView(box).setNegativeButton("Huỷ", null).create()
        dlg.setOnKeyListener { _, code, ev ->
            if (ev.action != KeyEvent.ACTION_DOWN) return@setOnKeyListener false
            when (code) {
                in KeyEvent.KEYCODE_0..KeyEvent.KEYCODE_9 -> { if (pin.length < 12) pin.append(code - KeyEvent.KEYCODE_0); refresh(); true }
                KeyEvent.KEYCODE_DEL -> { if (pin.isNotEmpty()) pin.setLength(pin.length - 1); refresh(); true }
                else -> false
            }
        }
        dlg.show()
        buttons.first().requestFocus()
    }
}
