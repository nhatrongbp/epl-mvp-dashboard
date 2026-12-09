package com.nhatrongbp.eplmvp.domain

/**
 * One player row in a match detail vote breakdown.
 *
 * [index] is the original stored index. Team and winner mapping must always use
 * that index; only the presentation order changes (votes descending).
 */
data class MatchVoteRow(
    val index: Int,
    val name: String,
    val teamCode: String,
    val votes: Long,
    val percentage: Double,
    val isWinner: Boolean,
)

/** Vote-breakdown rules mirrored from `views/dashboard.render_match_detail`. */
object MatchVotes {
    fun rows(match: Match): List<MatchVoteRow> {
        val winnerIndex = match.validMvpIndex()
        return match.players
            .mapIndexed { index, player ->
                MatchVoteRow(
                    index = index,
                    name = player.name,
                    teamCode = TeamCodes.prefix(match.teamNameForIndex(index)),
                    votes = player.votes,
                    percentage = player.percentage,
                    isWinner = index == winnerIndex,
                )
            }
            .sortedWith(
                compareByDescending<MatchVoteRow> { it.votes }
                    .thenBy { it.index },
            )
    }

    /** Winner by `mvp_index`; null when the stored index is out of range. */
    fun winner(match: Match): MatchVoteRow? =
        rows(match).firstOrNull { it.isWinner }
}
