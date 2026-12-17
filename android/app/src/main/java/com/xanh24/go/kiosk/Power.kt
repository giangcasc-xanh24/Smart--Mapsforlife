package com.xanh24.go.kiosk

import android.app.AlarmManager
import android.app.PendingIntent
import android.app.admin.DevicePolicyManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import org.json.JSONArray
import org.json.JSONObject

/**
 * Hẹn giờ bật/tắt màn (server/device_power.py), đồng bộ hai chiều với trang quản trị.
 *
 * Lịch: {"on":true,"rules":[{"days":[1..7],"on":"07:00","off":"22:00"}],"hw":false,"rev":<ms>,"by":"…"}
 *  - Mỗi quy tắc là một khung BẬT; ngoài các khung là NGỦ. Giờ Việt Nam (UTC+7, không đổi giờ mùa hè), không phụ thuộc múi giờ máy.
 *  - Lịch dùng = bản có rev lớn hơn giữa bản máy chủ gửi (config.power) và bản kỹ thuật viên sửa trên máy (Menu kỹ thuật).
 *    Bản sửa trên máy được gửi lên máy chủ (POST /api/device/v1/power), mất mạng thì gửi lại ở các lần heartbeat sau.
 *
 * Android không cho ứng dụng thường tắt/bật nguồn thật. Cách "ngủ":
 *  - Device Owner: tắt màn hình bằng DevicePolicyManager.lockNow() (đèn nền tắt), đến giờ bật thì đánh thức + mở lại kiosk.
 *  - Chưa Device Owner: phủ màn đen, giảm độ sáng tối thiểu, bỏ giữ sáng màn (máy tự tắt màn theo cài đặt Android nếu có).
 *  - Cả hai: trang kiosk dừng quảng cáo (không tính lượt phát, không chụp ảnh giám sát).
 *  - Tuỳ chọn "hw": gửi thêm lệnh hẹn giờ nguồn kiểu bo mạch màn quảng cáo (android.intent.action.setpoweronoff).
 *    Chỉ một số bo mạch (chủ yếu bo Rockchip của màn quảng cáo) hiểu lệnh này; máy không hiểu thì bỏ qua, màn vẫn ngủ như trên.
 * Đánh thức đúng giờ: AlarmManager (chính xác nếu được phép) + kiểm tra lại ở mỗi heartbeat (≤ 1 phút).
 */
object Power {
    private const val SP = "x24go_power"
    private const val VN_OFFSET_MS = 7 * 3_600_000L
    private const val DAY_MS = 86_400_000L

    /** Màn đang trong giờ ngủ theo lịch (MainActivity đọc khi hiện lại). */
    @Volatile var asleep = false
        private set
    @Volatile var method = ""
        private set
    @Volatile var hwNote = ""
        private set
    /** MainActivity đăng ký để phủ / bỏ phủ màn đen và dừng / chạy trang. */
    @Volatile var onChange: ((Boolean) -> Unit)? = null

    private val main = Handler(Looper.getMainLooper())

    // ---------------------------------------------------------------- lịch
    private class Rule(val days: Set<Int>, val on: Int, val off: Int)

    private fun hm(s: String): Int? {
        val m = Regex("^([01]\\d|2[0-3]):([0-5]\\d)$").find(s.trim()) ?: return null
        return m.groupValues[1].toInt() * 60 + m.groupValues[2].toInt()
    }

    private fun rules(p: JSONObject?): List<Rule> {
        if (p == null || !p.optBoolean("on")) return emptyList()
        val arr = p.optJSONArray("rules") ?: return emptyList()
        val out = ArrayList<Rule>()
        for (i in 0 until arr.length()) {
            val r = arr.optJSONObject(i) ?: continue
            val d = r.optJSONArray("days") ?: continue
            val days = (0 until d.length()).map { d.optInt(it) }.filter { it in 1..7 }.toSet()
            val on = hm(r.optString("on")) ?: continue
            val off = hm(r.optString("off")) ?: continue
            if (days.isNotEmpty() && on != off) out.add(Rule(days, on, off))
        }
        return out
    }

