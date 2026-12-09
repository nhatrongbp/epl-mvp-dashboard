package com.nhatrongbp.eplmvp.data.fetch

import kotlinx.serialization.Serializable

/** One match that could not be fetched, kept for the Data screen report. */
@Serializable
data class FailedMatch(
    val configId: String,
    val name: String,
)

/**
 * Result of one fetch run, persisted as the "last fetch" history and shown in
 * the Data tab. Field names mirror the desktop `run_fetch` summary.
 */
@Serializable
data class FetchSummary(
    val fetchedAtEpochMs: Long = 0L,
    val forced: Boolean = false,
    val totalEvents: Int = 0,
    val validEvents: Int = 0,
    val notMotm: Int = 0,
    val saved: Int = 0,
    val skipped: Int = 0,
    val failed: Int = 0,
    val failedMatches: List<FailedMatch> = emptyList(),
    val seasons: List<String> = emptyList(),
)

enum class FetchStage {
    LISTING,
    FETCHING,
    SAVED,
    SKIPPED,
    FAILED,
}

sealed interface FetchState {
    data object Idle : FetchState

    data class Running(
        val stage: FetchStage,
        val position: Int = 0,
        val total: Int = 0,
        val saved: Int = 0,
        val skipped: Int = 0,
        val failed: Int = 0,
        val currentMatchName: String? = null,
    ) : FetchState

    data class Done(val summary: FetchSummary) : FetchState

    data class Error(
        val message: String,
        val forceRefresh: Boolean = false,
    ) : FetchState

    val isRunning: Boolean
        get() = this is Running
}
