package com.nhatrongbp.eplmvp.domain

import java.time.LocalDate
import java.time.LocalDateTime
import java.time.OffsetDateTime

/**
 * Season rules mirrored from the desktop `seasons.py` / `data_store.py`.
 *
 * A match starting in June or later belongs to the season starting that year;
 * earlier months belong to the season that started the previous year.
 */
object Seasons {
    const val UNKNOWN = "unknown"

    fun fromIso(startAtIso: String?): String? {
        val date = parseDate(startAtIso) ?: return null
        val startYear = if (date.monthValue >= 6) date.year else date.year - 1
        return "$startYear-${startYear + 1}"
    }

    /**
     * Season stored on the match, else derived from `start_at_iso`, else the
     * provided fallback (or `unknown`), matching `data_store.get_match_season`.
     */
    fun forMatch(
        startAtIso: String?,
        explicitSeason: String?,
        fallback: String? = null,
    ): String {
        val stored = explicitSeason?.takeIf { it.isNotEmpty() }
        if (stored != null) return stored
        return fromIso(startAtIso) ?: fallback ?: UNKNOWN
    }

    /** Case-sensitive so it matches `name.startswith("MOTM")` in Python. */
    fun isValidMatchName(name: String): Boolean = name.startsWith("MOTM")

    fun displayName(season: String): String =
        if (season == UNKNOWN) "Unknown" else season.replace('-', '/')

    /**
     * Parses the subset of ISO-8601 accepted by Python's `datetime.fromisoformat`
     * after the desktop's `Z` -> `+00:00` replacement.
     */
    internal fun parseDate(value: String?): LocalDate? {
        if (value.isNullOrBlank()) return null
        val normalized = normalizeIso(value)
        return runCatching { OffsetDateTime.parse(normalized).toLocalDate() }
            .getOrNull()
            ?: runCatching { LocalDateTime.parse(normalized).toLocalDate() }
                .getOrNull()
            ?: runCatching { LocalDate.parse(normalized) }
                .getOrNull()
    }

    private fun normalizeIso(value: String): String {
        var text = value.replace("Z", "+00:00")

        // Python accepts a space between the date and time.
        val spaceIndex = text.indexOf(' ')
        if (spaceIndex > 0) {
            text = text.substring(0, spaceIndex) + "T" + text.substring(spaceIndex + 1)
        }

        // Python accepts +HHMM; java.time expects +HH:MM.
        val compactOffset = COMPACT_OFFSET.find(text)
        if (compactOffset != null) {
            val (hours, minutes) = compactOffset.destructured
            text = text.substring(0, compactOffset.range.first) + "$hours:$minutes"
        }

        return text
    }

    private val COMPACT_OFFSET = Regex("([+-]\\d{2})(\\d{2})$")
}
