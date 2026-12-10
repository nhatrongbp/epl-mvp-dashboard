package com.nhatrongbp.eplmvp.ui.data

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import com.nhatrongbp.eplmvp.data.fetch.FailedMatch
import com.nhatrongbp.eplmvp.data.fetch.FetchStage
import com.nhatrongbp.eplmvp.data.fetch.FetchState
import com.nhatrongbp.eplmvp.data.fetch.FetchSummary
import com.nhatrongbp.eplmvp.data.repo.SeasonOverview
import com.nhatrongbp.eplmvp.ui.theme.MVPPredictorTheme
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class DataScreenTest {
    @get:Rule
    val composeRule = createComposeRule()

    @Test
    fun runningStateShowsProgressAndCancels() {
        var cancelled = false
        setScreen(
            state = idleState().copy(
                fetchState = FetchState.Running(
                    stage = FetchStage.FETCHING,
                    position = 3,
                    total = 10,
                    saved = 2,
                    skipped = 1,
                    failed = 0,
                    currentMatchName = "MOTM: Arsenal vs Chelsea",
                ),
            ),
            onCancelFetch = { cancelled = true },
        )

        composeRule.onNodeWithText("3 of 10").assertIsDisplayed()
        composeRule.onNodeWithTag(DataTestTags.FetchNew).assertDoesNotExist()
        composeRule.onNodeWithTag(DataTestTags.FetchCancel)
            .performScrollTo()
            .performClick()

        assertTrue(cancelled)
    }

    @Test
    fun idleStateShowsFetchButton() {
        var fetched = false
        setScreen(
            state = idleState(),
            onFetchNew = { fetched = true },
        )

        composeRule.onNodeWithTag(DataTestTags.FetchNew)
            .assertIsDisplayed()
            .assertIsEnabled()
            .performClick()

        assertTrue(fetched)
    }

    @Test
    fun forceRefreshAndResetOptionsAreHidden() {
        setScreen(state = idleState())

        composeRule.onNodeWithText("Refresh all data").assertDoesNotExist()
        composeRule.onNodeWithText("Reset to bundled seed").assertDoesNotExist()
    }

    @Test
    fun historyListsFailedMatches() {
        setScreen(
            state = idleState().copy(
                history = FetchSummary(
                    fetchedAtEpochMs = 1_765_000_000_000,
                    validEvents = 5,
                    notMotm = 1,
                    saved = 2,
                    skipped = 2,
                    failed = 1,
                    failedMatches = listOf(
                        FailedMatch("config-1", "MOTM: Arsenal vs Chelsea"),
                    ),
                    seasons = listOf("2025-2026"),
                ),
            ),
        )

        composeRule.onNodeWithTag(DataTestTags.History)
            .performScrollTo()
            .assertIsDisplayed()
        composeRule.onNodeWithText("MOTM: Arsenal vs Chelsea").assertIsDisplayed()
        composeRule.onNodeWithText("config-1").assertIsDisplayed()
    }

    private fun setScreen(
        state: DataUiState,
        onFetchNew: () -> Unit = {},
        onCancelFetch: () -> Unit = {},
    ) {
        composeRule.setContent {
            MVPPredictorTheme {
                DataScreen(
                    state = state,
                    onFetchNew = onFetchNew,
                    onCancelFetch = onCancelFetch,
                    onReloadInfo = {},
                )
            }
        }
    }

    private fun idleState() = DataUiState(
        isLoading = false,
        overviews = listOf(
            SeasonOverview(
                season = "2025-2026",
                matchCount = 380,
                firstDateIso = "2025-08-16T13:25:17Z",
                lastDateIso = "2026-05-24T15:00:00Z",
                bytes = 320_000,
            ),
        ),
        totalBytes = 320_000,
    )
}
