package com.xanh24.go.mai

import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/** Gọi máy chủ Xanh24 (luôn ngoài luồng giao diện). */
object Net {
    class Err(val status: Int, message: String) : IOException(message)

    fun json(path: String, body: JSONObject?, token: String = "", method: String? = null, readMs: Int = 70_000): JSONObject {
        val b = body?.toString()?.toByteArray()
        return JSONObject(String(raw(path, b, "application/json", token, method, readMs)).ifEmpty { "{}" })
    }

    fun raw(path: String, body: ByteArray?, type: String, token: String = "", method: String? = null, readMs: Int = 70_000): ByteArray {
        val c = URL(BuildConfig.SERVER_URL + path).openConnection() as HttpURLConnection
        try {
            c.connectTimeout = 12_000
            c.readTimeout = readMs
            c.requestMethod = method ?: if (body == null) "GET" else "POST"
            c.setRequestProperty("User-Agent", "Xanh24Mai/${BuildConfig.VERSION_NAME}")
            if (token.isNotEmpty()) c.setRequestProperty("Authorization", "Bearer $token")
            if (body != null) {
                c.doOutput = true
                c.setRequestProperty("Content-Type", type)
                c.setFixedLengthStreamingMode(body.size)
                c.outputStream.use { it.write(body) }
            }
            val code = c.responseCode
            if (code in 200..299) return c.inputStream.use { it.readBytes() }
            val msg = runCatching { JSONObject(String(c.errorStream.use { it.readBytes() })).optString("error") }.getOrNull()
            throw Err(code, msg?.takeIf { it.isNotEmpty() } ?: "Máy chủ đang bận")
        } finally {
            c.disconnect()
        }
    }
}
