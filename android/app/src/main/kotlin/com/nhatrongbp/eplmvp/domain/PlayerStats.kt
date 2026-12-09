package com.nhatrongbp.eplmvp.domain

import java.math.BigDecimal
import java.math.RoundingMode

/**
 * A player aggregate keyed by `"{team_code} {player_name}"`, exactly like the
 * desktop dashboard's `player` column.
 */
data class PlayerStat(
    val key: String,
    val name: String,
    val team: String,
    val mvpCount: Int,
    val over10PctMatches: Int,
    val totalVotes: Long,
    val totalPercentage: Double,
    val avgPct: Double,
)

enum class PlayerSortField {
    MVP_COUNT,
    OVER_10_PCT_MATCHES,
    TOTAL_VOTES,
    TOTAL_PERCENTAGE,
    AVG_PCT,
}

/** Mirrors `player_stats.build_player_stats` and `player_stats.add_derived_metrics`. */
object PlayerStats {
    fun build(matches: List<Match>): List<PlayerStat> {
        val accumulators = LinkedHashMap<String, Accumulator>()

        for (match in matches) {
            if (!match.isValidMotm()) continue

            val midpoint = match.players.size / 2.0
            match.players.forEachIndexed { index, player ->
                if (player.percentage < MIN_PERCENTAGE) return@forEachIndexed

                val teamName = if (index < midpoint) match.teamA else match.teamB
                val team = TeamCodes.prefix(teamName)
                val key = "$team ${player.name}"

                val accumulator = accumulators.getOrPut(key) {
                    Accumulator(name = player.name, team = team)
                }
                accumulator.totalVotes += player.votes
                accumulator.totalPercentage += player.percentage
                accumulator.over10PctMatches += 1
                if (match.mvpIndex == index) accumulator.mvpCount += 1
            }
        }

        return accumulators.map { (key, accumulator) ->
            val matchesOverThreshold = accumulator.over10PctMatches
            PlayerStat(
                key = key,
                name = accumulator.name,
                team = accumulator.team,
                mvpCount = accumulator.mvpCount,
                over10PctMatches = matchesOverThreshold,
                totalVotes = accumulator.totalVotes,
                totalPercentage = accumulator.totalPercentage,
                avgPct = average(accumulator.totalPercentage, matchesOverThreshold),
            )
        }
    }

    /** Sort choices from the plan; the player key is always the final tie-break. */
    fun sort(
        players: List<PlayerStat>,
        field: PlayerSortField,
        ascending: Boolean = false,
    ): List<PlayerStat> {
        val primary = when (field) {
            PlayerSortField.MVP_COUNT -> compareBy<PlayerStat> { it.mvpCount }
            PlayerSortField.OVER_10_PCT_MATCHES -> compareBy { it.over10PctMatches }
            PlayerSortField.TOTAL_VOTES -> compareBy { it.totalVotes }
            PlayerSortField.TOTAL_PERCENTAGE -> compareBy { it.totalPercentage }
            PlayerSortField.AVG_PCT -> compareBy { it.avgPct }
        }
        val ordered = if (ascending) primary else primary.reversed()
        return players.sortedWith(ordered.thenBy { it.key })
    }

    /**
     * Plan 7.7: always pick the highest MOTM count, then total votes, no matter
     * which sort the player list currently uses.
     */
    fun suggestedMvp(players: List<PlayerStat>): PlayerStat? =
        players.sortedWith(
            compareByDescending<PlayerStat> { it.mvpCount }
                .thenByDescending { it.totalVotes }
                .thenBy { it.key },
        ).firstOrNull()

    /** Desktop builds the team list from player stats, sorted by team code. */
    fun teams(players: List<PlayerStat>): List<String> =
        players.map { it.team }.distinct().sorted()

    private fun average(totalPercentage: Double, matchCount: Int): Double {
        if (matchCount == 0) return 0.0
        return BigDecimal.valueOf(totalPercentage)
            .divide(BigDecimal.valueOf(matchCount.toLong()), 2, RoundingMode.HALF_EVEN)
            .toDouble()
    }

    private const val MIN_PERCENTAGE = 10.0

    private class Accumulator(
        val name: String,
        val team: String,
    ) {
        var mvpCount: Int = 0
        var totalVotes: Long = 0
        var totalPercentage: Double = 0.0
        var over10PctMatches: Int = 0
    }
}
