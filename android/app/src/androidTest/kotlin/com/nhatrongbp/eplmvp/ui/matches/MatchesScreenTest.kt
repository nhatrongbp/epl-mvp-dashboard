package com.nhatrongbp.eplmvp.ui.matches

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import com.nhatrongbp.eplmvp.domain.Match
import com.nhatrongbp.eplmvp.domain.PlayerVote
import com.nhatrongbp.eplmvp.ui.components.TeamPickerTags
import com.nhatrongbp.eplmvp.ui.dashboard.DashboardUiState
import com.nhatrongbp.eplmvp.ui.theme.MVPPredictorTheme
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

class MatchesScreenTest {
    @get:Rule
    val composeRule = createComposeRule()

    @Test
    fun matchCardShowsWinnerAndOpensDetail() {
        var opened: Match? = null
        setScreen(onOpenMatch = { opened = it })

        composeRule.onNodeWithTag(MatchesTestTags.card("match-1"))
            .assertIsDisplayed()
        composeRule.onNodeWithText("MOTM: Bukayo Saka").assertIsDisplayed()
        composeRule.onNodeWithText("Home").assertIsDisplayed()

        composeRule.onNodeWithTag(MatchesTestTags.card("match-1")).performClick()

        assertEquals("match-1", opened?.configId)
    }

    @Test
    fun emptyStateOpensTeamPicker() {
        setScreen(matches = emptyList())

        composeRule.onNodeWithTag(MatchesTestTags.Empty).assertIsDisplayed()
        composeRule.onNodeWithText("Change team").performScrollTo().performClick()

        waitForTag(TeamPickerTags.Sheet)
        composeRule.onNodeWithTag(TeamPickerTags.Sheet).assertIsDisplayed()
    }

    @Test
    fun teamSelectorOpensPickerAndSelectsTeam() {
        var selected: String? = null
        setScreen(onSelectTeam = { selected = it })

        composeRule.onNodeWithTag(MatchesTestTags.TeamSelector).performClick()
        waitForTag(TeamPickerTags.Sheet)

        composeRule.onNodeWithTag(TeamPickerTags.option("CHE"))
            .performScrollTo()
            .performClick()

        assertEquals("CHE", selected)
    }

    private fun setScreen(
        matches: List<Match> = listOf(sampleMatch()),
        onSelectTeam: (String) -> Unit = {},
        onOpenMatch: (Match) -> Unit = {},
    ) {
        composeRule.setContent {
            MVPPredictorTheme {
                MatchesScreen(
                    state = sampleState(matches = matches),
                    onSelectSeason = {},
                    onSelectTeam = onSelectTeam,
                    onRetry = {},
                    onOpenData = {},
                    onOpenMatch = onOpenMatch,
                )
            }
        }
    }

    private fun waitForTag(tag: String) {
        composeRule.waitUntil(timeoutMillis = 5_000) {
            composeRule.onAllNodesWithTag(tag)
                .fetchSemanticsNodes()
                .isNotEmpty()
        }
    }

    private fun sampleState(matches: List<Match>) = DashboardUiState(
        isLoading = false,
        seasons = listOf("2026-2027", "2025-2026"),
        selectedSeason = "2025-2026",
        teams = listOf("ARS", "CHE", "LIV"),
        selectedTeam = "ARS",
        matches = matches,
    )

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
