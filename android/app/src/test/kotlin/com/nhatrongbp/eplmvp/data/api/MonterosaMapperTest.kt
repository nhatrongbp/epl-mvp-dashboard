package com.nhatrongbp.eplmvp.data.api

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class MonterosaMapperTest {

    @Test
    fun `maps match fields and keeps the first player on a vote tie`() {
        val event = ListingEvent(
            configId = "77ee6b70-23ce-4c73-9ca5-1f2f29338155",
            name = "MOTM: Aston Villa vs Newcastle United 2025-08-16 12:30:00",
            startAtIso = "2025-08-16T13:25:17Z",
            optaId = "2561896",
        )
        val detail = HistoryDetail(
            name = "MOTM: Aston Villa vs Newcastle United 2025-08-16 12:30:00",
            teamA = "Aston Villa",
            teamB = "Newcastle United",
            options = listOf(
                HistoryOption(
                    text = "Marco Bizot",
                    playerId = "101",
                    imageUrl = "https://example.com/bizot.png",
                    statImageUrl = "https://example.com/bizot-stat.png",
                ),
                HistoryOption("Matty Cash"),
                HistoryOption("Nick Pope"),
            ),
            results = listOf(
                PollResult(votes = 44, percentage = 42.0),
                PollResult(votes = 44, percentage = 42.0),
                PollResult(votes = 8, percentage = 7.0),
            ),
        )

        val match = MonterosaMapper.toMatch(event, detail)

        assertEquals("2561896", match.optaId)
        assertEquals("2025-2026", match.season)
        assertEquals("Aston Villa", match.teamA)
        assertEquals("Newcastle United", match.teamB)
        assertEquals(0, match.mvpIndex)
        assertEquals(3, match.players.size)
        assertEquals("Marco Bizot", match.players.first().name)
        assertEquals("101", match.players.first().playerId)
        assertEquals("https://example.com/bizot.png", match.players.first().imageUrl)
        assertEquals(
            "https://example.com/bizot-stat.png",
            match.players.first().statImageUrl,
        )
        assertEquals(null, match.players[1].playerId)
        assertEquals(96L, match.totalVotes())
    }

    @Test
    fun `missing timestamp falls back to the unknown season`() {
        val match = MonterosaMapper.toMatch(
            event = baseEvent().copy(startAtIso = null),
            detail = baseDetail(),
        )

        assertEquals("unknown", match.season)
    }

    @Test
    fun `invalid timestamp fails the match like the desktop transform`() {
        val failure = runCatching {
            MonterosaMapper.toMatch(
                event = baseEvent().copy(startAtIso = "not-a-date"),
                detail = baseDetail(),
            )
        }.exceptionOrNull()

        assertTrue(failure is MatchMappingException)
    }

    @Test
    fun `missing config id fails the match`() {
        val failure = runCatching {
            MonterosaMapper.toMatch(
                event = baseEvent().copy(configId = null),
                detail = baseDetail(),
            )
        }.exceptionOrNull()

        assertTrue(failure is MatchMappingException)
    }

    @Test
    fun `options and results length mismatch fails the match`() {
        val failure = runCatching {
            MonterosaMapper.toMatch(
                event = baseEvent(),
                detail = baseDetail().copy(results = listOf(PollResult(10, 100.0))),
            )
        }.exceptionOrNull()

        assertTrue(failure is MatchMappingException)
    }

    @Test
    fun `empty options keep the desktop minus one mvp index`() {
        val match = MonterosaMapper.toMatch(
            event = baseEvent(),
            detail = baseDetail().copy(options = emptyList(), results = emptyList()),
        )

        assertEquals(-1, match.mvpIndex)
        assertTrue(match.players.isEmpty())
    }

    private fun baseEvent() = ListingEvent(
        configId = "config-1",
        name = "MOTM: Arsenal vs Chelsea",
        startAtIso = "2025-08-16T13:25:17Z",
        optaId = null,
    )

    private fun baseDetail() = HistoryDetail(
        name = "MOTM: Arsenal vs Chelsea",
        teamA = "Arsenal",
        teamB = "Chelsea",
        options = listOf(HistoryOption("Saka"), HistoryOption("Palmer")),
        results = listOf(PollResult(60, 60.0), PollResult(40, 40.0)),
    )
}
