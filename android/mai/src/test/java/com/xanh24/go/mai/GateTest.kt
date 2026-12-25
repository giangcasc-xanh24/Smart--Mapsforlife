package com.xanh24.go.mai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class GateTest {
    private fun run(level: (Int) -> Double): Pair<Gate, Int> { val g = Gate(); var i = 0; while (g.more()) g.add(level(i++)); return g to i }

    @Test fun silenceGivesUpAfterSevenSeconds() { val (g, n) = run { 80.0 }; assertFalse(g.spoke); assertEquals(140, n) }

    @Test fun pauseInsideSentenceIsKept() {
        // nói 1 s, ngừng 1,2 s, nói tiếp 1 s, rồi im: phải ghi đủ cả hai đoạn
        val (g, n) = run { i -> if (i in 20..39 || i in 64..83) 2500.0 else 90.0 }
        assertTrue(g.spoke); assertEquals(84 + 32, n)
    }

    @Test fun noisyRoomStillEnds() { val (g, n) = run { i -> if (i in 20..59) 4000.0 else 600.0 }; assertTrue(g.spoke); assertTrue("dừng ở $n", n < 120) }

    @Test fun neverLongerThanNineteenSeconds() { val (_, n) = run { i -> if (i < 5) 90.0 else 3000.0 }; assertEquals(380, n) }
}
