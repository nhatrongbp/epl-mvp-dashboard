package com.nhatrongbp.eplmvp.data.repo

import com.nhatrongbp.eplmvp.data.seed.SeedImporter
import com.nhatrongbp.eplmvp.data.seed.SeedSource
import com.nhatrongbp.eplmvp.data.store.MatchFileStore
import com.nhatrongbp.eplmvp.domain.Match
import com.nhatrongbp.eplmvp.domain.PlayerRegistry
import com.nhatrongbp.eplmvp.domain.PlayerRegistryEntry
import com.nhatrongbp.eplmvp.domain.PlayerRegistryProvider
import com.nhatrongbp.eplmvp.domain.PlayerVote
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.TestScope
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
import java.io.InputStream
import java.nio.file.Files

@OptIn(ExperimentalCoroutinesApi::class)
class MatchRepositoryTest {
    private lateinit var tempDir: File

    @Before
    fun setUp() {
        tempDir = Files.createTempDirectory("match-repository").toFile()
    }

    @After
    fun tearDown() {
        tempDir.deleteRecursively()
    }

    @Test
    fun `seeds, computes stats and selects team matches`() = runTest {
        val older = match(
            configId = "older",
            startAtIso = "2025-08-16T13:25:17Z",
            teamA = "Arsenal",
            teamB = "Chelsea",
            players = listOf(
                PlayerVote("Saka", 40, 40.0),
                PlayerVote("Palmer", 60, 60.0),
            ),
            mvpIndex = 0,
        )
        val newer = match(
            configId = "newer",
            startAtIso = "2025-08-17T13:25:17Z",
            teamA = "Liverpool",
            teamB = "Arsenal",
            players = listOf(
                PlayerVote("Salah", 60, 60.0),
                PlayerVote("Saka", 40, 40.0),
            ),
            mvpIndex = 0,
        )

        val repository = repository(
            mapOf(
                "2025-2026.json" to listOf(older, newer)
                    .joinToString("\n") { JSON.encodeToString(Match.serializer(), it) } + "\n",
            ),
        )

        assertEquals(listOf("2025-2026"), repository.seasons())

        val data = repository.seasonData("2025-2026")
        assertEquals(2, data.matches.size)
        assertEquals(listOf("ARS", "CHE", "LIV"), data.teams)
        assertEquals(1, data.players.single { it.key == "ARS Saka" }.mvpCount)

        val arsenalMatches = repository.matchesForTeam("2025-2026", "ARS")
        assertEquals(listOf("newer", "older"), arsenalMatches.map { it.configId })
        assertFalse(arsenalMatches[0].isHomeTeam("ARS"))
        assertTrue(arsenalMatches[1].isHomeTeam("ARS"))
    }

    @Test
    fun `second read uses cache until invalidated`() = runTest {
        val repository = repository(
            mapOf(
                "2025-2026.json" to JSON.encodeToString(
                    Match.serializer(),
                    match(configId = "a"),
                ) + "\n",
            ),
        )

        assertEquals(1, repository.seasonData("2025-2026").matches.size)
        File(tempDir, "2025-2026.json").writeText(
            JSON.encodeToString(Match.serializer(), match(configId = "b")) + "\n",
        )

        assertEquals(1, repository.seasonData("2025-2026").matches.size)
        assertEquals("a", repository.seasonData("2025-2026").matches.single().configId)

        repository.invalidate("2025-2026")

        assertEquals("b", repository.seasonData("2025-2026").matches.single().configId)
    }

    @Test
    fun `reset deletes fetched seasons and restores the bundled seed`() = runTest {
        val repository = repository(
            mapOf(
                "2025-2026.json" to JSON.encodeToString(
                    Match.serializer(),
                    match(configId = "seed"),
                ) + "\n",
            ),
        )
        assertEquals(listOf("2025-2026"), repository.seasons())

        repository.saveMatch(
            match(
                configId = "fetched",
                startAtIso = "2026-08-21T20:52:16Z",
            ).copy(season = null),
        )
        assertEquals(
            listOf("2026-2027", "2025-2026"),
            repository.seasons(),
        )
        val versionBeforeReset = repository.dataVersion.value

        repository.resetToSeed()

        assertEquals(listOf("2025-2026"), repository.seasons())
        assertEquals(
            listOf("seed"),
            repository.seasonData("2025-2026", forceReload = true)
                .matches.map { it.configId },
        )
        assertEquals(versionBeforeReset + 1, repository.dataVersion.value)
    }

