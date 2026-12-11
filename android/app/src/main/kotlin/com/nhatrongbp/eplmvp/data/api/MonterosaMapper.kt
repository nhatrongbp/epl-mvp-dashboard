package com.nhatrongbp.eplmvp.data.api

import com.nhatrongbp.eplmvp.domain.Match
import com.nhatrongbp.eplmvp.domain.PlayerVote
import com.nhatrongbp.eplmvp.domain.Seasons

/** Raised when one listing/detail pair cannot be turned into a match row. */
class MatchMappingException(message: String) : Exception(message)

/**
 * Mirrors `fetch_data.transform_match` from the desktop script:
 * - `config_id` and the detail config name are required;
 * - `options.all` and `results` must have the same length;
 * - `mvp_index` is the first player with the highest vote count.
 */
object MonterosaMapper {
    fun toMatch(event: ListingEvent, detail: HistoryDetail): Match {
        val configId = event.configId?.takeIf { it.isNotBlank() }
            ?: throw MatchMappingException("missing config_id")

        val startAtIso = event.startAtIso?.takeIf { it.isNotBlank() }
        val season = if (startAtIso == null) {
            Seasons.UNKNOWN
        } else {
            Seasons.fromIso(startAtIso)
                ?: throw MatchMappingException("invalid start_at_iso: $startAtIso")
        }

        val name = detail.name?.takeIf { it.isNotBlank() }
            ?: throw MatchMappingException("missing config name")
        val teamA = detail.teamA?.takeIf { it.isNotBlank() }
            ?: throw MatchMappingException("missing teamA")
        val teamB = detail.teamB?.takeIf { it.isNotBlank() }
            ?: throw MatchMappingException("missing teamB")

        if (detail.options.size != detail.results.size) {
            throw MatchMappingException(
                "options/results length mismatch: " +
                    "${detail.options.size} vs ${detail.results.size}",
            )
        }

        var maxVotes = Long.MIN_VALUE
        var mvpIndex = -1
        val players = detail.options.mapIndexed { index, option ->
            val result = detail.results[index]
            // Strictly greater keeps the first player on a tie, matching the
            // desktop loop.
            if (result.votes > maxVotes) {
                maxVotes = result.votes
                mvpIndex = index
            }
            PlayerVote(
                name = option.text,
                votes = result.votes,
                percentage = result.percentage,
                playerId = option.playerId?.takeIf { it.isNotBlank() },
                imageUrl = option.imageUrl?.takeIf { it.isNotBlank() },
                statImageUrl = option.statImageUrl?.takeIf { it.isNotBlank() },
            )
        }

        return Match(
            optaId = event.optaId,
            configId = configId,
            startAtIso = startAtIso,
            season = season,
            name = name,
            teamA = teamA,
            teamB = teamB,
            mvpIndex = mvpIndex,
            players = players,
        )
    }
}
