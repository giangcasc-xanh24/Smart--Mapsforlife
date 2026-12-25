package com.xanh24.go.app

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.Message
import android.os.Messenger
import android.util.Base64
import android.util.Log
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.KeyFactory
import java.security.KeyPairGenerator
import java.security.PrivateKey
import java.security.PublicKey
import java.security.SecureRandom
import java.security.interfaces.ECKey
import java.security.interfaces.ECPublicKey
import java.security.spec.ECGenParameterSpec
import java.security.spec.ECPoint
import java.security.spec.ECPublicKeySpec
import java.security.spec.PKCS8EncodedKeySpec
import java.math.BigInteger
import javax.crypto.Cipher
import javax.crypto.KeyAgreement
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/**
 * Thông báo tin nhắn, cuộc gọi ngay trong app (Giang 26/12/2026). WebView không có thông báo đẩy như Chrome nên app tự đăng ký với dịch vụ Google Play
 * trên máy bằng khoá VAPID của Xanh24, đúng kiểu Web Push mà máy chủ đang gửi cho trình duyệt (server/x24_push.py): không cần dự án Firebase, máy chủ không phải đổi gì.
 * Cách đăng ký theo thư viện embedded-fcm-distributor của UnifiedPush (Apache-2.0). Máy không có dịch vụ Google thì trang báo rõ và chỉ báo tin khi app đang mở.
 */
object Push {
    private const val GMS = "com.google.android.gms"
    private const val CHANNEL = "x24"
    private const val CH_MSG = "tin"
    private const val CH_CALL = "goi-den"
    private const val ID = 20
    private fun prefs(c: Context) = c.getSharedPreferences("push", Context.MODE_PRIVATE)
    private fun b64(b: ByteArray) = Base64.encodeToString(b, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)
    private fun unb64(s: String) = Base64.decode(s, Base64.URL_SAFE)
    private fun notes(c: Context) = c.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager

