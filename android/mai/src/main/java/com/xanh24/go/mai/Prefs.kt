package com.xanh24.go.mai

import android.content.Context

/** Những gì máy nhớ. Khoá máy (key) là thứ thay cho đăng nhập: chỉ nằm trong bộ nhớ riêng của app, không sao lưu ra ngoài. */
class Prefs(ctx: Context) {
    private val p = ctx.applicationContext.getSharedPreferences("mai", Context.MODE_PRIVATE)

    var key: String
        get() = p.getString("key", "") ?: ""
        set(v) = p.edit().putString("key", v).apply()

    /** Máy riêng cho Mai: tự mở khi bật máy, giữ màn sáng, là màn hình chính. */
    var dedicated: Boolean
        get() = p.getBoolean("dedicated", false)
        set(v) = p.edit().putBoolean("dedicated", v).apply()

    /** Khoá các ứng dụng khác bằng tính năng ghim màn hình của Android (máy không phải Device Owner). */
    var pin: Boolean
        get() = p.getBoolean("pin", false)
        set(v) = p.edit().putBoolean("pin", v).apply()

    /** Độ nhạy câu gọi "Mai ơi", 1 (khó nhầm) đến 5 (dễ thưa). */
    var sens: Int
        get() = p.getInt("sens", 3)
        set(v) = p.edit().putInt("sens", v.coerceIn(1, 5)).apply()

    /** Nghe "Mai ơi" cả khi điện thoại tắt màn hình (điện thoại thường). Tắt đi thì chỉ nghe lúc màn sáng hoặc đang cắm sạc. */
    var always: Boolean
        get() = p.getBoolean("always", true)
        set(v) = p.edit().putBoolean("always", v).apply()

    var updateAt: Long
        get() = p.getLong("update_at", 0)
        set(v) = p.edit().putLong("update_at", v).apply()
}
