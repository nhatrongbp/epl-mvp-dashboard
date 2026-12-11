package com.nhatrongbp.eplmvp.domain

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * One MOTM match row. Field names and meanings mirror the desktop NDJSON rows,
 * including the Python side's camelCase `teamA` / `teamB` keys.
 */
@Serializable
data class Match(
    @SerialName("opta_id")
    val optaId: String? = null,
    @SerialName("config_id")
    val configId: String = "",
    @SerialName("start_at_iso")
    val startAtIso: String? = null,
    val season: String? = null,
    val name: String = "",
    @SerialName("teamA")
    val teamA: String = "",
    @SerialName("teamB")
    val teamB: String = "",
    @SerialName("mvp_index")
    val mvpIndex: Int? = null,
    val players: List<PlayerVote> = emptyList(),
) {
    fun isValidMotm(): Boolean = Seasons.isValidMatchName(name)

    fun isInvolving(teamCode: String): Boolean =
        TeamCodes.prefix(teamA) == teamCode || TeamCodes.prefix(teamB) == teamCode

    /**
     * Players are split at the midpoint, matching `index < len(players) / 2`.
     * The integer form below is equivalent for odd player counts too.
     */
    fun teamNameForIndex(index: Int): String =
        if (index * 2 < players.size) teamA else teamB

    fun validMvpIndex(): Int? = mvpIndex?.takeIf { it in players.indices }

    fun mvpPlayer(): PlayerVote? = validMvpIndex()?.let(players::get)

    fun totalVotes(): Long = players.sumOf { it.votes }

    fun isHomeTeam(teamCode: String): Boolean =
        TeamCodes.prefix(teamA) == teamCode
}

@Serializable
data class PlayerVote(
    val name: String = "Unknown",
    val votes: Long = 0,
    val percentage: Double = 0.0,
    @SerialName("player_id")
    val playerId: String? = null,
    @SerialName("image_url")
    val imageUrl: String? = null,
    @SerialName("stat_image_url")
    val statImageUrl: String? = null,
)
