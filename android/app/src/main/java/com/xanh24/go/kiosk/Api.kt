package com.xanh24.go.kiosk

import android.util.Base64
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.security.SecureRandom
import javax.net.ssl.HttpsURLConnection

/** Kết quả gọi API: mã HTTP + JSON (rỗng nếu máy chủ không trả JSON). */
data class ApiResult(val status: Int, val json: JSONObject) {
    val ok get() = status in 200..299
    val code: String get() = json.optString("code", "")
}

/**
 * Gọi API thiết bị v1. Mọi yêu cầu sau khi xin ghép nối đều được ký:
 *   METHOD \n PATH \n TIMESTAMP \n NONCE \n SHA256_HEX(BODY)
 * Chỉ dùng HTTPS (app chặn HTTP không mã hoá ở manifest và ở đây).
 */
class Api(private val prefs: Prefs) {
    private val rnd = SecureRandom()

    private fun nonce(): String {
        val b = ByteArray(18)
        rnd.nextBytes(b)
        return Base64.encodeToString(b, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)
    }

    private fun sha256Hex(b: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) }

    fun absolute(pathOrUrl: String): String =
        if (pathOrUrl.startsWith("https://")) pathOrUrl else prefs.server.trimEnd('/') + "/" + pathOrUrl.trimStart('/')

    /** POST không ký: chỉ dùng cho /pair/start (lúc này chưa có danh tính). */
    fun postPlain(path: String, body: JSONObject): ApiResult = send(path, body.toString().toByteArray(), emptyMap())

    /** POST có ký. [identity] là device_uid, hoặc pair_id khi đang chờ ghép nối. */
    fun postSigned(path: String, body: JSONObject, identity: String): ApiResult {
        val raw = body.toString().toByteArray()
        val ts = (System.currentTimeMillis() / 1000).toString()
        val n = nonce()
        val msg = listOf("POST", path, ts, n, sha256Hex(raw)).joinToString("\n").toByteArray()
        val headers = mapOf(
            "X-Device-Id" to identity,
            "X-Timestamp" to ts,
            "X-Nonce" to n,
            "X-Signature" to DeviceKeys.sign(msg),
        )
        return send(path, raw, headers)
    }

    private fun send(path: String, raw: ByteArray, headers: Map<String, String>): ApiResult {
        val url = URL(absolute(path))
        if (url.protocol != "https") throw IOException("Chỉ cho phép HTTPS")
        val c = url.openConnection() as HttpURLConnection
        if (c !is HttpsURLConnection) throw IOException("Chỉ cho phép HTTPS")
        try {
            c.requestMethod = "POST"
            c.connectTimeout = 15000
            c.readTimeout = 20000
            c.instanceFollowRedirects = false
            c.doOutput = true
            c.setRequestProperty("Content-Type", "application/json")
            c.setRequestProperty("Accept", "application/json")
            c.setRequestProperty("User-Agent", "Xanh24GoKiosk/${BuildConfig.VERSION_NAME}")
            headers.forEach { (k, v) -> c.setRequestProperty(k, v) }
            c.outputStream.use { it.write(raw) }
            val status = c.responseCode
            val stream = if (status >= 400) c.errorStream else c.inputStream
            val text = stream?.bufferedReader()?.use { it.readText() } ?: ""
            val json = runCatching { JSONObject(text) }.getOrElse { JSONObject() }
            return ApiResult(status, json)
        } finally {
            c.disconnect()
        }
    }
}
