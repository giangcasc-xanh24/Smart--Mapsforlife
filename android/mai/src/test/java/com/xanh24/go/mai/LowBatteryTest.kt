package com.xanh24.go.mai

import org.junit.Assert.assertEquals
import com.xanh24.go.chung.LowBattery
import org.junit.Test

class LowBatteryTest {
    private val min = 60_000L

    /** Pin tụt dần 1% mỗi 5 phút, trả về các mức đã nhắc. */
    private fun drain(from: Int, to: Int, hour: Int): List<Int> {
        val b = LowBattery(); val said = mutableListOf<Int>(); var t = 0L
        for (l in from downTo to) { if (b.due(l, false, hour, t)) { said += l; b.done(l, hour, t) }; t += 5 * min }
        return said
    }

    @Test fun moiMucMotLan() = assertEquals(listOf(20, 10, 5), drain(40, 5, 10))
    @Test fun buoiToiNhacSom() = assertEquals(listOf(30, 20), drain(40, 12, 20))
    @Test fun banDemIm() = assertEquals(emptyList<Int>(), drain(40, 1, 23))

    @Test fun ganHetThiNhacLai() {
        val b = LowBattery(); b.done(9, 10, 0)
        assertEquals(false, b.due(9, false, 10, 20 * min)); assertEquals(true, b.due(8, false, 10, 30 * min))
    }

    @Test fun camSacRoiRutRaThiNhacLaiTuDau() {
        val b = LowBattery(); b.done(18, 10, 0)
        assertEquals(false, b.due(17, false, 10, min)); assertEquals(false, b.due(18, true, 10, 2 * min)); assertEquals(true, b.due(18, false, 10, 3 * min))
    }

    @Test fun demQuaSangMoiNhac() {
        val b = LowBattery()
        assertEquals(false, b.due(15, false, 3, 0)); assertEquals(true, b.due(12, false, 6, 180 * min))
    }
}