    /** Thứ (1 = Thứ 2 … 7 = Chủ nhật) và phút trong ngày theo giờ Việt Nam. 01/01/1970 là Thứ 5. */
    private fun vn(t: Long): Pair<Int, Int> {
        val l = t + VN_OFFSET_MS
        val day = Math.floorDiv(l, DAY_MS)
        val dow = (Math.floorMod(day + 3, 7L) + 1).toInt()
        val min = (Math.floorMod(l, DAY_MS) / 60_000L).toInt()
        return dow to min
    }

    private fun onAt(rs: List<Rule>, t: Long): Boolean {
        if (rs.isEmpty()) return true // không có khung nào = luôn bật (không bao giờ tắt cả ngày vì cấu hình thiếu)
        val (dow, m) = vn(t)
        val prev = if (dow == 1) 7 else dow - 1
        return rs.any { r ->
            if (r.on < r.off) dow in r.days && m >= r.on && m < r.off
            else (dow in r.days && m >= r.on) || (prev in r.days && m < r.off)
        }
    }

    /** Lần đổi trạng thái kế tiếp (đầu phút), tìm trong 8 ngày tới; null = không bao giờ đổi. */
    private fun nextChange(rs: List<Rule>, t: Long): Long? {
        if (rs.isEmpty()) return null
        val cur = onAt(rs, t)
        var x = (t / 60_000L + 1) * 60_000L
        val end = t + 8 * DAY_MS
        while (x < end) {
            if (onAt(rs, x) != cur) return x
            x += 60_000L
        }
        return null
    }

    private fun fmt(t: Long): String {
        val l = t + VN_OFFSET_MS
        val (dow, m) = vn(t)
        val d = java.util.Calendar.getInstance(java.util.TimeZone.getTimeZone("UTC")).apply { timeInMillis = l }
        val names = arrayOf("", "T2", "T3", "T4", "T5", "T6", "T7", "CN")
        return "%s %02d:%02d %02d/%02d".format(names[dow], m / 60, m % 60, d.get(java.util.Calendar.DAY_OF_MONTH), d.get(java.util.Calendar.MONTH) + 1)
    }

    // ---------------------------------------------------------------- lịch dùng: máy chủ hay trên máy (rev lớn hơn)
    fun local(ctx: Context): JSONObject? =
        ctx.getSharedPreferences(SP, Context.MODE_PRIVATE).getString("local", null)?.let { runCatching { JSONObject(it) }.getOrNull() }

    fun effective(ctx: Context): JSONObject? {
        val srv = Prefs(ctx).config()?.optJSONObject("power")
        val loc = local(ctx)
        return when {
            srv == null -> loc
            loc == null -> srv
            loc.optLong("rev") > srv.optLong("rev") -> loc
            else -> srv
        }
    }

    fun pendingPush(ctx: Context): Boolean {
        val loc = local(ctx) ?: return false
        val srv = Prefs(ctx).config()?.optJSONObject("power")
        return loc.optLong("rev") > (srv?.optLong("rev") ?: 0L)
    }

    /** Kỹ thuật viên lưu lịch trên máy: hằng ngày bật [on] tắt [off] (HH:MM), hoặc tắt hẹn giờ. */
    fun saveLocal(ctx: Context, enabled: Boolean, on: String, off: String) {
        val cur = effective(ctx)
        val p = JSONObject().put("on", enabled).put("hw", cur?.optBoolean("hw") ?: false)
            .put("rules", JSONArray().put(JSONObject().put("days", JSONArray(listOf(1, 2, 3, 4, 5, 6, 7))).put("on", on).put("off", off)))
            .put("rev", System.currentTimeMillis()).put("by", "device")
        ctx.getSharedPreferences(SP, Context.MODE_PRIVATE).edit().putString("local", p.toString()).apply()
    }

    fun describe(p: JSONObject?): String {
        val rs = rules(p)
        if (rs.isEmpty()) return "Không hẹn giờ (luôn bật)"
        val names = arrayOf("", "T2", "T3", "T4", "T5", "T6", "T7", "CN")
        return rs.joinToString("\n") { r ->
            val d = if (r.days.size == 7) "Hằng ngày" else r.days.sorted().joinToString(", ") { names[it] }
            "$d: bật %02d:%02d, tắt %02d:%02d".format(r.on / 60, r.on % 60, r.off / 60, r.off % 60)
        }
    }

