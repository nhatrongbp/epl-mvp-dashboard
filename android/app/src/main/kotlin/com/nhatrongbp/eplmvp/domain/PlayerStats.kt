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
    val playerId: String? = null,
    val imageUrl: String? = null,
    val statImageUrl: String? = null,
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
                val playerId = player.playerId?.trim()?.takeIf { it.isNotEmpty() }
                val name = player.name.trim().ifEmpty { "Unknown" }
                val identity = playerId ?: name

                val accumulator = accumulators.getOrPut("$team|$identity") {
                    Accumulator(team = team, identity = identity)
                }
                accumulator.names += name
                accumulator.playerId = accumulator.playerId ?: playerId
                accumulator.imageUrl = accumulator.imageUrl ?: player.imageUrl
                accumulator.statImageUrl = accumulator.statImageUrl ?: player.statImageUrl
                accumulator.totalVotes += player.votes
                accumulator.totalPercentage += player.percentage
                accumulator.over10PctMatches += 1
                if (match.mvpIndex == index) accumulator.mvpCount += 1
            }
        }

        val usedKeys = HashSet<String>()
        return accumulators.values.map { accumulator ->
            val displayName = accumulator.names.minWithOrNull(NAME_ORDER)
                ?: accumulator.identity
            val key = "${accumulator.team} $displayName"
            require(usedKeys.add(key)) {
                "player key collision for '$key'; regenerate the player registry"
            }

            PlayerStat(
                key = key,
                name = displayName,
                team = accumulator.team,
                mvpCount = accumulator.mvpCount,
                over10PctMatches = accumulator.over10PctMatches,
                totalVotes = accumulator.totalVotes,
                totalPercentage = accumulator.totalPercentage,
                avgPct = average(
                    accumulator.totalPercentage,
                    accumulator.over10PctMatches,
                ),
                playerId = accumulator.playerId,
                imageUrl = accumulator.imageUrl,
                statImageUrl = accumulator.statImageUrl,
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

    private val NAME_ORDER: Comparator<String> =
        compareBy<String> { it.length }.thenBy { it }

    private class Accumulator(
        val team: String,
        val identity: String,
    ) {
        val names = linkedSetOf<String>()
        var playerId: String? = null
        var imageUrl: String? = null
        var statImageUrl: String? = null
        var mvpCount: Int = 0
        var totalVotes: Long = 0
        var totalPercentage: Double = 0.0
        var over10PctMatches: Int = 0
    }
}
