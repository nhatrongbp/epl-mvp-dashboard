package com.nhatrongbp.eplmvp.ui.format

import androidx.compose.runtime.Composable
import androidx.compose.ui.res.stringResource
import com.nhatrongbp.eplmvp.R
import com.nhatrongbp.eplmvp.domain.Seasons
import java.text.NumberFormat
import java.util.Locale

fun formatVotes(value: Long, locale: Locale = Locale.getDefault()): String =
    NumberFormat.getIntegerInstance(locale).format(value)

fun formatPercent(value: Double, locale: Locale = Locale.getDefault()): String {
    val formatter = NumberFormat.getNumberInstance(locale).apply {
        minimumFractionDigits = 1
        maximumFractionDigits = 2
    }
    return "${formatter.format(value)}%"
}

@Composable
fun seasonLabel(season: String?): String {
    if (season.isNullOrBlank()) return "—"
    if (season == Seasons.UNKNOWN) return stringResource(R.string.season_unknown)
    return season.replace('-', '/')
}
