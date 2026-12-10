package com.nhatrongbp.eplmvp.ui.components

import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import com.nhatrongbp.eplmvp.ui.theme.MVPPredictorTheme
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class DashboardTopBarTest {
    @get:Rule
    val composeRule = createComposeRule()

    @Test
    fun teamSelectorAsksToOpenPicker() {
        var opened = false
        setTopBar(onOpenTeamPicker = { opened = true })

        composeRule.onNodeWithTag(DashboardTopBarTags.TeamSelector).performClick()

        assertTrue(opened)
    }

    @Test
    fun seasonSelectorOpensAndSelectsSeason() {
        var selected: String? = null
        setTopBar(onSelectSeason = { selected = it })

        composeRule.onNodeWithTag(DashboardTopBarTags.SeasonSelector).performClick()
        composeRule.onNodeWithText("2025/2026").performClick()

        assertEquals("2025-2026", selected)
    }

    @Test
    fun topBarDoesNotShowAppOrTabTitles() {
        setTopBar()

        composeRule.onNodeWithText("MVP Predictor").assertDoesNotExist()
        composeRule.onNodeWithText("Players").assertDoesNotExist()
    }

    private fun setTopBar(
        onOpenTeamPicker: () -> Unit = {},
        onSelectSeason: (String) -> Unit = {},
    ) {
        composeRule.setContent {
            MVPPredictorTheme {
                DashboardTopBar(
                    team = "ARS",
                    season = "2026-2027",
                    seasons = listOf("2026-2027", "2025-2026"),
                    onOpenTeamPicker = onOpenTeamPicker,
                    onSelectSeason = onSelectSeason,
                )
            }
        }
    }
}