    /** ok: được hiện thông báo · ask: hỏi được · denied: người dùng đã tắt trong Cài đặt. */
    fun allowed(c: MainActivity): String = when {
        Build.VERSION.SDK_INT >= 33 && c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED ->
            if (prefs(c).getBoolean("asked", false) && !c.shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS)) "denied" else "ask"
        notes(c).areNotificationsEnabled() -> "ok"
        else -> "denied"
    }

    fun asked(c: Context) { prefs(c).edit().putBoolean("asked", true).apply() }

    /** Địa chỉ nhận tin của máy này, đúng dạng PushSubscription.toJSON() của trình duyệt; chưa đăng ký thì null. */
    fun sub(c: Context): JSONObject? {
        val p = prefs(c)
        val t = p.getString("token", null) ?: return null
        val pub = p.getString("pub", null) ?: return null
        return JSONObject().put("endpoint", "https://fcm.googleapis.com/fcm/send/$t").put("vapid", p.getString("vapid", ""))
            .put("keys", JSONObject().put("p256dh", pub).put("auth", p.getString("auth", "")))
    }

    /** Đăng ký nhận tin; done chạy ở luồng chính, nhận câu lỗi hoặc null khi xong. */
    fun join(c: Context, vapid: String, done: (String?) -> Unit) {
        val p = prefs(c)
        if (p.getString("token", null) != null && p.getString("vapid", "") == vapid) return done(null)
        if (runCatching { c.packageManager.getPackageInfo(GMS, 0) }.isFailure) return done("Máy này không có dịch vụ của Google nên app chỉ báo tin khi đang mở.")
        if (p.getString("priv", null) == null) {
            val k = KeyPairGenerator.getInstance("EC").apply { initialize(ECGenParameterSpec("secp256r1")) }.generateKeyPair()
            p.edit().putString("priv", b64(k.private.encoded)).putString("pub", b64(WebPush.point(k.public as ECPublicKey)))
                .putString("auth", b64(ByteArray(16).also { SecureRandom().nextBytes(it) })).apply()
        }
        gms(c, 1, false, Bundle().apply {
            putString("scope", "GCM"); putString("sender", vapid); putString("subscription", vapid); putString("X-subscription", vapid)
            putString("subtype", "wp:$CHANNEL"); putString("X-subtype", "wp:$CHANNEL"); putString("kid", "0:$CHANNEL")
        }) { r ->
            val t = r?.getString("registration_id")?.let(::tokenOf)
            if (t != null) p.edit().putString("token", t).putString("vapid", vapid).apply() else Log.w("Xanh24", "push: ${r?.getString("error") ?: "không trả lời"}")
            done(if (t != null) null else "Chưa nối được với dịch vụ thông báo của Google. Bạn kiểm tra mạng rồi thử lại nhé.")
        }
    }

    /** "KID:TOKEN" hoặc "|ID|KID:TOKEN"; TOKEN có thể chứa dấu hai chấm. */
    fun tokenOf(reg: String) = reg.split(':', limit = 3).getOrNull(2)?.takeIf { it.isNotEmpty() && it.all { ch -> ch.isLetterOrDigit() || ch in "-_:." } }

    fun leave(c: Context) {
        prefs(c).edit().remove("token").apply() // máy chủ đã xoá địa chỉ; khoá giữ lại để lần sau bật nhanh
        notes(c).cancelAll(ID)
    }

    private fun NotificationManager.cancelAll(id: Int) { activeNotifications.forEach { if (it.id == id) cancel(it.tag, id) } }

    /** Đã đọc: gỡ thông báo của cuộc trò chuyện đó (room 0: gỡ tin chung, trừ cuộc trò chuyện và cuộc gọi). */
    fun clear(c: Context, room: Int) {
        val n = notes(c)
        n.activeNotifications.filter { it.id == ID && if (room > 0) it.tag == "room-$room" else !it.tag.orEmpty().startsWith("room-") && !it.tag.orEmpty().startsWith("call-") }.forEach { n.cancel(it.tag, ID) }
    }

    // ---------------------------------------------------------------- nói chuyện với dịch vụ Google Play
    private fun gms(c: Context, what: Int, oneWay: Boolean, data: Bundle, done: (Bundle?) -> Unit) {
        val app = c.applicationContext
        val ui = Handler(Looper.getMainLooper())
        var link: ServiceConnection? = null
        var over = false
        fun end(r: Bundle?) { if (!over) { over = true; link?.let { l -> runCatching { app.unbindService(l) } }; done(r) } }
        val back = Messenger(object : Handler(Looper.getMainLooper()) { override fun handleMessage(m: Message) { end(m.data?.takeIf { !it.getBoolean("unsupported") }?.let { it.getBundle("data") ?: it }) } })
        link = object : ServiceConnection {
            override fun onServiceConnected(n: ComponentName, b: IBinder) {
                runCatching {
                    Messenger(b).send(Message.obtain().also { m ->
                        m.what = what; m.arg1 = 1; m.replyTo = back
                        m.data = Bundle().apply { putBoolean("oneWay", oneWay); putString("pkg", app.packageName); putBundle("data", data) }
                    })
                }.onFailure { end(null) }
            }
            override fun onServiceDisconnected(n: ComponentName) = end(null)
            override fun onNullBinding(n: ComponentName) = end(null)
        }
        if (!runCatching { app.bindService(Intent("com.google.android.c2dm.intent.REGISTER").setPackage(GMS), link, Context.BIND_AUTO_CREATE) }.getOrDefault(false)) return end(null)
        ui.postDelayed({ end(null) }, 10_000)
    }

    fun ack(c: Context, i: Intent) {
        val id = i.getStringExtra("google.message_id") ?: return
        val x = Bundle().apply { putString("google.message_id", id); i.extras?.let { if (it.containsKey("google.product_id")) putInt("google.product_id", it.getInt("google.product_id")) } }
        gms(c, 2, true, Bundle(x).apply { putBoolean("supports_message_handled", true) }) {}
        @Suppress("DEPRECATION")
        if ((runCatching { c.packageManager.getPackageInfo(GMS, 0).versionCode }.getOrDefault(0)) >= 233700000) gms(c, 3, true, x) {}
    }

    fun renewed(c: Context, reg: String) { tokenOf(reg)?.let { t -> if (t != c.packageName && prefs(c).contains("token")) prefs(c).edit().putString("token", t).apply() } }

    // ---------------------------------------------------------------- có tin
    fun got(c: Context, raw: ByteArray) {
        val p = prefs(c)
        if (!p.contains("token")) return
        val d = runCatching {
            JSONObject(String(WebPush.open(raw, KeyFactory.getInstance("EC").generatePrivate(PKCS8EncodedKeySpec(unb64(p.getString("priv", "")!!))), unb64(p.getString("pub", "")!!), unb64(p.getString("auth", "")!!))))
        }.getOrElse { Log.w("Xanh24", "push: $it"); return }
        val main = MainActivity.live
        if (d.has("test")) main?.pushGot(d) {}
        else if (!d.has("stop") && MainActivity.front && main != null) return main.pushGot(d) { ok -> if (!ok) show(c, d) } // app đang mở: trang tự báo, tự đổ chuông
        show(c, d)
    }

    private fun show(c: Context, d: JSONObject) {
        val n = notes(c)
        val tag = d.optString("g").ifEmpty { "x24" }
        if (d.has("stop")) { n.cancel(tag, ID); return } // đã nghe hoặc đã từ chối ở máy khác
        val call = d.optInt("call")
        val ch = if (call > 0) CH_CALL else CH_MSG
        val ring = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE)
        @Suppress("DEPRECATION")
        val b = if (Build.VERSION.SDK_INT >= 26) {
            n.createNotificationChannel(NotificationChannel(ch, if (call > 0) "Cuộc gọi đến" else "Tin nhắn, lời mời", NotificationManager.IMPORTANCE_HIGH).apply {
                enableVibration(true)
                if (call > 0) { vibrationPattern = BUZZ; setSound(ring, AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE).build()) }
            })
            Notification.Builder(c, ch)
        } else Notification.Builder(c).setPriority(Notification.PRIORITY_HIGH).setDefaults(if (call > 0) 0 else Notification.DEFAULT_ALL).apply { if (call > 0) { setSound(ring); setVibrate(BUZZ) } }
        val to = d.optString("u").takeIf { it.startsWith("/guest/") } ?: "/guest/?tab=kn"
        val open = page(c, to, tag.hashCode())
        b.setSmallIcon(R.drawable.ic_mai).setColor(0xFF00702F.toInt()).setContentTitle(d.optString("t", "Xanh24 Go!")).setContentText(d.optString("b", "Bạn có tin mới."))
            .setStyle(Notification.BigTextStyle().bigText(d.optString("b"))).setAutoCancel(true).setContentIntent(open).setShowWhen(true).setWhen(System.currentTimeMillis())
        if (call > 0) {
            val no = PendingIntent.getBroadcast(c, call, Intent(c, PushNo::class.java).putExtra("call", call).putExtra("dk", d.optString("dk")).putExtra("tag", tag), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            b.setCategory(Notification.CATEGORY_CALL).setFullScreenIntent(open, true)
                .addAction(Notification.Action.Builder(null, "Nghe", page(c, "$to&ans=1", tag.hashCode() + 1)).build()).addAction(Notification.Action.Builder(null, "Từ chối", no).build())
            if (Build.VERSION.SDK_INT >= 26) b.setTimeoutAfter(45_000)
        } else b.setCategory(Notification.CATEGORY_MESSAGE)
        val note = b.build()
        if (call > 0) note.flags = note.flags or Notification.FLAG_INSISTENT // chuông lặp tới khi nghe, từ chối hoặc hết giờ
        runCatching { n.notify(tag, ID, note) }.onFailure { Log.w("Xanh24", "push: $it") }
    }

    /** Mã riêng của máy đi kèm ý định mở trang: app khác không giả được thông báo để mở hay tự nghe cuộc gọi. */
    private fun seal(c: Context) = prefs(c).getString("seal", null) ?: b64(ByteArray(16).also { SecureRandom().nextBytes(it) }).also { prefs(c).edit().putString("seal", it).apply() }
    private fun page(c: Context, to: String, id: Int) = PendingIntent.getActivity(c, id,
        Intent(c, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("to", to).putExtra("seal", seal(c)), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
    fun target(c: Context, i: Intent) = i.getStringExtra("to")?.takeIf { it.startsWith("/guest/") && i.getStringExtra("seal") == seal(c) }

    fun decline(c: Context, call: Int, dk: String, tag: String, done: () -> Unit) {
        notes(c).cancel(tag, ID)
        Thread {
            runCatching {
                val h = URL("${BuildConfig.SERVER_URL}/api/public/care/call/$call/end").openConnection() as HttpURLConnection
                h.requestMethod = "POST"; h.connectTimeout = 8000; h.readTimeout = 8000; h.doOutput = true
                h.setRequestProperty("Content-Type", "application/json")
                h.outputStream.use { it.write(JSONObject().put("dk", dk).toString().toByteArray()) }
                h.responseCode; h.disconnect()
            }
            done()
        }.start()
    }

    private val BUZZ = longArrayOf(0, 600, 250, 600, 250, 600, 250, 600)
}

/** Giải mã Web Push: RFC 8291 + RFC 8188 (aes128gcm, một bản ghi). */
object WebPush {
    fun point(k: ECPublicKey): ByteArray {
        fun pad(n: BigInteger) = n.toByteArray().let { b -> ByteArray(32).also { o -> val s = b.takeLast(32); s.forEachIndexed { i, v -> o[32 - s.size + i] = v } } }
        return byteArrayOf(4) + pad(k.w.affineX) + pad(k.w.affineY)
    }

    private fun hmac(key: ByteArray, data: ByteArray) = Mac.getInstance("HmacSHA256").run { init(SecretKeySpec(key, "HmacSHA256")); doFinal(data) }
    private fun hkdf(salt: ByteArray, ikm: ByteArray, info: ByteArray, n: Int) = hmac(hmac(salt, ikm), info + 1).copyOf(n)

    fun open(raw: ByteArray, mine: PrivateKey, pub: ByteArray, auth: ByteArray): ByteArray {
        require(raw.size > 86 + 17 && raw[20].toInt() == 65 && raw[21].toInt() == 4) { "sai dạng" }
        val salt = raw.copyOfRange(0, 16)
        val from = raw.copyOfRange(21, 86)
        val w = ECPoint(BigInteger(1, from.copyOfRange(1, 33)), BigInteger(1, from.copyOfRange(33, 65)))
        val theirs: PublicKey = KeyFactory.getInstance("EC").generatePublic(ECPublicKeySpec(w, (mine as ECKey).params))
        val shared = KeyAgreement.getInstance("ECDH").run { init(mine); doPhase(theirs, true); generateSecret() }
        val ikm = hkdf(auth, shared, "WebPush: info\u0000".toByteArray() + pub + from, 32)
        val key = hkdf(salt, ikm, "Content-Encoding: aes128gcm\u0000".toByteArray(), 16)
        val nonce = hkdf(salt, ikm, "Content-Encoding: nonce\u0000".toByteArray(), 12)
        val out = Cipher.getInstance("AES/GCM/NoPadding").run { init(Cipher.DECRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, nonce)); doFinal(raw, 86, raw.size - 86) }
        val end = out.indexOfLast { it.toInt() != 0 }
        require(end >= 0 && out[end].toInt() == 2) { "sai phần đệm" }
        return out.copyOf(end)
    }
}

/** Dịch vụ Google Play đưa tin tới (chỉ nơi có quyền c2dm SEND mới gửi vào được). */
class PushReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        Push.ack(c, i)
        when (i.action) {
            "com.google.android.c2dm.intent.REGISTRATION" -> i.getStringExtra("registration_id")?.let { Push.renewed(c, it) }
            "com.google.android.c2dm.intent.RECEIVE" -> i.getByteArrayExtra("rawData")?.let { Push.got(c, it) }
        }
    }
}

/** Bấm Từ chối ngay trên thông báo cuộc gọi. */
class PushNo : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        val wait = goAsync()
        Push.decline(c, i.getIntExtra("call", 0), i.getStringExtra("dk").orEmpty(), i.getStringExtra("tag").orEmpty()) { wait.finish() }
    }
}
