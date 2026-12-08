package com.xanh24.go.kiosk

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONObject

/** Trạng thái lưu trên máy. Không chứa bí mật: khoá ký nằm trong Android Keystore (DeviceKeys). */
class Prefs(ctx: Context) {
    private val sp: SharedPreferences = ctx.applicationContext.getSharedPreferences("x24go", Context.MODE_PRIVATE)

    var server: String
        get() = sp.getString("server", null) ?: BuildConfig.SERVER_URL
        set(v) = sp.edit().putString("server", v.trimEnd('/')).apply()

    /** Yêu cầu ghép nối đang chờ (mã 6 số hiện trên màn). */
    var pairId: String?
        get() = sp.getString("pair_id", null)
        set(v) = sp.edit().putString("pair_id", v).apply()

    var pairCode: String?
        get() = sp.getString("pair_code", null)
        set(v) = sp.edit().putString("pair_code", v).apply()

    var pairExpires: Long
        get() = sp.getLong("pair_exp", 0)
        set(v) = sp.edit().putLong("pair_exp", v).apply()

    /** Danh tính sau khi admin ghép nối. */
    var deviceUid: String?
        get() = sp.getString("device_uid", null)
        set(v) = sp.edit().putString("device_uid", v).apply()

    var configJson: String?
        get() = sp.getString("config", null)
        set(v) = sp.edit().putString("config", v).apply()

    var lastUpdateCheckDay: String?
        get() = sp.getString("upd_day", null)
        set(v) = sp.edit().putString("upd_day", v).apply()

    /** Phút ngẫu nhiên trong khung 2–4 giờ sáng, cố định cho từng máy để các màn không tải cùng lúc. */
    val updateMinute: Int
        get() {
            var m = sp.getInt("upd_min", -1)
            if (m < 0) {
                m = java.security.SecureRandom().nextInt(120)
                sp.edit().putInt("upd_min", m).apply()
            }
            return m
        }

    val paired: Boolean get() = deviceUid != null

    fun config(): JSONObject? = configJson?.let { runCatching { JSONObject(it) }.getOrNull() }

    fun profile(): String = config()?.optString("profile", "lcd") ?: "lcd"

    fun clearPairing() {
        sp.edit().remove("pair_id").remove("pair_code").remove("pair_exp").apply()
    }

    /** Huỷ danh tính (bị thu hồi hoặc kỹ thuật viên huỷ ghép). Khoá Keystore cũng bị xoá để tạo khoá mới. */
    fun resetIdentity() {
        sp.edit().remove("device_uid").remove("config").remove("pair_id").remove("pair_code").remove("pair_exp").apply()
    }
}
