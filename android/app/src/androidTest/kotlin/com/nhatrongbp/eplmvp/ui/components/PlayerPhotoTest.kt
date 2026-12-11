package com.nhatrongbp.eplmvp.ui.components

import androidx.compose.foundation.layout.size
import androidx.compose.material3.Text
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.unit.dp
import com.nhatrongbp.eplmvp.ui.theme.MVPPredictorTheme
import org.junit.Rule
import org.junit.Test

class PlayerPhotoTest {
    @get:Rule
    val composeRule = createComposeRule()

    @Test
    fun blankUrlShowsTheFallbackWithoutANetworkRequest() {
        composeRule.setContent {
            MVPPredictorTheme {
                PlayerPhoto(
                    imageUrl = null,
                    contentDescription = null,
                    modifier = Modifier.size(96.dp),
                    fallback = { Text("fallback") },
                )
            }
        }

        composeRule.onNodeWithTag(PlayerPhotoTestTags.Photo).assertIsDisplayed()
        composeRule.onNodeWithTag(PlayerPhotoTestTags.Fallback).assertIsDisplayed()
        composeRule.onNodeWithText("fallback").assertIsDisplayed()
    }
}
