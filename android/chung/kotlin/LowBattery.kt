package com.xanh24.go.chung

/**
 * Khi nào thì Mai nhắc cắm sạc, chung cho "Xanh24 Go!" và "Cho ông bà". Mỗi mức nhắc một lần, từ 10% trở xuống nhắc lại sau nửa tiếng.
 * Buổi tối (19 đến 22 giờ) nhắc sớm hơn để cắm sạc trước khi ngủ; từ 22 giờ tới 6 giờ sáng để người dùng ngủ, sáng ra mới nhắc.
 */
class LowBattery(told: Int = NONE, at: Long = 0) {
    var told = told; private set // mức thấp nhất đã nhắc
    var at = at; private set

    /** Có số pin mới. Trả về true nếu cần nhắc ngay; nhắc được rồi thì gọi [done]. */
    fun due(level: Int, plugged: Boolean, hour: Int, now: Long): Boolean {
        if (plugged || level > 35) { told = NONE; return false }
        if (hour >= 22 || hour < 6) return false
        val step = step(level, hour) ?: return false
        return step < told || (level <= 10 && now - at >= AGAIN_MS)
    }

    fun done(level: Int, hour: Int, now: Long) { told = step(level, hour) ?: told; at = now }

    private fun step(level: Int, hour: Int) = when {
        level <= 5 -> 5
        level <= 10 -> 10
        level <= 20 -> 20
        level <= 30 && hour >= 19 -> 30
        else -> null
    }

    companion object { const val AGAIN_MS = 30 * 60_000L; const val NONE = 101 }
}
