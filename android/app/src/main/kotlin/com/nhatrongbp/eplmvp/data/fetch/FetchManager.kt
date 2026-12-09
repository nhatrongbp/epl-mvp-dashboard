package com.nhatrongbp.eplmvp.data.fetch

import com.nhatrongbp.eplmvp.data.api.MonterosaClient
import com.nhatrongbp.eplmvp.data.api.MonterosaMapper
import com.nhatrongbp.eplmvp.data.prefs.FetchHistoryStore
import com.nhatrongbp.eplmvp.data.repo.MatchRepository
import com.nhatrongbp.eplmvp.domain.Seasons
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.TreeSet
import kotlin.random.Random

/**
 * Application-scoped fetch pipeline. Mirrors `fetch_data.run_fetch`:
 * download the listing, filter MOTM events, skip matches already stored,
 * download details with retry, and upsert one match at a time so a kill in the
 * middle never corrupts a season file or loses completed work.
 */
class FetchManager(
    private val api: MonterosaClient,
    private val repository: MatchRepository,
    private val historyStore: FetchHistoryStore,
    private val scope: CoroutineScope,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    private val now: () -> Long = System::currentTimeMillis,
    private val random: Random = Random.Default,
) {
    private val _state = MutableStateFlow<FetchState>(FetchState.Idle)
    val state: StateFlow<FetchState> = _state.asStateFlow()

    private var job: Job? = null

    @Volatile
    private var activeToken: Any? = null

    fun start(forceRefresh: Boolean = false) {
        if (job?.isActive == true) return

        val token = Any()
        activeToken = token
        _state.value = FetchState.Running(stage = FetchStage.LISTING)

        job = scope.launch(ioDispatcher) {
            try {
                val summary = runFetch(forceRefresh, token)
                if (activeToken === token) {
                    _state.value = FetchState.Done(summary)
                }
            } catch (e: CancellationException) {
                if (activeToken === token) {
                    _state.value = FetchState.Idle
                }
                throw e
            } catch (e: Exception) {
                if (activeToken === token) {
                    _state.value = FetchState.Error(
                        message = e.message ?: e::class.java.simpleName,
                        forceRefresh = forceRefresh,
                    )
                }
            }
        }
    }

    /** Cancels the running job; already-written matches stay on disk. */
    fun cancel() {
        val running = job
        if (running?.isActive != true) return
        activeToken = null
        running.cancel()
        _state.value = FetchState.Idle
    }

    /** Clears a Done/Error card after a reset; does nothing during a fetch. */
    fun clearCompletedState() {
        if (job?.isActive != true) {
            _state.value = FetchState.Idle
        }
    }

    private suspend fun runFetch(
        forceRefresh: Boolean,
        token: Any,
    ): FetchSummary {
        var wroteAny = false
        try {
            val events = withRetries(LISTING_ATTEMPTS) { api.fetchListings() }
            val validEvents = events.filter { Seasons.isValidMatchName(it.name) }
            val total = validEvents.size
            val existing = repository.existingConfigIds().toMutableMap()

            var saved = 0
            var skipped = 0
            var failed = 0
            val failedMatches = mutableListOf<FailedMatch>()
            val savedSeasons = TreeSet<String>()

            for ((index, event) in validEvents.withIndex()) {
                val position = index + 1
                val configId = event.configId?.takeIf { it.isNotBlank() }

                if (configId == null) {
                    failed++
                    failedMatches += FailedMatch(configId = MISSING_ID, name = event.name)
                    publish(
                        token = token,
                        stage = FetchStage.FAILED,
                        position = position,
                        total = total,
                        saved = saved,
                        skipped = skipped,
                        failed = failed,
                        currentMatchName = event.name,
                    )
                    continue
                }

                val season = Seasons.fromIso(event.startAtIso) ?: Seasons.UNKNOWN
                if (!forceRefresh && existing[season]?.contains(configId) == true) {
                    skipped++
                    publish(
                        token = token,
                        stage = FetchStage.SKIPPED,
                        position = position,
                        total = total,
                        saved = saved,
                        skipped = skipped,
                        failed = failed,
                        currentMatchName = event.name,
                    )
                    continue
                }

                publish(
                    token = token,
                    stage = FetchStage.FETCHING,
                    position = position,
                    total = total,
                    saved = saved,
                    skipped = skipped,
                    failed = failed,
                    currentMatchName = event.name,
                )

                val savedSeason = try {
                    val detail = withRetries(DETAIL_ATTEMPTS) {
                        api.fetchHistory(configId)
                    }
                    val match = MonterosaMapper.toMatch(event, detail)
                    repository.saveMatch(match)
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                    failed++
                    failedMatches += FailedMatch(configId = configId, name = event.name)
                    publish(
                        token = token,
                        stage = FetchStage.FAILED,
                        position = position,
                        total = total,
                        saved = saved,
                        skipped = skipped,
                        failed = failed,
                        currentMatchName = event.name,
                    )
                    continue
                }

                wroteAny = true
                saved++
                savedSeasons += savedSeason
                existing[savedSeason] = existing[savedSeason].orEmpty() + configId
                publish(
                    token = token,
                    stage = FetchStage.SAVED,
                    position = position,
                    total = total,
                    saved = saved,
                    skipped = skipped,
                    failed = failed,
                    currentMatchName = event.name,
                )
            }

            val summary = FetchSummary(
                fetchedAtEpochMs = now(),
                forced = forceRefresh,
                totalEvents = events.size,
                validEvents = total,
                notMotm = events.size - total,
                saved = saved,
                skipped = skipped,
                failed = failed,
                failedMatches = failedMatches.toList(),
                seasons = savedSeasons.toList(),
            )

            // A history write must not turn a successful fetch into an error.
            try {
                historyStore.recordFetch(summary)
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                // Keep the saved matches even if preferences fail.
            }
            return summary
        } finally {
            if (wroteAny) {
                runCatching {
                    withContext(NonCancellable) {
                        repository.notifyExternalWrite()
                    }
                }
            }
        }
    }

    private fun publish(
        token: Any,
        stage: FetchStage,
        position: Int,
        total: Int,
        saved: Int,
        skipped: Int,
        failed: Int,
        currentMatchName: String?,
    ) {
        if (activeToken !== token) return
        _state.value = FetchState.Running(
            stage = stage,
            position = position,
            total = total,
            saved = saved,
            skipped = skipped,
            failed = failed,
            currentMatchName = currentMatchName,
        )
    }

    private suspend fun <T> withRetries(
        attempts: Int,
        block: suspend () -> T,
    ): T {
        var lastError: Exception? = null
        for (attempt in 0 until attempts) {
            try {
                return block()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                lastError = e
                if (attempt < attempts - 1) {
                    // Same backoff shape as the desktop script:
                    // 2^attempt + random(2..4) seconds.
                    val seconds = (1L shl attempt) + random.nextLong(2, 5)
                    delay(seconds * 1_000L)
                }
            }
        }
        throw lastError ?: IllegalStateException("fetch retries exhausted")
    }

    private companion object {
        const val LISTING_ATTEMPTS = 8
        const val DETAIL_ATTEMPTS = 3
        const val MISSING_ID = "—"
    }
}
