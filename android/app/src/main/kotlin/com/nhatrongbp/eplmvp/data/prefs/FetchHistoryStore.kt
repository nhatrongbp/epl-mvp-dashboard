package com.nhatrongbp.eplmvp.data.prefs

import com.nhatrongbp.eplmvp.data.fetch.FetchSummary
import kotlinx.coroutines.flow.Flow

/** Persistence boundary for the last fetch summary and its timestamp. */
interface FetchHistoryStore {
    val fetchHistory: Flow<FetchSummary?>

    suspend fun recordFetch(summary: FetchSummary)

    suspend fun clearFetchHistory()
}
