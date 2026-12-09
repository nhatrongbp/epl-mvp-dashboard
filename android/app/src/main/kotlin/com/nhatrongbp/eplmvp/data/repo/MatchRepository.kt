package com.nhatrongbp.eplmvp.data.repo

import com.nhatrongbp.eplmvp.data.seed.SeedImporter
import com.nhatrongbp.eplmvp.data.store.MatchFileStore
import com.nhatrongbp.eplmvp.domain.Match
import com.nhatrongbp.eplmvp.domain.PlayerStat
import com.nhatrongbp.eplmvp.domain.PlayerStats
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/** Everything the Players and Matches screens need for one season. */
data class SeasonData(
    val season: String,
    val matches: List<Match>,
    val players: List<PlayerStat>,
    val teams: List<String>,
)

/**
 * Coordinates the local store, seed import and in-memory season cache.
 * Fetching is added in M4; this class is already the single source of truth
 * for reads so the UI never touches files directly.
 */
class MatchRepository(
    private val store: MatchFileStore,
    private val seedImporter: SeedImporter,
) {
    private val seedMutex = Mutex()
    private val cacheMutex = Mutex()
    private val seasonCache = mutableMapOf<String, SeasonData>()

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

        val matches = store.loadMatches(season, forceReload = forceReload)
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
    ): List<Match> =
        seasonData(season, forceReload)
            .matches
            .filter { it.isValidMotm() && it.isInvolving(teamCode) }
            .sortedByDescending { it.startAtIso.orEmpty() }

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
