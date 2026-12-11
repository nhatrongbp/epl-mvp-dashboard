package com.nhatrongbp.eplmvp.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class PlayerStatsTest {
    @Test
    fun `players below 10 percent are excluded`() {
        val match = match(
            players = listOf(
                PlayerVote("A", 40, 40.0),
                PlayerVote("B", 10, 10.0),
                PlayerVote("C", 9, 9.0),
                PlayerVote("D", 0, 0.0),
                PlayerVote("E", 11, 11.0),
                PlayerVote("F", 10, 10.0),
            ),
            mvpIndex = 0,
        )

        val stats = PlayerStats.build(listOf(match)).associateBy { it.key }

        assertEquals(setOf("ARS A", "ARS B", "CHE E", "CHE F"), stats.keys)
        assertEquals(1, stats.getValue("ARS A").mvpCount)
        assertEquals(1, stats.getValue("ARS A").over10PctMatches)
    }

    @Test
    fun `team split matches python for an odd player count`() {
        val match = match(
            players = listOf(
                PlayerVote("One", 10, 10.0),
                PlayerVote("Two", 10, 10.0),
                PlayerVote("Three", 10, 10.0),
                PlayerVote("Four", 10, 10.0),
                PlayerVote("Five", 10, 10.0),
            ),
            mvpIndex = null,
        )

        val teams = PlayerStats.build(listOf(match)).associate { it.name to it.team }

        assertEquals("ARS", teams["One"])
        assertEquals("ARS", teams["Two"])
        assertEquals("ARS", teams["Three"])
        assertEquals("CHE", teams["Four"])
        assertEquals("CHE", teams["Five"])
    }

    @Test
    fun `aggregates votes percentages matches and mvp count`() {
        val first = match(
            players = listOf(
                PlayerVote("Saka", 100, 40.0),
                PlayerVote("Opponent", 60, 60.0),
            ),
            mvpIndex = 0,
        )
        val second = match(
            players = listOf(
                PlayerVote("Saka", 200, 50.0),
                PlayerVote("Opponent", 50, 50.0),
            ),
            mvpIndex = 0,
        )

        val stat = PlayerStats.build(listOf(first, second))
            .single { it.key == "ARS Saka" }

        assertEquals(2, stat.mvpCount)
        assertEquals(2, stat.over10PctMatches)
        assertEquals(300L, stat.totalVotes)
        assertEquals(90.0, stat.totalPercentage, 0.0)
        assertEquals(45.0, stat.avgPct, 0.0)
    }

    @Test
    fun `average uses python style half-even rounding`() {
        val matches = listOf(
            25.0, 25.0, 25.0, 25.0, 25.0, 25.0, 25.0, 26.0,
        ).map { percentage ->
            match(
                players = listOf(PlayerVote("Saka", 1, percentage)),
                mvpIndex = null,
            )
        }

        val stat = PlayerStats.build(matches).single()

        assertEquals(201.0, stat.totalPercentage, 0.0)
        assertEquals(25.12, stat.avgPct, 0.0)
    }

    @Test
    fun `invalid names and invalid mvp indexes do not contribute`() {
        val invalid = match(name = "Goal of the Month", mvpIndex = 0)
        val invalidMvp = match(mvpIndex = 99)

        val stat = PlayerStats.build(listOf(invalid, invalidMvp)).single()

        assertEquals(0, stat.mvpCount)
        assertEquals(1, stat.over10PctMatches)
    }

    @Test
    fun `rows with the same player id merge even when names differ`() {
        val first = match(
            teamA = "Manchester United",
            players = listOf(
                PlayerVote(
                    "Bruno Borges Fernandes",
                    100,
                    40.0,
                    playerId = "141746",
                ),
                PlayerVote("Opponent", 60, 60.0, playerId = "999"),
            ),
            mvpIndex = 0,
        )
        val second = match(
            teamA = "Manchester United",
            players = listOf(
                PlayerVote("Bruno Fernandes", 200, 50.0, playerId = "141746"),
                PlayerVote("Opponent", 50, 50.0, playerId = "999"),
            ),
            mvpIndex = 0,
        )

        val stats = PlayerStats.build(listOf(first, second))

        val bruno = stats.single { it.playerId == "141746" }
        assertEquals("Bruno Fernandes", bruno.name)
        assertEquals("MUN Bruno Fernandes", bruno.key)
        assertEquals(2, bruno.mvpCount)
        assertEquals(2, bruno.over10PctMatches)
        assertEquals(300L, bruno.totalVotes)
        assertEquals(45.0, bruno.avgPct, 0.0)
        assertTrue(stats.none { it.name == "Bruno Borges Fernandes" })
    }

    @Test
    fun `sort uses field direction then player key`() {
        val players = listOf(
            stat("ARS A", mvpCount = 1, votes = 500),
            stat("ARS B", mvpCount = 2, votes = 100),
            stat("ARS C", mvpCount = 2, votes = 100),
        )

        assertEquals(
            listOf("ARS B", "ARS C", "ARS A"),
            PlayerStats.sort(players, PlayerSortField.MVP_COUNT).map { it.key },
        )
        assertEquals(
            listOf("ARS A", "ARS B", "ARS C"),
            PlayerStats.sort(players, PlayerSortField.MVP_COUNT, ascending = true)
                .map { it.key },
        )
        assertEquals(
            listOf("ARS A", "ARS B", "ARS C"),
            PlayerStats.sort(players, PlayerSortField.TOTAL_VOTES).map { it.key },
        )
    }

    @Test
    fun `suggested mvp ignores the current sort and breaks ties by votes`() {
        val players = listOf(
            stat("ARS A", mvpCount = 1, votes = 999),
            stat("ARS B", mvpCount = 2, votes = 100),
            stat("ARS C", mvpCount = 3, votes = 10),
        )

        assertEquals("ARS C", PlayerStats.suggestedMvp(players)?.key)
        assertEquals(
            "ARS B",
            PlayerStats.suggestedMvp(players.filter { it.key != "ARS C" })?.key,
        )
        assertEquals(
            "ARS A",
            PlayerStats.suggestedMvp(
                listOf(
                    stat("ARS B", mvpCount = 2, votes = 100),
                    stat("ARS A", mvpCount = 2, votes = 100),
                ),
            )?.key,
        )
    }

    @Test
    fun `team list is built from stats and sorted`() {
        val players = listOf(
            stat("WOL One", team = "WOL"),
            stat("ARS One", team = "ARS"),
            stat("CHE One", team = "CHE"),
            stat("ARS Two", team = "ARS"),
        )

        assertEquals(listOf("ARS", "CHE", "WOL"), PlayerStats.teams(players))
        assertTrue(PlayerStats.teams(emptyList()).isEmpty())
    }

    private fun match(
        name: String = "MOTM: Arsenal vs Chelsea 2025-08-16",
        teamA: String = "Arsenal",
        teamB: String = "Chelsea",
        players: List<PlayerVote> = listOf(PlayerVote("Saka", 10, 10.0)),
        mvpIndex: Int? = 0,
    ) = Match(
        configId = "config",
        startAtIso = "2025-08-16T13:25:17Z",
        season = "2025-2026",
        name = name,
        teamA = teamA,
        teamB = teamB,
        mvpIndex = mvpIndex,
        players = players,
    )

    private fun stat(
        key: String,
        team: String = key.take(3),
        mvpCount: Int = 0,
        votes: Long = 0,
    ) = PlayerStat(
        key = key,
        name = key.substringAfter(' '),
        team = team,
        mvpCount = mvpCount,
        over10PctMatches = 1,
        totalVotes = votes,
        totalPercentage = 10.0,
        avgPct = 10.0,
    )
}