    /** Trạng thái gửi kèm heartbeat → admin thấy màn đã nhận lịch nào, đang bật hay ngủ. */
    fun report(ctx: Context): JSONObject {
        val p = effective(ctx)
        val o = JSONObject().put("rev", p?.optLong("rev") ?: 0L).put("state", if (asleep) "off" else "on")
            .put("src", if (p != null && p.optString("by") == "device") "device" else "admin")
        nextChange(rules(p), System.currentTimeMillis())?.let { o.put("next", (if (asleep) "bật " else "tắt ") + fmt(it)) }
        if (method.isNotEmpty()) o.put("method", method)
        if (hwNote.isNotEmpty()) o.put("hw", hwNote)
        val pm = ctx.getSystemService(Context.POWER_SERVICE) as PowerManager
        o.put("screen", if (pm.isInteractive) "on" else "off")
        if (ctx.getSharedPreferences(SP, Context.MODE_PRIVATE).getBoolean("lock_bad", false)) o.put("lock_bad", true)
        return o
    }

    // ---------------------------------------------------------------- áp dụng
    /** Gọi khi cấu hình đổi, mỗi heartbeat, lúc khởi động và khi chuông hẹn giờ reo. An toàn khi gọi nhiều lần. */
    fun apply(ctx: Context) {
        val app = ctx.applicationContext
        val p = effective(app)
        val rs = rules(p)
        val now = System.currentTimeMillis()
        val wantOn = onAt(rs, now)
        val dpm = app.getSystemService(Context.DEVICE_POLICY_SERVICE) as DevicePolicyManager
        val owner = dpm.isDeviceOwnerApp(app.packageName)
        schedule(app, nextChange(rs, now))
        if (p != null && p.optBoolean("hw") && rs.isNotEmpty()) boardSchedule(app, p, rs, now) else hwNote = ""
        val pm = app.getSystemService(Context.POWER_SERVICE) as PowerManager
        val sp = app.getSharedPreferences(SP, Context.MODE_PRIVATE)
        // Máy đã từng không bật lại được sau lockNow() → từ đó ngủ kiểu phủ đen (màn vẫn sáng nền nhưng chắc chắn bật lại được).
        val useLock = owner && !sp.getBoolean("lock_bad", false)
        if (wantOn == !asleep) {
            if (asleep && useLock) lockScreen(app, dpm) // vẫn trong giờ ngủ mà có người bật màn: tắt lại sau mỗi heartbeat
            if (!asleep && rs.isNotEmpty()) ensureAwake(app, pm, sp)
            return
        }
        asleep = !wantOn
        method = if (asleep) (if (useLock) "lock" else "overlay") else ""
        wakeTries = 0
        KioskService.logLater(app, "info", if (asleep) "power.sleep" else "power.wake",
            if (asleep) "Hết giờ bật theo lịch: màn ngủ" else "Đến giờ bật theo lịch: màn bật lại")
        main.post { onChange?.invoke(asleep) }
        if (asleep) {
            if (useLock) main.postDelayed({ if (asleep) lockScreen(app, dpm) }, 1500) // để trang kịp dừng quảng cáo
        } else wake(app)
    }

    @Volatile private var wakeTries = 0

    /** Màn tối thật (đèn nền) dù đang trong giờ bật. Báo lên trang quản trị qua heartbeat. */
    @Volatile var screenDark = false
        private set

    /**
     * Trong giờ bật mà màn vẫn tối (đánh thức không ăn, hoặc ai đó tắt màn): thử bật lại ở mỗi heartbeat.
     * Sau 3 lần không được: ghi nhật ký, đánh dấu lockNow() không dùng được trên máy này → các đêm sau ngủ kiểu phủ đen.
     */
    private fun ensureAwake(ctx: Context, pm: PowerManager, sp: android.content.SharedPreferences) {
        screenDark = !pm.isInteractive
        if (!screenDark) {
            if (wakeTries > 0) KioskService.logLater(ctx, "info", "power.wake_ok", "Màn đã sáng lại sau ${wakeTries} lần thử")
            wakeTries = 0
            return
        }
        wakeTries++
        if (wakeTries == 3) {
            sp.edit().putBoolean("lock_bad", true).apply()
            KioskService.logLater(ctx, "warn", "power.wake_fail",
                "Đến giờ bật nhưng màn vẫn tối sau 3 lần đánh thức. Từ nay màn ngủ kiểu phủ đen (không tắt đèn nền)")
        }
        if (wakeTries <= 10) wake(ctx)
    }

