package com.nhatrongbp.eplmvp.data.fetch

import com.nhatrongbp.eplmvp.data.api.HistoryDetail
import com.nhatrongbp.eplmvp.data.api.HistoryOption
import com.nhatrongbp.eplmvp.data.api.ListingEvent
import com.nhatrongbp.eplmvp.data.api.MonterosaClient
import com.nhatrongbp.eplmvp.data.api.PollResult
import com.nhatrongbp.eplmvp.data.prefs.FetchHistoryStore
import com.nhatrongbp.eplmvp.data.repo.MatchRepository
import com.nhatrongbp.eplmvp.data.seed.SeedImporter
import com.nhatrongbp.eplmvp.data.seed.SeedSource
import com.nhatrongbp.eplmvp.data.store.MatchFileStore
import com.nhatrongbp.eplmvp.domain.Match
import com.nhatrongbp.eplmvp.domain.PlayerVote
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.nio.file.Files
import kotlin.random.Random

@OptIn(ExperimentalCoroutinesApi::class)
class FetchManagerTest {
    private lateinit var tempDir: File

    @Before
    fun setUp() {
        tempDir = Files.createTempDirectory("fetch-manager").toFile()
    }

    @After
    fun tearDown() {
        tempDir.deleteRecursively()
    }

    @Test
    fun `skips matches already stored and saves the rest`() = runTest {
        val repository = repository()
        repository.saveMatch(savedMatch("existing"))

        val client = FakeClient(
            listings = listOf(event("existing"), event("new")),
            details = mapOf("new" to detail()),
        )
        val history = FakeHistoryStore()
        val manager = manager(repository, client, history)

        manager.start(forceRefresh = false)
        advanceUntilIdle()

        val summary = (manager.state.value as FetchState.Done).summary
        assertEquals(1, summary.saved)
        assertEquals(1, summary.skipped)
        assertEquals(0, summary.failed)
        assertEquals(1, client.detailCalls["new"])
        assertEquals(null, client.detailCalls["existing"])
        assertEquals(
            listOf("existing", "new"),
            repository.seasonData("2025-2026", forceReload = true)
                .matches.map { it.configId },
        )
        assertEquals(summary, history.lastRecorded)
        assertEquals(1L, repository.dataVersion.value)
    }

    @Test
    fun `force refresh downloads stored matches again`() = runTest {
        val repository = repository()
        repository.saveMatch(savedMatch("existing"))

        val client = FakeClient(
            listings = listOf(event("existing"), event("new")),
            details = mapOf(
                "existing" to detail(),
                "new" to detail(),
            ),
        )
        val manager = manager(repository, client, FakeHistoryStore())

        manager.start(forceRefresh = true)
        advanceUntilIdle()

        val summary = (manager.state.value as FetchState.Done).summary
        assertEquals(2, summary.saved)
        assertEquals(0, summary.skipped)
        assertEquals(true, summary.forced)
        assertEquals(1, client.detailCalls["existing"])
        assertEquals(1, client.detailCalls["new"])
    }

    @Test
    fun `retries a failing detail and then saves it`() = runTest {
        val repository = repository()
        val client = FakeClient(
            listings = listOf(event("new")),
            details = mapOf("new" to detail()),
            detailFailuresRemaining = 2,
        )
        val manager = manager(repository, client, FakeHistoryStore())

        manager.start()
        advanceUntilIdle()

        val summary = (manager.state.value as FetchState.Done).summary
        assertEquals(1, summary.saved)
        assertEquals(0, summary.failed)
        assertEquals(3, client.detailCalls["new"])
    }

    @Test
    fun `one failed match does not stop the rest of the job`() = runTest {
        val repository = repository()
        val client = FakeClient(
            listings = listOf(event("bad"), event("good")),
            details = mapOf("good" to detail()),
        )
        val history = FakeHistoryStore()
        val manager = manager(repository, client, history)

        manager.start()
        advanceUntilIdle()

        val summary = (manager.state.value as FetchState.Done).summary
        assertEquals(1, summary.saved)
        assertEquals(1, summary.failed)
        assertEquals(listOf("bad"), summary.failedMatches.map { it.configId })
        assertEquals(3, client.detailCalls["bad"])
        assertEquals(
            listOf("good"),
            repository.seasonData("2025-2026", forceReload = true)
                .matches.map { it.configId },
        )
        assertEquals(summary, history.lastRecorded)
    }

    @Test
    fun `listing failures exhaust eight attempts and reach the error state`() = runTest {
        val client = FakeClient(
            listings = listOf(event("new")),
            details = mapOf("new" to detail()),
            listingFailuresRemaining = 8,
        )
        val manager = manager(repository(), client, FakeHistoryStore())

        manager.start()
        advanceUntilIdle()

        assertTrue(manager.state.value is FetchState.Error)
        assertEquals(8, client.listingCalls)
        assertEquals(FetchTestTags.LISTING_ATTEMPTS, client.listingCalls)
    }

