package com.nhatrongbp.eplmvp.data.repo

import com.nhatrongbp.eplmvp.data.seed.SeedImporter
import com.nhatrongbp.eplmvp.data.store.MatchFileStore
import com.nhatrongbp.eplmvp.domain.Match
import com.nhatrongbp.eplmvp.domain.MatchSelection
import com.nhatrongbp.eplmvp.domain.PlayerRegistryProvider
import com.nhatrongbp.eplmvp.domain.PlayerStat
import com.nhatrongbp.eplmvp.domain.PlayerStats
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/** Everything the Players and Matches screens need for one season. */
data class SeasonData(
    val season: String,
    val matches: List<Match>,
    val players: List<PlayerStat>,
    val teams: List<String>,
)

/** Local file stats shown on the Data tab. */
data class SeasonOverview(
    val season: String,
    val matchCount: Int,
    val firstDateIso: String?,
    val lastDateIso: String?,
    val bytes: Long,
)

/**
 * Coordinates the local store, seed import and in-memory season cache.
 * Fetching writes through [saveMatch] and then calls [notifyExternalWrite] so
 * both the repository cache and every observing ViewModel refresh.
 */
class MatchRepository(
    private val store: MatchFileStore,
    private val seedImporter: SeedImporter,
    private val playerRegistryProvider: PlayerRegistryProvider = PlayerRegistryProvider.Empty,
) {
    private val seedMutex = Mutex()
    private val cacheMutex = Mutex()
    private val seasonCache = mutableMapOf<String, SeasonData>()

    private val _dataVersion = MutableStateFlow(0L)
    val dataVersion: StateFlow<Long> = _dataVersion.asStateFlow()

    @Volatile
    private var seedsReady = false

    suspend fun ensureSeeded() {
        if (seedsReady) return
        seedMutex.withLock {
            if (seedsReady) return
            seedImporter.importMissingSeeds()
            store.invalidate()
            seedsReady = true
        }
    }

    suspend fun seasons(): List<String> {
        ensureSeeded()
        return store.listSeasons()
    }

    suspend fun seasonData(
        season: String,
        forceReload: Boolean = false,
    ): SeasonData {
        ensureSeeded()

        if (!forceReload) {
            val cached = cacheMutex.withLock { seasonCache[season] }
            if (cached != null) return cached
        }

        val matches = playerRegistryProvider.get().resolveMatches(
            store.loadMatches(season, forceReload = forceReload),
        )
        val players = PlayerStats.build(matches)
        val data = SeasonData(
            season = season,
            matches = matches,
            players = players,
            teams = PlayerStats.teams(players),
        )
        cacheMutex.withLock { seasonCache[season] = data }
        return data
    }

    suspend fun matchesForTeam(
        season: String,
        teamCode: String,
        forceReload: Boolean = false,
    ): List<Match> = MatchSelection.forTeam(
        matches = seasonData(season, forceReload).matches,
        teamCode = teamCode,
    )

    /** Config ids already stored, grouped by season, as `load_indexes` does. */
    suspend fun existingConfigIds(): Map<String, Set<String>> {
        ensureSeeded()
        return store.listSeasons().associateWith { season ->
            store.loadMatches(season)
                .mapTo(mutableSetOf()) { it.configId }
        }
    }

    /** Persists one fetched match; returns the season file it was written to. */
    suspend fun saveMatch(match: Match): String = store.upsertMatch(match)

    /**
     * Drops every cached season after the fetch pipeline wrote files directly
     * through [saveMatch], then bumps [dataVersion] so UI collectors reload.
     */
    suspend fun notifyExternalWrite() {
        store.invalidate()
        cacheMutex.withLock { seasonCache.clear() }
        _dataVersion.update { it + 1 }
    }

    /** Deletes local season files and re-imports the APK seed snapshot. */
    suspend fun resetToSeed() {
        seedMutex.withLock {
            store.clearAllSeasons()
            seedImporter.importSeeds(overwrite = true)
            store.invalidate()
            cacheMutex.withLock { seasonCache.clear() }
            seedsReady = true
            _dataVersion.update { it + 1 }
        }
    }

    /** Match counts, date ranges and file sizes for the Data tab. */
    suspend fun seasonOverviews(): List<SeasonOverview> {
        ensureSeeded()
        return store.listSeasons().map { season ->
            val matches = store.loadMatches(season)
            SeasonOverview(
                season = season,
                matchCount = matches.size,
                firstDateIso = matches.firstOrNull()?.startAtIso,
                lastDateIso = matches.lastOrNull()?.startAtIso,
                bytes = store.fileSize(season),
            )
        }
    }

    suspend fun invalidate(season: String? = null) {
        cacheMutex.withLock {
            if (season == null) {
                seasonCache.clear()
            } else {
                seasonCache.remove(season)
            }
        }
        store.invalidate(season)
    }
}
