package com.nhatrongbp.eplmvp.data.store

import com.nhatrongbp.eplmvp.domain.Match
import com.nhatrongbp.eplmvp.domain.PlayerVote
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.Json
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import java.nio.file.Files

@OptIn(ExperimentalCoroutinesApi::class)
class MatchFileStoreTest {
    private lateinit var tempDir: File

    @Before
    fun setUp() {
        tempDir = Files.createTempDirectory("match-store").toFile()
    }

    @After
    fun tearDown() {
        tempDir.deleteRecursively()
    }

    @Test
    fun `lists seasons newest first with unknown last`() = runTest {
        listOf("2025-2026", "2026-2027", "2024-2025", "unknown").forEach {
            File(tempDir, "$it.json").writeText("")
        }
        File(tempDir, "notes.txt").writeText("ignored")
        File(tempDir, "2023-2024.json").mkdirs()

        val store = store()

        assertEquals(
            listOf("2026-2027", "2025-2026", "2024-2025", "unknown"),
            store.listSeasons(),
        )
    }

    @Test
    fun `missing season returns an empty list`() = runTest {
        assertEquals(emptyList<Match>(), store().loadMatches("2025-2026"))
    }

    @Test
    fun `save dedupes and sorts by start then config id`() = runTest {
        val first = match("a", "2025-08-16T10:00:00Z", votes = 1)
        val second = match("b", "2025-08-17T10:00:00Z", votes = 2)
        val updated = first.copy(players = listOf(PlayerVote("Updated", 99, 99.0)))

        val store = store()
        store.saveSeason("2025-2026", listOf(second, first, updated))

        val loaded = store.loadMatches("2025-2026", forceReload = true)
        assertEquals(listOf("a", "b"), loaded.map { it.configId })
        assertEquals(99L, loaded.first().players.single().votes)

        val lines = File(tempDir, "2025-2026.json")
            .readLines()
            .filter { it.isNotBlank() }
        assertEquals(2, lines.size)
        assertFalse(tempDir.listFiles().orEmpty().any { it.name.endsWith(".tmp") })
    }

    @Test
    fun `malformed lines and rows without config id are skipped`() = runTest {
        val valid = encode(match("ok", "2025-08-16T10:00:00Z"))
        File(tempDir, "2025-2026.json").writeText(
            """
            |not json at all
            |
            |{"config_id":""}
            |$valid
            |""".trimMargin(),
        )

        val loaded = store().loadMatches("2025-2026")

        assertEquals(listOf("ok"), loaded.map { it.configId })
    }

    @Test
    fun `upsert derives the season and replaces an existing row`() = runTest {
        val store = store()
        val season = store.upsertMatch(
            match(
                configId = "x",
                startAtIso = "2026-05-31T23:30:00Z",
                votes = 10,
                season = null,
            ),
        )

        assertEquals("2025-2026", season)
        val saved = store.loadMatches(season, forceReload = true).single()
        assertEquals("2025-2026", saved.season)
        assertEquals(10L, saved.players.single().votes)

        store.upsertMatch(saved.copy(players = listOf(PlayerVote("Saka", 77, 100.0))))

        val reloaded = store.loadMatches(season, forceReload = true)
        assertEquals(1, reloaded.size)
        assertEquals(77L, reloaded.single().players.single().votes)
    }

    @Test
    fun `cache serves old data until invalidated`() = runTest {
        File(tempDir, "2025-2026.json").writeText(
            encode(match("a", "2025-08-16T10:00:00Z")) + "\n",
        )
        val store = store()

        assertEquals(listOf("a"), store.loadMatches("2025-2026").map { it.configId })

        File(tempDir, "2025-2026.json").writeText(
            encode(match("b", "2025-08-17T10:00:00Z")) + "\n",
        )
        assertEquals(listOf("a"), store.loadMatches("2025-2026").map { it.configId })

        store.invalidate("2025-2026")

        assertEquals(listOf("b"), store.loadMatches("2025-2026").map { it.configId })
    }

    @Test
    fun `save rejects path-like season names`() = runTest {
        val failure = runCatching {
            store().saveSeason("../escape", emptyList())
        }.exceptionOrNull()

        assertTrue(failure is IllegalArgumentException)
    }

    @Test
    fun `old rows without player id or image fields still load`() = runTest {
        File(tempDir, "2025-2026.json").writeText(
            """
            {"config_id":"old","start_at_iso":"2025-08-16T13:25:17Z","season":"2025-2026","name":"MOTM: Arsenal vs Chelsea","teamA":"Arsenal","teamB":"Chelsea","mvp_index":0,"players":[{"name":"Saka","votes":10,"percentage":100.0}]}
            """.trimIndent() + "\n",
        )

        val player = store().loadMatches("2025-2026").single().players.single()

        assertEquals("Saka", player.name)
        assertEquals(null, player.playerId)
        assertEquals(null, player.imageUrl)
        assertEquals(null, player.statImageUrl)
    }

    @Test
    fun `null player metadata is not written to the season file`() = runTest {
        val store = store()
        store.saveSeason("2025-2026", listOf(match("a", "2025-08-16T10:00:00Z")))

        val line = File(tempDir, "2025-2026.json").readLines().single()

        assertFalse(line.contains("\"player_id\""))
        assertFalse(line.contains("\"image_url\""))
        assertFalse(line.contains("\"stat_image_url\""))
        assertFalse(line.contains("null"))
    }

    @Test
    fun `player metadata is persisted when present`() = runTest {
        val store = store()
        val match = match("a", "2025-08-16T10:00:00Z").copy(
            players = listOf(
                PlayerVote(
                    name = "Saka",
                    votes = 10,
                    percentage = 100.0,
                    playerId = "123",
                    imageUrl = "https://example.com/saka.png",
                    statImageUrl = "https://example.com/saka-stat.png",
                ),
            ),
        )
        store.saveSeason("2025-2026", listOf(match))

        val loaded = store.loadMatches("2025-2026", forceReload = true)
            .single()
            .players
            .single()

        assertEquals("123", loaded.playerId)
        assertEquals("https://example.com/saka.png", loaded.imageUrl)
        assertEquals("https://example.com/saka-stat.png", loaded.statImageUrl)
    }

    private fun TestScope.store() = MatchFileStore(
        matchDir = tempDir,
        ioDispatcher = UnconfinedTestDispatcher(testScheduler),
    )

    private fun match(
        configId: String,
        startAtIso: String,
        votes: Long = 1,
        season: String? = "2025-2026",
    ) = Match(
        configId = configId,
        startAtIso = startAtIso,
        season = season,
        name = "MOTM: Arsenal vs Chelsea",
        teamA = "Arsenal",
        teamB = "Chelsea",
        mvpIndex = 0,
        players = listOf(PlayerVote("Saka", votes, 100.0)),
    )

    private fun encode(match: Match): String =
        JSON.encodeToString(Match.serializer(), match)

    private companion object {
        val JSON = Json {
            ignoreUnknownKeys = true
            encodeDefaults = true
        }
    }
}