    @Test
    fun `cancel stops the job but keeps matches already written`() = runTest {
        val repository = repository()
        val client = FakeClient(
            listings = listOf(event("first"), event("blocked")),
            details = mapOf(
                "first" to detail(),
                "blocked" to detail(),
            ),
            blockConfigId = "blocked",
        )
        val manager = manager(repository, client, FakeHistoryStore())

        manager.start()
        runCurrent()
        assertTrue(manager.state.value is FetchState.Running)

        manager.cancel()
        advanceUntilIdle()

        assertTrue(manager.state.value is FetchState.Idle)
        assertEquals(
            listOf("first"),
            repository.seasonData("2025-2026", forceReload = true)
                .matches.map { it.configId },
        )
        assertEquals(1L, repository.dataVersion.value)
    }

    private fun TestScope.repository(): MatchRepository {
        val dispatcher = UnconfinedTestDispatcher(testScheduler)
        return MatchRepository(
            store = MatchFileStore(
                matchDir = tempDir,
                ioDispatcher = dispatcher,
            ),
            seedImporter = SeedImporter(
                seedSource = EmptySeedSource,
                matchDir = tempDir,
                ioDispatcher = dispatcher,
            ),
        )
    }

    private fun TestScope.manager(
        repository: MatchRepository,
        client: MonterosaClient,
        history: FetchHistoryStore,
    ): FetchManager = FetchManager(
        api = client,
        repository = repository,
        historyStore = history,
        scope = this,
        ioDispatcher = UnconfinedTestDispatcher(testScheduler),
        now = { FIXED_NOW },
        random = Random(0),
    )

    private fun event(
        configId: String,
        startAtIso: String = "2025-08-16T13:25:17Z",
    ) = ListingEvent(
        configId = configId,
        name = "MOTM: Arsenal vs Chelsea $configId",
        startAtIso = startAtIso,
        optaId = null,
    )

    private fun detail(teamA: String = "Arsenal") = HistoryDetail(
        name = "MOTM: $teamA vs Chelsea",
        teamA = teamA,
        teamB = "Chelsea",
        options = listOf(HistoryOption("Saka"), HistoryOption("Palmer")),
        results = listOf(PollResult(60, 60.0), PollResult(40, 40.0)),
    )

    private fun savedMatch(configId: String) = Match(
        configId = configId,
        startAtIso = "2025-08-16T13:25:17Z",
        season = "2025-2026",
        name = "MOTM: Arsenal vs Chelsea",
        teamA = "Arsenal",
        teamB = "Chelsea",
        mvpIndex = 0,
        players = listOf(PlayerVote("Saka", 10, 100.0)),
    )

    private class FakeClient(
        private val listings: List<ListingEvent>,
        private val details: Map<String, HistoryDetail>,
        var listingFailuresRemaining: Int = 0,
        var detailFailuresRemaining: Int = 0,
        private val blockConfigId: String? = null,
    ) : MonterosaClient {
        var listingCalls = 0
        val detailCalls = mutableMapOf<String, Int>()
        private val blockGate = CompletableDeferred<Unit>()

        override suspend fun fetchListings(): List<ListingEvent> {
            listingCalls++
            if (listingFailuresRemaining > 0) {
                listingFailuresRemaining--
                throw IOException("listing unavailable")
            }
            return listings
        }

        override suspend fun fetchHistory(configId: String): HistoryDetail {
            detailCalls[configId] = (detailCalls[configId] ?: 0) + 1
            if (configId == blockConfigId) {
                blockGate.await()
            }
            if (detailFailuresRemaining > 0) {
                detailFailuresRemaining--
                throw IOException("detail unavailable")
            }
            return details[configId] ?: throw IOException("missing detail")
        }
    }

    private class FakeHistoryStore : FetchHistoryStore {
        private val state = MutableStateFlow<FetchSummary?>(null)
        override val fetchHistory: Flow<FetchSummary?> = state
        var lastRecorded: FetchSummary? = null

        override suspend fun recordFetch(summary: FetchSummary) {
            lastRecorded = summary
            state.value = summary
        }

        override suspend fun clearFetchHistory() {
            lastRecorded = null
            state.value = null
        }
    }

    private object EmptySeedSource : SeedSource {
        override fun listSeedNames(): List<String> = emptyList()
        override fun openSeed(name: String): InputStream =
            throw IllegalArgumentException("no seed: $name")
    }

    private object FetchTestTags {
        const val LISTING_ATTEMPTS = 8
    }

    private companion object {
        const val FIXED_NOW = 1_700_000_000_000L
    }
}
