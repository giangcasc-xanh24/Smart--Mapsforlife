package com.xanh24.go.mai

import com.xanh24.go.chung.Heard
import com.xanh24.go.chung.WakeMatch
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WakeMatchTest {
    /** Số lần nghe liên tiếp cho đến khi thưa. */
    private fun steps(sens: Int): Int { val m = WakeMatch(sens); var n = 1; while (!m.partial("mai ơi")) n++; return n }

    @Test fun moreSensitiveAnswersSooner() = assertEquals(listOf(6, 4, 3, 2, 2), (1..5).map { steps(it) })

    @Test fun brokenRunStartsOver() {
        val m = WakeMatch(3)
        repeat(2) { assertFalse(m.partial("mai ơi")) }
        assertFalse(m.partial("[unk]")); assertFalse(m.partial("mai ơi"))
    }

    @Test fun asksAgainWhenTheFirstLookIsTooEarly() {
        val m = WakeMatch(3)
        assertEquals(listOf(3, 6, 10), (1..20).filter { m.partial("mà ơi") })
    }

    @Test fun callOpensTheSentence() {
        for (t in listOf("mai ơi", "Mà ơi", "máy ơi hôm nay", "này mai ơi", "ngày mà ơi", "[unk] mai ơi")) assertTrue(t, WakeMatch.called(t))
        assertTrue("đúng y ở cuối câu", WakeMatch.called("có không là mai ơi"))
    }

    @Test fun ordinaryTalkIsNotACall() {
        for (t in listOf("", "mai", "ai ơi", "mẹ ơi", "ngày mai", "hoa mai", "trời ơi", "hôm nay có mà ơi là", "bà ơi mày ơi có", "mai anh ấy")) assertFalse(t, WakeMatch.called(t))
    }

    private fun two(a: String, ca: Double, da: Double, gap: Double, cb: Double, db: Double) = listOf(Heard(a, ca, 1.0, 1.0 + da), Heard("ơi", cb, 1.0 + da + gap, 1.0 + da + gap + db))

    /** Số đo thật khi cho bộ nghe chạy trên giọng gọi và trên bộ tiếng động ESC-50 (26/12/2026). */
    @Test fun realCallIsSure() {
        assertTrue(WakeMatch().sure(two("mà", 0.99, 0.33, 0.0, 1.0, 0.36)))
        assertTrue(WakeMatch().sure(two("mai", 0.4, 0.38, 0.0, 1.0, 0.39)))
        assertTrue("câu nói liền", WakeMatch().sure(listOf(Heard("này", 0.6, 0.2, 0.5)) + two("mai", 0.7, 0.36, 0.03, 1.0, 0.3) + Heard("hôm", 1.0, 2.0, 2.3)))
    }

    @Test fun noiseIsNotSure() {
        assertFalse("bò kêu", WakeMatch().sure(two("mà", 0.95, 1.44, 0.85, 0.44, 0.03)))
        assertFalse("tiếng nước", WakeMatch().sure(two("mà", 0.98, 0.83, 0.0, 0.67, 0.06)))
        assertFalse("còi xe", WakeMatch().sure(two("mà", 0.99, 0.62, 0.0, 0.63, 0.06)))
        assertFalse("chim", WakeMatch().sure(two("mai", 0.88, 0.91, 0.38, 0.96, 0.3)))
        assertFalse(WakeMatch().sure(emptyList())); assertFalse(WakeMatch().sure(listOf(Heard("mà", 1.0, 0.0, 0.3))))
    }

    @Test fun lowSensitivityIsStricter() {
        val w = two("mà", 0.5, 0.33, 0.0, 0.9, 0.36)
        assertTrue(WakeMatch(3).sure(w)); assertFalse(WakeMatch(1).sure(w))
    }
}
