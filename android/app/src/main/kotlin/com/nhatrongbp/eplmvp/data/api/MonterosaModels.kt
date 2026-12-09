package com.nhatrongbp.eplmvp.data.api

/**
 * Parsed subset of one `listings.json` event. Fields that are missing in the
 * payload stay nullable so the fetch summary can report them like the desktop
 * script does.
 */
data class ListingEvent(
    val configId: String?,
    val name: String,
    val startAtIso: String?,
    val optaId: String?,
)

/**
 * Parsed subset of one `history.json` payload. The mapper validates the
 * options/results pair; parsing itself only tolerates absent blocks.
 */
data class HistoryDetail(
    val name: String?,
    val teamA: String?,
    val teamB: String?,
    val options: List<String>,
    val results: List<PollResult>,
)

data class PollResult(
    val votes: Long,
    val percentage: Double,
)
