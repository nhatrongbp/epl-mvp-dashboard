package com.nhatrongbp.eplmvp.ui.data

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Settings
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import com.nhatrongbp.eplmvp.R
import com.nhatrongbp.eplmvp.ui.components.PlaceholderScreen

@Composable
fun DataScreen(modifier: Modifier = Modifier) {
    PlaceholderScreen(
        modifier = modifier,
        icon = Icons.Filled.Settings,
        title = stringResource(R.string.placeholder_data_title),
        body = stringResource(R.string.placeholder_data_body),
        badge = stringResource(
            R.string.placeholder_badge,
            stringResource(R.string.milestone_data_badge),
        ),
    )
}
