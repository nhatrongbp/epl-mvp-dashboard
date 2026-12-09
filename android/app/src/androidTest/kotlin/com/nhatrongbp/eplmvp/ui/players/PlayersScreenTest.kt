package com.nhatrongbp.eplmvp.ui.players

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToNode
import com.nhatrongbp.eplmvp.domain.PlayerSortField
import com.nhatrongbp.eplmvp.domain.PlayerStat
import com.nhatrongbp.eplmvp.ui.components.TeamPickerTags
import com.nhatrongbp.eplmvp.ui.dashboard.DashboardUiState
import com.nhatrongbp.eplmvp.ui.theme.MVPPredictorTheme
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class PlayersScreenTest {
    @get:Rule
    val composeRule = createComposeRule()

    @Test
    fun seasonSelectorOpensAndSelectsSeason() {
        var selected: String? = null
        setScreen(onSelectSeason = { selected = it })

        composeRule.onNodeWithTag(PlayersTestTags.SeasonSelector).performClick()
        composeRule.onNodeWithText("2025/2026").performClick()

        assertEquals("2025-2026", selected)
    }

    @Test
    fun teamSelectorOpensPickerAndSelectsTeam() {
        var selected: String? = null
        setScreen(onSelectTeam = { selected = it })

        composeRule.onNodeWithTag(PlayersTestTags.TeamSelector).performClick()
        waitForTag(TeamPickerTags.Sheet)

        composeRule.onNodeWithTag(TeamPickerTags.option("CHE"))
            .performScrollTo()
            .performClick()

        assertEquals("CHE", selected)
    }

    @Test
    fun sortChipAndDirectionSendEvents() {
        var field: PlayerSortField? = null
        var toggled = false
        setScreen(
            onSortField = { field = it },
            onToggleSortDirection = { toggled = true },
        )

        composeRule.onNodeWithTag(PlayersTestTags.sortChip(PlayerSortField.TOTAL_VOTES))
            .performScrollTo()
            .performClick()
        assertEquals(PlayerSortField.TOTAL_VOTES, field)

        composeRule.onNodeWithTag(PlayersTestTags.SortDirection).performClick()
        assertTrue(toggled)
    }

    @Test
    fun compareModeSelectsPlayersAndOpensSheet() {
        composeRule.setContent {
            var state by remember { mutableStateOf(sampleState()) }
            MVPPredictorTheme {
                PlayersScreen(
                    state = state,
                    onSelectSeason = {},
                    onSelectTeam = {},
                    onSortField = {},
                    onToggleSortDirection = {},
                    onEnterCompareMode = {
                        state = state.copy(
                            compareMode = true,
                            compareSelection = emptySet(),
                        )
                    },
                    onExitCompareMode = {
                        state = state.copy(
                            compareMode = false,
                            compareSelection = emptySet(),
                        )
                    },
                    onToggleCompare = { key ->
                        state = toggleCompare(state, key)
                    },
                    onOpenData = {},
                    onRetry = {},
                )
            }
        }

        composeRule.onNodeWithTag(PlayersTestTags.CompareButton).performClick()
        composeRule.onNodeWithTag(PlayersTestTags.CompareBar).assertIsDisplayed()

        selectPlayerForCompare("ARS Bukayo Saka")
        selectPlayerForCompare("ARS Martin Odegaard")

        composeRule.onNodeWithTag(PlayersTestTags.CompareOpen)
            .assertIsEnabled()
            .performClick()
        waitForTag(PlayersTestTags.CompareSheet)
        composeRule.onNodeWithTag(PlayersTestTags.CompareSheet).assertIsDisplayed()
    }

    @Test
    fun tappingPlayerOpensDetailSheet() {
        setScreen()

        scrollToPlayer("ARS Bukayo Saka")
        composeRule.onNodeWithTag(PlayersTestTags.playerRow("ARS Bukayo Saka"))
            .performClick()

        waitForTag(PlayersTestTags.DetailSheet)
        composeRule.onNodeWithTag(PlayersTestTags.DetailSheet).assertIsDisplayed()
    }

    private fun setScreen(
        onSelectSeason: (String) -> Unit = {},
        onSelectTeam: (String) -> Unit = {},
        onSortField: (PlayerSortField) -> Unit = {},
        onToggleSortDirection: () -> Unit = {},
    ) {
        val state = sampleState()
        composeRule.setContent {
            MVPPredictorTheme {
                PlayersScreen(
                    state = state,
                    onSelectSeason = onSelectSeason,
                    onSelectTeam = onSelectTeam,
                    onSortField = onSortField,
                    onToggleSortDirection = onToggleSortDirection,
                    onEnterCompareMode = {},
                    onExitCompareMode = {},
                    onToggleCompare = {},
                    onOpenData = {},
                    onRetry = {},
                )
            }
        }
    }

    private fun selectPlayerForCompare(key: String) {
        scrollToPlayer(key)
        composeRule.onNodeWithTag(PlayersTestTags.playerRow(key)).performClick()
    }

    private fun scrollToPlayer(key: String) {
        composeRule.onNodeWithTag(PlayersTestTags.List)
            .performScrollToNode(hasTestTag(PlayersTestTags.playerRow(key)))
    }

    private fun waitForTag(tag: String) {
        composeRule.waitUntil(timeoutMillis = 5_000) {
            composeRule.onAllNodesWithTag(tag)
                .fetchSemanticsNodes()
                .isNotEmpty()
        }
    }

    private fun toggleCompare(
        state: DashboardUiState,
        key: String,
    ): DashboardUiState = when {
        key in state.compareSelection -> state.copy(
            compareSelection = state.compareSelection - key,
        )

        state.compareSelection.size >= 3 -> state
        else -> state.copy(
            compareSelection = state.compareSelection + key,
        )
    }

    private fun sampleState(): DashboardUiState {
        val players = listOf(
            player(
                key = "ARS Bukayo Saka",
                name = "Bukayo Saka",
                mvpCount = 6,
                over10 = 18,
                votes = 2450,
                totalPct = 415.5,
                avgPct = 23.08,
            ),
            player(
                key = "ARS Martin Odegaard",
                name = "Martin Odegaard",
                mvpCount = 4,
                over10 = 15,
                votes = 1930,
                totalPct = 332.0,
                avgPct = 22.13,
            ),
            player(
                key = "ARS Declan Rice",
                name = "Declan Rice",
                mvpCount = 3,
                over10 = 14,
                votes = 1440,
                totalPct = 286.4,
                avgPct = 20.46,
            ),
        )

        return DashboardUiState(
            isLoading = false,
            seasons = listOf("2026-2027", "2025-2026"),
            selectedSeason = "2026-2027",
            teams = listOf("ARS", "CHE", "LIV", "MCI"),
            selectedTeam = "ARS",
            players = players,
            mvp = players.first(),
        )
    }

    private fun player(
        key: String,
        name: String,
        mvpCount: Int,
        over10: Int,
        votes: Long,
        totalPct: Double,
        avgPct: Double,
    ) = PlayerStat(
        key = key,
        name = name,
        team = "ARS",
        mvpCount = mvpCount,
        over10PctMatches = over10,
        totalVotes = votes,
        totalPercentage = totalPct,
        avgPct = avgPct,
    )
}
