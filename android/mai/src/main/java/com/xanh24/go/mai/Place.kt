package com.xanh24.go.mai

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock

/** Vị trí của máy, chỉ lấy khi ông bà hỏi đường hoặc hỏi quanh đây. Chỉ theo liên tục trong lúc bản đồ đang mở,
 * không ghi lại trên máy. */
object Place {
    val PERMS = arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)

    fun allowed(c: Context) = PERMS.any { c.checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }

    private fun lm(c: Context) = c.getSystemService(Context.LOCATION_SERVICE) as LocationManager

    fun on(c: Context): Boolean = runCatching {
        if (Build.VERSION.SDK_INT >= 28) lm(c).isLocationEnabled
        else lm(c).isProviderEnabled(LocationManager.GPS_PROVIDER) || lm(c).isProviderEnabled(LocationManager.NETWORK_PROVIDER)
    }.getOrDefault(false)

    private fun age(l: Location) = (SystemClock.elapsedRealtimeNanos() - l.elapsedRealtimeNanos) / 1_000_000

    /** Gọi trên luồng chính. Vị trí mới trong hai phút thì dùng luôn; không thì chờ tối đa 12 giây lấy điểm tốt nhất. */
    @SuppressLint("MissingPermission")
    fun find(c: Context, done: (Location?) -> Unit) {
        val m = lm(c)
        val src = runCatching { m.getProviders(true) }.getOrDefault(emptyList()).filter { it != LocationManager.PASSIVE_PROVIDER }
        val old = src.mapNotNull { runCatching { m.getLastKnownLocation(it) }.getOrNull() }.minByOrNull { age(it) }
        if (old != null && age(old) < 120_000 && old.accuracy < 200) return done(old)
        val ui = Handler(Looper.getMainLooper())
        var best: Location? = null
        var ended = false
        lateinit var ear: LocationListener
        val end = Runnable {
            if (!ended) {
                ended = true
                runCatching { m.removeUpdates(ear) }
                done(best ?: old?.takeIf { age(it) < 30 * 60_000 })
            }
        }
        ear = object : LocationListener {
            override fun onLocationChanged(l: Location) {
                if (best == null || l.accuracy < best!!.accuracy) best = l
                if (l.accuracy <= 60) { ui.removeCallbacks(end); end.run() }
            }
            // Android 10 trở xuống gọi cả ba hàm này, thiếu là app văng
            @Deprecated("Deprecated in Java") override fun onStatusChanged(p: String?, s: Int, e: Bundle?) {}
            override fun onProviderEnabled(p: String) {}
            override fun onProviderDisabled(p: String) {}
        }
        val n = src.count { runCatching { m.requestLocationUpdates(it, 0L, 0f, ear, Looper.getMainLooper()) }.isSuccess }
        ui.postDelayed(end, if (n == 0) 0L else 12_000L)
    }

    /** Theo vị trí liên tục trong lúc dẫn đường trên bản đồ Xanh24. Trả về hàm để dừng. */
    @SuppressLint("MissingPermission")
    fun track(c: Context, got: (Location) -> Unit): () -> Unit {
        val m = lm(c)
        var gpsAt = 0L
        val ear = object : LocationListener {
            override fun onLocationChanged(l: Location) {
                val now = SystemClock.elapsedRealtime()
                if (l.provider == LocationManager.GPS_PROVIDER) gpsAt = now else if (now - gpsAt < 10_000) return // đang có GPS thì bỏ vị trí thô theo sóng
                got(l)
            }
            @Deprecated("Deprecated in Java") override fun onStatusChanged(p: String?, s: Int, e: Bundle?) {}
            override fun onProviderEnabled(p: String) {}
            override fun onProviderDisabled(p: String) {}
        }
        for (p in listOf(LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER))
            runCatching { m.requestLocationUpdates(p, 1_000L, 0f, ear, Looper.getMainLooper()) }
        return { runCatching { m.removeUpdates(ear) } }
    }

    /** Dẫn đường từng bước: Google Maps nếu máy có, không thì trình duyệt. url chỉ nhận Google Maps. */
    fun guide(a: Activity, lat: Double, lng: Double, foot: Boolean, url: String): Boolean {
        val has = !lat.isNaN() && !lng.isNaN()
        if (has && runCatching { a.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("google.navigation:q=$lat,$lng&mode=${if (foot) "w" else "d"}")).setPackage("com.google.android.apps.maps")) }.isSuccess) return true
        val web = if (has) "https://www.google.com/maps/dir/?api=1&destination=$lat,$lng&travelmode=${if (foot) "walking" else "driving"}"
            else url.takeIf { it.startsWith("https://www.google.com/maps/") || it.startsWith("https://maps.google.com/") } ?: return false
        return runCatching { a.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(web))) }.isSuccess
    }
}
