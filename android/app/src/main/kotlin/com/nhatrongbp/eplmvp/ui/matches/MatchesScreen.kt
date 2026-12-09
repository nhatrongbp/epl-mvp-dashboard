package com.nhatrongbp.eplmvp.ui.matches

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DateRange
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import com.nhatrongbp.eplmvp.R
import com.nhatrongbp.eplmvp.ui.components.PlaceholderScreen

@Composable
fun MatchesScreen(modifier: Modifier = Modifier) {
    PlaceholderScreen(
        modifier = modifier,
        icon = Icons.Filled.DateRange,
        title = stringResource(R.string.placeholder_matches_title),
        body = stringResource(R.string.placeholder_matches_body),
        badge = stringResource(
            R.string.placeholder_badge,
            stringResource(R.string.milestone_matches_badge),
        ),
    )
}
