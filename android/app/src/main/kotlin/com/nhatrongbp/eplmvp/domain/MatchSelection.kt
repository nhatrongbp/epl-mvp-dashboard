package com.nhatrongbp.eplmvp.domain

/** Team match selection shared by the repository and dashboard ViewModel. */
object MatchSelection {
    fun forTeam(matches: List<Match>, teamCode: String): List<Match> =
        matches
            .filter { it.isValidMotm() && it.isInvolving(teamCode) }
            .sortedByDescending { it.startAtIso.orEmpty() }
}
