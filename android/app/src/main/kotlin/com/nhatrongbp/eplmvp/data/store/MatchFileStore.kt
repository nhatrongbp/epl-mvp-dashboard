package com.nhatrongbp.eplmvp.data.store

import com.nhatrongbp.eplmvp.domain.Match
import com.nhatrongbp.eplmvp.domain.Seasons
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import java.io.File

/**
 * NDJSON storage for per-season match data, matching the desktop format:
 * one compact JSON object per line in `filesDir/matches/{season}.json`.
 *
 * Writes are deduplicated by `config_id`, sorted by `start_at_iso` then
 * `config_id`, and atomically renamed over the old file. A single [Mutex]
 * serializes all file operations; the same mutex is shared with
 * `SeedImporter` in production.
 */
class MatchFileStore(
    private val matchDir: File,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    private val mutex: Mutex = Mutex(),
) {
    private val json = Json {
        ignoreUnknownKeys = true
        coerceInputValues = true
        encodeDefaults = true
        explicitNulls = false
    }

    /** Parsed season files, invalidated after fetch/reset/seed import. */
    private val cache = mutableMapOf<String, List<Match>>()

    suspend fun listSeasons(): List<String> = withContext(ioDispatcher) {
        mutex.withLock { listSeasonsLocked() }
    }

    suspend fun loadMatches(
        season: String,
        forceReload: Boolean = false,
    ): List<Match> = withContext(ioDispatcher) {
        mutex.withLock {
            if (!forceReload) {
                cache[season]?.let { return@withLock it }
            }

            val path = seasonPath(season)
            if (!path.exists()) return@withLock emptyList()

            val matches = readMatches(path)
            cache[season] = matches
            matches
        }
    }

    suspend fun saveSeason(season: String, matches: List<Match>) {
        withContext(ioDispatcher) {
            mutex.withLock {
                writeSeasonLocked(season, matches)
            }
        }
    }

    /**
     * Inserts or replaces one match and returns the season it was written to,
     * mirroring `data_store.upsert_match`.
     */
    suspend fun upsertMatch(match: Match): String = withContext(ioDispatcher) {
        mutex.withLock {
            require(match.configId.isNotEmpty()) { "match is missing config_id" }

            val season = Seasons.forMatch(
                startAtIso = match.startAtIso,
                explicitSeason = match.season,
            )
            val normalized = match.copy(season = season)
            val index = LinkedHashMap<String, Match>()
            loadMatchesLocked(season).forEach { index[it.configId] = it }
            index[normalized.configId] = normalized

            writeSeasonLocked(season, index.values)
            season
        }
    }

    /** Clears cached season contents after a fetch, reset or seed import. */
    suspend fun invalidate(season: String? = null) {
        mutex.withLock {
            if (season == null) {
                cache.clear()
            } else {
                cache.remove(season)
            }
        }
    }

    /**
     * Removes every local season file. Used by "reset to seed" before the
     * bundled snapshot is imported again.
     */
    suspend fun clearAllSeasons() {
        withContext(ioDispatcher) {
            mutex.withLock {
                matchDir.listFiles()?.forEach { file ->
                    val isSeasonFile = file.isFile &&
                        (file.name.endsWith(".json") || file.name.endsWith(".json.tmp"))
                    if (isSeasonFile) {
                        file.delete()
                    }
                }
                cache.clear()
            }
        }
    }

    /** On-disk size of one season file, in bytes. */
    suspend fun fileSize(season: String): Long = withContext(ioDispatcher) {
        mutex.withLock {
            val path = seasonPath(season)
            if (path.exists()) path.length() else 0L
        }
    }

    private fun listSeasonsLocked(): List<String> {
        if (!matchDir.isDirectory) return emptyList()

        val seasons = matchDir.listFiles()
            ?.asSequence()
            ?.filter { it.isFile && it.name.endsWith(".json") }
            ?.map { it.name.removeSuffix(".json") }
            ?.sortedDescending()
            ?.toList()
            .orEmpty()

        val known = seasons.filter { it != Seasons.UNKNOWN }
        return if (Seasons.UNKNOWN in seasons) known + Seasons.UNKNOWN else known
    }

    private fun loadMatchesLocked(season: String): List<Match> =
        cache[season] ?: readMatches(seasonPath(season)).also { cache[season] = it }

    private fun readMatches(path: File): List<Match> {
        if (!path.exists()) return emptyList()

        return buildList {
            path.bufferedReader(Charsets.UTF_8).useLines { lines ->
                lines.forEach { line ->
                    val text = line.trim()
                    if (text.isEmpty()) return@forEach

                    val match = try {
                        json.decodeFromString<Match>(text)
                    } catch (_: IllegalArgumentException) {
                        null
                    }
                    if (match != null && match.configId.isNotEmpty()) {
                        add(match)
                    }
                }
            }
        }
    }

    private fun writeSeasonLocked(season: String, matches: Iterable<Match>) {
        require(!season.contains('/') && !season.contains('\\')) {
            "invalid season name: $season"
        }
        matchDir.mkdirs()

        val unique = LinkedHashMap<String, Match>()
        for (match in matches) {
            if (match.configId.isNotEmpty()) {
                unique[match.configId] = match
            }
        }

        val ordered = unique.values.sortedWith(
            compareBy<Match>(
                { it.startAtIso.orEmpty() },
                { it.configId },
            ),
        )

        val path = seasonPath(season)
        val tmp = File(matchDir, "${path.name}.tmp")
        try {
            tmp.outputStream().bufferedWriter(Charsets.UTF_8).use { writer ->
                for (match in ordered) {
                    writer.write(json.encodeToString(Match.serializer(), match))
                    writer.write("\n")
                }
            }
            replaceFile(tmp, path)
            cache[season] = ordered
        } finally {
            if (tmp.exists()) tmp.delete()
        }
    }

    private fun seasonPath(season: String): File = File(matchDir, "$season.json")
}
