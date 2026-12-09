package com.nhatrongbp.eplmvp.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SeasonTest {
    @Test
    fun `31 May belongs to the previous season`() {
        assertEquals("2024-2025", Seasons.fromIso("2025-05-31T23:59:59Z"))
    }

    @Test
    fun `1 June starts a new season`() {
        assertEquals("2025-2026", Seasons.fromIso("2025-06-01T00:00:00Z"))
    }

    @Test
    fun `offset is kept instead of converting to UTC`() {
        assertEquals("2025-2026", Seasons.fromIso("2025-06-01T00:30:00+07:00"))
        assertEquals("2024-2025", Seasons.fromIso("2025-05-31T23:30:00-05:00"))
    }

    @Test
    fun `compact offset and space separator are accepted`() {
        assertEquals("2025-2026", Seasons.fromIso("2025-06-01 00:30:00+0700"))
    }

    @Test
    fun `date-only values are accepted`() {
        assertEquals("2024-2025", Seasons.fromIso("2025-05-31"))
        assertEquals("2025-2026", Seasons.fromIso("2025-06-01"))
    }

    @Test
    fun `missing or invalid timestamp has no season`() {
        assertNull(Seasons.fromIso(null))
        assertNull(Seasons.fromIso(""))
        assertNull(Seasons.fromIso("not a date"))
        assertEquals("unknown", Seasons.forMatch(null, null))
    }

    @Test
    fun `stored season wins over computed season`() {
        assertEquals(
            "2026-2027",
            Seasons.forMatch(
                startAtIso = "2025-08-16T13:25:17Z",
                explicitSeason = "2026-2027",
            ),
        )
    }

    @Test
    fun `display name uses slashes and a readable unknown`() {
        assertEquals("2025/2026", Seasons.displayName("2025-2026"))
        assertEquals("Unknown", Seasons.displayName(Seasons.UNKNOWN))
    }
}
