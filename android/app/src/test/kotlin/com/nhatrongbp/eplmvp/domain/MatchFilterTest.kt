package com.nhatrongbp.eplmvp.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class MatchFilterTest {
    @Test
    fun `uppercase MOTM prefix is valid`() {
        assertTrue(Seasons.isValidMatchName("MOTM: Arsenal vs Chelsea 2025-08-16"))
    }

    @Test
    fun `other names and lowercase prefixes are invalid`() {
        assertFalse(Seasons.isValidMatchName("motm: Arsenal vs Chelsea"))
        assertFalse(Seasons.isValidMatchName("Goal of the Month"))
        assertFalse(Seasons.isValidMatchName(""))
    }

    @Test
    fun `match season falls back to the timestamp and then unknown`() {
        val match = Match(
            configId = "abc",
            startAtIso = "2025-08-16T13:25:17Z",
        )
        assertEquals("2025-2026", Seasons.forMatch(match.startAtIso, match.season))
        assertEquals(
            "unknown",
            Seasons.forMatch(null, null),
        )
    }

    @Test
    fun `match helpers split teams and find the winner`() {
        val match = Match(
            configId = "abc",
            teamA = "Arsenal",
            teamB = "Chelsea",
            mvpIndex = 2,
            players = listOf(
                PlayerVote("One", 1, 10.0),
                PlayerVote("Two", 2, 20.0),
                PlayerVote("Three", 3, 30.0),
                PlayerVote("Four", 4, 40.0),
                PlayerVote("Five", 5, 50.0),
            ),
        )

        assertEquals("Arsenal", match.teamNameForIndex(2))
        assertEquals("Chelsea", match.teamNameForIndex(3))
        assertEquals(2, match.validMvpIndex())
        assertEquals("Three", match.mvpPlayer()?.name)
        assertEquals(15L, match.totalVotes())
        assertTrue(match.isHomeTeam("ARS"))
        assertFalse(match.isHomeTeam("CHE"))
        assertTrue(match.isInvolving("CHE"))
    }

    @Test
    fun `out of range mvp index has no winner`() {
        val match = Match(
            configId = "abc",
            mvpIndex = 9,
            players = listOf(PlayerVote("One", 1, 10.0)),
        )

        assertEquals(null, match.validMvpIndex())
        assertEquals(null, match.mvpPlayer())
    }
}
