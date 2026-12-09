package com.nhatrongbp.eplmvp.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class MatchDatesTest {
    @Test
    fun `formats the date in the ISO offset, not the device timezone`() {
        assertEquals("16/08/2025", MatchDates.format("2025-08-16T23:30:00-05:00"))
        assertEquals("17/08/2025", MatchDates.format("2025-08-17T00:30:00+07:00"))
        assertEquals("16/08/2025", MatchDates.format("2025-08-16T13:25:17Z"))
    }

    @Test
    fun `missing or invalid date has no label`() {
        assertNull(MatchDates.format(null))
        assertNull(MatchDates.format(""))
        assertNull(MatchDates.format("not a date"))
    }
}
