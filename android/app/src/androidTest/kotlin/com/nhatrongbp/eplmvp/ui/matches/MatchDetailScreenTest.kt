package com.nhatrongbp.eplmvp.ui.matches

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performScrollTo
import com.nhatrongbp.eplmvp.domain.Match
import com.nhatrongbp.eplmvp.domain.PlayerVote
import com.nhatrongbp.eplmvp.ui.theme.MVPPredictorTheme
import org.junit.Rule
import org.junit.Test

class MatchDetailScreenTest {
    @get:Rule
    val composeRule = createComposeRule()

    @Test
    fun detailShowsHeaderWinnerAndVoteRows() {
        setScreen(
            state = MatchDetailUiState(
                isLoading = false,
                match = sampleMatch(),
            ),
        )

        composeRule.onNodeWithTag(MatchDetailTestTags.Header).assertIsDisplayed()
        composeRule.onNodeWithText("16/08/2025").assertIsDisplayed()
        composeRule.onNodeWithText("Total votes").assertIsDisplayed()
        composeRule.onNodeWithTag(MatchDetailTestTags.MotmCard).assertIsDisplayed()
        composeRule.onAllNodesWithText("Bukayo Saka")[0].assertIsDisplayed()

        composeRule.onNodeWithTag(MatchDetailTestTags.voteRow(0))
            .performScrollTo()
            .assertIsDisplayed()
        composeRule.onNodeWithTag(MatchDetailTestTags.voteRow(1))
            .performScrollTo()
            .assertIsDisplayed()
    }

    @Test
    fun invalidMvpIndexShowsNoWinnerCard() {
        setScreen(
            state = MatchDetailUiState(
                isLoading = false,
                match = sampleMatch().copy(mvpIndex = 9),
            ),
        )

        composeRule.onNodeWithTag(MatchDetailTestTags.NoMotm).assertIsDisplayed()
        composeRule.onNodeWithText("No MOTM recorded").assertIsDisplayed()
    }

    @Test
    fun missingMatchShowsNotFoundState() {
        setScreen(
            state = MatchDetailUiState(
                isLoading = false,
                match = null,
            ),
        )

        composeRule.onNodeWithText("Match not found").assertIsDisplayed()
    }

    private fun setScreen(state: MatchDetailUiState) {
        composeRule.setContent {
            MVPPredictorTheme {
                MatchDetailScreen(
                    state = state,
                    onRetry = {},
                )
            }
        }
    }

    private fun sampleMatch() = Match(
        configId = "match-1",
        startAtIso = "2025-08-16T13:25:17Z",
        season = "2025-2026",
        name = "MOTM: Arsenal vs Chelsea 2025-08-16 13:25:17",
        teamA = "Arsenal",
        teamB = "Chelsea",
        mvpIndex = 0,
        players = listOf(
            PlayerVote("Bukayo Saka", 60, 60.0),
            PlayerVote("Cole Palmer", 40, 40.0),
        ),
    )
}
