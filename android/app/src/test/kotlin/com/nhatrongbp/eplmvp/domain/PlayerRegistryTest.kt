package com.nhatrongbp.eplmvp.domain

import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

class PlayerRegistryTest {
    private val json = Json { ignoreUnknownKeys = true }

    @Test
    fun `decodes payload and merges name variants by player id`() {
        val file = json.decodeFromString<PlayerRegistryFile>(
            """
            {
              "schema_version": 1,
              "players": [
                {
                  "player_id": "141746",
                  "display_name": "Bruno Fernandes",
                  "names": ["Bruno Borges Fernandes", "Bruno Fernandes"],
                  "image_url": "https://example.com/bruno.png",
                  "stat_image_url": "https://example.com/bruno-stat.png"
                }
              ]
            }
            """.trimIndent(),
        )
        val registry = PlayerRegistry.from(file.players)
        val match = match(
            players = listOf(
                PlayerVote("Bruno Borges Fernandes", 40, 40.0),
                PlayerVote("Opponent", 60, 60.0),
            ),
        )

        val resolved = registry.resolveMatches(listOf(match)).single()

        assertEquals("Bruno Fernandes", resolved.players[0].name)
        assertEquals("141746", resolved.players[0].playerId)
        assertEquals("https://example.com/bruno.png", resolved.players[0].imageUrl)
        assertEquals(
            "https://example.com/bruno-stat.png",
            resolved.players[0].statImageUrl,
        )
        assertEquals("Opponent", resolved.players[1].name)
        assertNull(resolved.players[1].playerId)
    }

    @Test
    fun `known player id wins and keeps row photo urls`() {
        val registry = PlayerRegistry.from(
            listOf(
                PlayerRegistryEntry(
                    playerId = "141746",
                    displayName = "Bruno Fernandes",
                    names = listOf("Bruno Fernandes"),
                    imageUrl = "registry-image",
                    statImageUrl = "registry-stat",
                ),
            ),
        )
        val match = match(
            players = listOf(
                PlayerVote(
                    "Bruno Fernandes",
                    40,
                    40.0,
                    playerId = "141746",
                    imageUrl = "row-image",
                    statImageUrl = "row-stat",
                ),
            ),
        )

        val resolved = registry.resolveMatches(listOf(match)).single().players.single()

        assertEquals("Bruno Fernandes", resolved.name)
        assertEquals("row-image", resolved.imageUrl)
        assertEquals("row-stat", resolved.statImageUrl)
    }

    @Test
    fun `unknown player id does not fall back to a name from another id`() {
        val registry = PlayerRegistry.from(
            listOf(
                PlayerRegistryEntry(
                    playerId = "1",
                    displayName = "Known",
                    names = listOf("Shared Name"),
                ),
            ),
        )
        val vote = PlayerVote("Shared Name", 10, 100.0, playerId = "2")

        val resolved = registry.resolveMatches(listOf(match(players = listOf(vote))))
            .single()
            .players
            .single()

        assertEquals("Shared Name", resolved.name)
        assertEquals("2", resolved.playerId)
    }

    @Test
    fun `empty registry returns the same match instances`() {
        val matches = listOf(match(players = listOf(PlayerVote("Saka", 10, 10.0))))

        assertSame(matches, PlayerRegistry.EMPTY.resolveMatches(matches))
    }

    @Test
    fun `name mapped to two player ids is rejected`() {
        val failure = runCatching {
            PlayerRegistry.from(
                listOf(
                    PlayerRegistryEntry("1", "One", listOf("Shared")),
                    PlayerRegistryEntry("2", "Two", listOf("Shared")),
                ),
            )
        }.exceptionOrNull()

        assertTrue(failure is IllegalArgumentException)
    }

    @Test
    fun `duplicate display name is rejected`() {
        val failure = runCatching {
            PlayerRegistry.from(
                listOf(
                    PlayerRegistryEntry("1", "Same", listOf("A")),
                    PlayerRegistryEntry("2", "Same", listOf("B")),
                ),
            )
        }.exceptionOrNull()

        assertTrue(failure is IllegalArgumentException)
    }

    private fun match(
        players: List<PlayerVote>,
    ) = Match(
        configId = "config",
        startAtIso = "2025-08-16T13:25:17Z",
        season = "2025-2026",
        name = "MOTM: Manchester United vs Chelsea 2025-08-16",
        teamA = "Manchester United",
        teamB = "Chelsea",
        mvpIndex = 0,
        players = players,
    )
}