    private fun lockScreen(ctx: Context, dpm: DevicePolicyManager) {
        val pm = ctx.getSystemService(Context.POWER_SERVICE) as PowerManager
        if (!pm.isInteractive) return
        runCatching { dpm.lockNow() }.onFailure { KioskService.logLater(ctx, "warn", "power.lock", it.javaClass.simpleName) }
    }

    @Suppress("DEPRECATION")
    private fun wake(ctx: Context) {
        val pm = ctx.getSystemService(Context.POWER_SERVICE) as PowerManager
        runCatching {
            val wl = pm.newWakeLock(PowerManager.FULL_WAKE_LOCK or PowerManager.ACQUIRE_CAUSES_WAKEUP or PowerManager.ON_AFTER_RELEASE, "x24go:wake")
            wl.acquire(10_000L)
        }
        // Activity có turnScreenOn: cách bật màn chắc chắn hơn wakelock (WakeActivity tự mở lại MainActivity).
        runCatching { ctx.startActivity(Intent(ctx, WakeActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
            .onFailure { runCatching { ctx.startActivity(Intent(ctx, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } }
    }

    private fun schedule(ctx: Context, at: Long?) {
        val am = ctx.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val pi = PendingIntent.getBroadcast(ctx, 7, Intent(ctx, PowerReceiver::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        am.cancel(pi)
        if (at == null) return
        val t = at + 2_000L
        runCatching {
            val exact = Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms()
            when {
                exact && Build.VERSION.SDK_INT >= 23 -> am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, t, pi)
                Build.VERSION.SDK_INT >= 23 -> am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, t, pi)
                else -> am.setExact(AlarmManager.RTC_WAKEUP, t, pi)
            }
        }.onFailure { KioskService.logLater(ctx, "warn", "power.alarm", it.javaClass.simpleName) }
    }

    /**
     * Lệnh hẹn giờ nguồn kiểu bo mạch màn quảng cáo: timeoff = lần tắt kế tiếp, timeon = lần bật sau đó ([năm, tháng, ngày, giờ, phút]).
     * Gửi lại khi lịch đổi hoặc khi mốc tắt kế tiếp đã qua. Không có cách nào biết bo mạch có nhận hay không → báo "đã gửi".
     */
    private fun boardSchedule(ctx: Context, p: JSONObject, rs: List<Rule>, now: Long) {
        val sp = ctx.getSharedPreferences(SP, Context.MODE_PRIVATE)
        var offAt = nextChange(rs, now) ?: return
        if (!onAt(rs, now)) { // đang ngủ: lần tắt kế tiếp là sau lần bật tới
            offAt = nextChange(rs, offAt) ?: return
        }
        val onAt2 = nextChange(rs, offAt) ?: return
        val key = "${p.optLong("rev")}:$offAt"
        if (sp.getString("hw_sent", "") == key) { hwNote = sp.getString("hw_note", "") ?: ""; return }
        fun arr(t: Long): IntArray {
            val c = java.util.Calendar.getInstance(java.util.TimeZone.getTimeZone("UTC")).apply { timeInMillis = t + VN_OFFSET_MS }
            return intArrayOf(c.get(java.util.Calendar.YEAR), c.get(java.util.Calendar.MONTH) + 1, c.get(java.util.Calendar.DAY_OF_MONTH),
                c.get(java.util.Calendar.HOUR_OF_DAY), c.get(java.util.Calendar.MINUTE))
        }
        runCatching {
            ctx.sendBroadcast(Intent("android.intent.action.setpoweronoff")
                .putExtra("timeon", arr(onAt2)).putExtra("timeoff", arr(offAt)).putExtra("enable", true))
            hwNote = "đã gửi lệnh tắt ${fmt(offAt)}, bật ${fmt(onAt2)}"
            sp.edit().putString("hw_sent", key).putString("hw_note", hwNote).apply()
            KioskService.logLater(ctx, "info", "power.hw", "Gửi lệnh hẹn giờ nguồn cho bo mạch: $hwNote")
        }.onFailure { hwNote = "lỗi gửi: ${it.javaClass.simpleName}" }
    }
}

/** Chuông hẹn giờ bật/tắt reo: áp dụng lại lịch (và hẹn chuông kế tiếp). */
class PowerReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        Power.apply(context)
    }
}
