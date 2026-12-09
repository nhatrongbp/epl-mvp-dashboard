package com.nhatrongbp.eplmvp.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class MatchVotesTest {
    @Test
    fun `resolves teams by stored index and sorts rows by votes`() {
        val match = Match(
            configId = "abc",
            teamA = "Arsenal",
            teamB = "Chelsea",
            mvpIndex = 2,
            players = listOf(
                PlayerVote("Saka", 5, 5.0),
                PlayerVote("Havertz", 30, 30.0),
                PlayerVote("Palmer", 40, 40.0),
                PlayerVote("Jackson", 25, 25.0),
            ),
        )

        val rows = MatchVotes.rows(match)

        assertEquals(
            listOf("Palmer", "Havertz", "Jackson", "Saka"),
            rows.map { it.name },
        )
        assertEquals(listOf("CHE", "ARS", "CHE", "ARS"), rows.map { it.teamCode })
        assertEquals("Palmer", MatchVotes.winner(match)?.name)
        assertTrue(rows.first { it.name == "Palmer" }.isWinner)
        assertFalse(rows.first { it.name == "Saka" }.isWinner)
    }

    @Test
    fun `odd player counts use the same midpoint as Python`() {
        val match = Match(
            configId = "abc",
            teamA = "Arsenal",
            teamB = "Chelsea",
            mvpIndex = 0,
            players = listOf(
                PlayerVote("One", 5, 20.0),
                PlayerVote("Two", 4, 20.0),
                PlayerVote("Three", 3, 20.0),
            ),
        )

        val teamsByIndex = MatchVotes.rows(match)
            .sortedBy { it.index }
            .map { it.teamCode }

        assertEquals(listOf("ARS", "ARS", "CHE"), teamsByIndex)
    }

    @Test
    fun `invalid mvp index has no winner`() {
        val match = Match(
            configId = "abc",
            teamA = "Arsenal",
            teamB = "Chelsea",
            mvpIndex = 9,
            players = listOf(
                PlayerVote("One", 5, 20.0),
                PlayerVote("Two", 4, 20.0),
            ),
        )

        assertNull(MatchVotes.winner(match))
        assertTrue(MatchVotes.rows(match).none { it.isWinner })
    }
}
