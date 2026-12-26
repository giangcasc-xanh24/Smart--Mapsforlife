package com.xanh24.go.chung

/** Một tiếng bộ nghe nhận ra: chữ, độ chắc 0..1, lúc bắt đầu và kết thúc (giây). */
class Heard(val word: String, val conf: Double, val start: Double, val end: Double)

/**
 * Quyết định "đã gọi Mai ơi chưa" từ chữ mà bộ nghe trên máy trả ra. Tách riêng, không dính Android, để kiểm tra được bằng máy tính.
 *
 * Mô hình tiếng Việt nhỏ hay nghe "mai ơi" thành "mà ơi", "mày ơi", "máy ơi", nên các cách nghe đó đều tính là gọi. Chữ tạm (partial) chỉ cho biết
 * "nghi là gọi": tiếng động, tiếng xe, tivi cũng hay ra "mà ơi" thoáng qua. Lúc nghi, Ear nghe lại đoạn vừa rồi một lượt trọn vẹn và hỏi [sure]:
 * lời gọi thật có hai tiếng liền nhau, tiếng "ơi" rõ và dài như người nói; tiếng động thì "ơi" chỉ vài phần trăm giây hoặc tiếng "mai" kéo lê thê.
 * DECOYS là các câu na ná để bộ nghe có chỗ khác mà chọn. Quy tắc giống web/js/mai-wake.js, sửa một bên thì sửa cả hai.
 */
class WakeMatch(sens: Int = 3) {
    private val s = sens.coerceIn(1, 5) - 1
    private var run = 0

    /** Chữ tạm, 0,1 giây một lần: true là nên nghe lại để xác nhận. Lần đầu có thể còn thiếu đuôi chữ "ơi" nên hỏi lại thêm hai lần. */
    fun partial(text: String): Boolean {
        run = if (called(text)) run + 1 else 0
        return run == STEADY[s] || run == STEADY[s] + 3 || run == STEADY[s] + 7
    }

    /** Hết câu. */
    fun final(text: String): Boolean {
        run = 0
        return called(text)
    }

    /** Kết quả nghe lại có đúng là lời gọi không. */
    fun sure(w: List<Heard>): Boolean = (0 until w.size - 1).any { i ->
        val a = w[i]; val b = w[i + 1]
        "${a.word} ${b.word}" in CALLS && a.conf >= MAI[s] && b.conf >= OI[s] && a.end - a.start in 0.15..0.75 && b.end - b.start in 0.15..1.0 && b.start - a.end <= 0.1
    }

    companion object {
        private val STEADY = intArrayOf(6, 4, 3, 2, 2)
        private val MAI = doubleArrayOf(0.8, 0.55, 0.35, 0.25, 0.2)
        private val OI = doubleArrayOf(0.97, 0.93, 0.85, 0.75, 0.6)
        val CALLS = listOf("mai ơi", "mà ơi", "mày ơi", "máy ơi", "mài ơi", "may ơi")
        val DECOYS = listOf("ai ơi", "mẹ ơi", "bà ơi", "ông ơi", "con ơi", "em ơi", "anh ơi", "trời ơi", "bố ơi", "cháu ơi", "chị ơi", "bạn ơi", "ơi",
            "ngày mai", "sáng mai", "hoa mai", "mai", "mai anh ấy", "mai tôi về", "mai mốt", "may quá", "thời sự", "tại sao", "hai ơi", "hôm nay",
            "mới", "có", "không", "là", "của", "này")
        /** Tiếng đệm hay đứng trước lời gọi: "Này, Mai ơi". */
        private val LEAD = setOf("này", "nay", "ngày", "mẹ", "ơi", "ờ", "à")

        fun called(text: String): Boolean {
            val w = text.lowercase().replace("[unk]", " ").split(' ').filter { it.isNotEmpty() }
            if (w.size < 2) return false
            return w.take(2).joinToString(" ") in CALLS || (w.size == 3 && w[0] in LEAD && w.drop(1).joinToString(" ") in CALLS) || w.takeLast(2).joinToString(" ") == CALLS[0]
        }
    }
}
