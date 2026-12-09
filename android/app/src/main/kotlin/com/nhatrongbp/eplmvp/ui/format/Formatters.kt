package com.nhatrongbp.eplmvp.ui.format

import androidx.compose.runtime.Composable
import androidx.compose.ui.res.stringResource
import com.nhatrongbp.eplmvp.R
import com.nhatrongbp.eplmvp.domain.Seasons
import java.text.NumberFormat
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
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

fun formatBytes(bytes: Long, locale: Locale = Locale.getDefault()): String {
    val units = listOf("B", "KB", "MB")
    var value = bytes.toDouble().coerceAtLeast(0.0)
    var unitIndex = 0
    while (value >= 1024.0 && unitIndex < units.lastIndex) {
        value /= 1024.0
        unitIndex++
    }
    val formatter = NumberFormat.getNumberInstance(locale).apply {
        minimumFractionDigits = if (unitIndex == 0 || value >= 100.0) 0 else 1
        maximumFractionDigits = if (unitIndex == 0 || value >= 100.0) 0 else 1
    }
    return "${formatter.format(value)} ${units[unitIndex]}"
}

/** Fetch history uses the phone's local timezone; match dates stay in their ISO offset. */
fun formatDateTime(epochMillis: Long, locale: Locale = Locale.getDefault()): String =
    DateTimeFormatter.ofPattern("dd/MM/yyyy HH:mm", locale)
        .withZone(ZoneId.systemDefault())
        .format(Instant.ofEpochMilli(epochMillis))

@Composable
fun seasonLabel(season: String?): String {
    if (season.isNullOrBlank()) return "—"
    if (season == Seasons.UNKNOWN) return stringResource(R.string.season_unknown)
    return season.replace('-', '/')
}
