package com.nhatrongbp.eplmvp.domain

import java.time.format.DateTimeFormatter

/**
 * The desktop formats match dates in the ISO string's own offset, not the
 * machine's timezone. Keep that behaviour so Android and desktop agree.
 */
object MatchDates {
    private val DISPLAY_FORMAT = DateTimeFormatter.ofPattern("dd/MM/yyyy")

    fun format(isoValue: String?): String? =
        Seasons.parseDate(isoValue)?.format(DISPLAY_FORMAT)
}