    @Test
    fun `season overviews report counts dates and sizes`() = runTest {
        val repository = repository(
            mapOf(
                "2025-2026.json" to listOf(
                    match(configId = "older", startAtIso = "2025-08-16T13:25:17Z"),
                    match(configId = "newer", startAtIso = "2025-08-17T13:25:17Z"),
                ).joinToString("\n") { JSON.encodeToString(Match.serializer(), it) } + "\n",
            ),
        )

        val overview = repository.seasonOverviews().single()

        assertEquals("2025-2026", overview.season)
        assertEquals(2, overview.matchCount)
        assertEquals("2025-08-16T13:25:17Z", overview.firstDateIso)
        assertEquals("2025-08-17T13:25:17Z", overview.lastDateIso)
        assertTrue(overview.bytes > 0)
    }

    @Test
    fun `season data merges name variants through the registry`() = runTest {
        val older = match(
            configId = "older",
            startAtIso = "2025-08-16T13:25:17Z",
            teamA = "Manchester United",
            teamB = "Chelsea",
            players = listOf(
                PlayerVote("Bruno Borges Fernandes", 40, 40.0, playerId = "141746"),
                PlayerVote("Opponent", 60, 60.0, playerId = "999"),
            ),
        )
        val newer = match(
            configId = "newer",
            startAtIso = "2025-08-17T13:25:17Z",
            teamA = "Manchester United",
            teamB = "Chelsea",
            players = listOf(
                PlayerVote("Bruno Fernandes", 40, 40.0, playerId = "141746"),
                PlayerVote("Opponent", 60, 60.0, playerId = "999"),
            ),
        )
        val provider = object : PlayerRegistryProvider {
            override suspend fun get(): PlayerRegistry = PlayerRegistry.from(
                listOf(
                    PlayerRegistryEntry(
                        playerId = "141746",
                        displayName = "Bruno Fernandes",
                        names = listOf("Bruno Borges Fernandes", "Bruno Fernandes"),
                        imageUrl = "https://example.com/bruno.png",
                        statImageUrl = "https://example.com/bruno-stat.png",
                    ),
                ),
            )
        }
        val repository = repository(
            mapOf(
                "2025-2026.json" to listOf(older, newer)
                    .joinToString("\n") { JSON.encodeToString(Match.serializer(), it) } + "\n",
            ),
            registryProvider = provider,
        )

        val data = repository.seasonData("2025-2026")

        assertEquals("Bruno Fernandes", data.matches[0].players[0].name)
        assertEquals("Bruno Fernandes", data.matches[1].players[0].name)
        assertEquals("https://example.com/bruno.png", data.matches[0].players[0].imageUrl)
        val bruno = data.players.single { it.playerId == "141746" }
        assertEquals("MUN Bruno Fernandes", bruno.key)
        assertEquals(2, bruno.mvpCount)
        assertEquals(2, bruno.over10PctMatches)
    }

    private fun TestScope.repository(
        seeds: Map<String, String>,
        registryProvider: PlayerRegistryProvider = PlayerRegistryProvider.Empty,
    ): MatchRepository {
        val dispatcher = UnconfinedTestDispatcher(testScheduler)
        return MatchRepository(
            store = MatchFileStore(tempDir, ioDispatcher = dispatcher),
            seedImporter = SeedImporter(
                seedSource = FakeSeedSource(seeds),
                matchDir = tempDir,
                ioDispatcher = dispatcher,
            ),
            playerRegistryProvider = registryProvider,
        )
    }

    private fun match(
        configId: String,
        startAtIso: String = "2025-08-16T13:25:17Z",
        teamA: String = "Arsenal",
        teamB: String = "Chelsea",
        players: List<PlayerVote> = listOf(PlayerVote("Saka", 10, 100.0)),
        mvpIndex: Int? = 0,
    ) = Match(
        configId = configId,
        startAtIso = startAtIso,
        season = "2025-2026",
        name = "MOTM: $teamA vs $teamB",
        teamA = teamA,
        teamB = teamB,
        mvpIndex = mvpIndex,
        players = players,
    )

    private class FakeSeedSource(
        private val seeds: Map<String, String>,
    ) : SeedSource {
        override fun listSeedNames(): List<String> = seeds.keys.sorted()
        override fun openSeed(name: String): InputStream =
            seeds.getValue(name).toByteArray(Charsets.UTF_8).inputStream()
    }

    private companion object {
        val JSON = Json {
            ignoreUnknownKeys = true
            encodeDefaults = true
        }
    }
}
