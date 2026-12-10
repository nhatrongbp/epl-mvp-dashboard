package com.nhatrongbp.eplmvp.ui.components

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.Person
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.nhatrongbp.eplmvp.R

object DashboardTopBarTags {
    const val TeamSelector = "dashboard_team_selector"
    const val SeasonSelector = "dashboard_season_selector"
}

/** Compact team picker shown at the start of the top bar. */
@Composable
fun TeamSelectorChip(
    team: String?,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val label = stringResource(R.string.content_team_selector, team ?: "—")

    Surface(
        onClick = onClick,
        modifier = modifier
            .heightIn(min = 40.dp)
            .semantics(mergeDescendants = true) {
                contentDescription = label
            }
            .testTag(DashboardTopBarTags.TeamSelector),
        shape = RoundedCornerShape(50),
        color = MaterialTheme.colorScheme.secondaryContainer,
        contentColor = MaterialTheme.colorScheme.onSecondaryContainer,
        tonalElevation = 0.dp,
    ) {
        Row(
            modifier = Modifier.padding(start = 8.dp, end = 4.dp, top = 4.dp, bottom = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (team != null) {
                TeamLogo(
                    teamCode = team,
                    contentDescription = null,
                    modifier = Modifier.size(30.dp),
                )
            } else {
                Icon(
                    imageVector = Icons.Filled.Person,
                    contentDescription = null,
                    modifier = Modifier.size(28.dp),
                    tint = MaterialTheme.colorScheme.onSecondaryContainer,
                )
            }

            Spacer(Modifier.width(8.dp))

            Text(
                text = team ?: "—",
                style = MaterialTheme.typography.titleSmall,
            )

            Icon(
                imageVector = Icons.Filled.KeyboardArrowDown,
                contentDescription = null,
                modifier = Modifier.size(20.dp),
                tint = MaterialTheme.colorScheme.onSecondaryContainer,
            )
        }
    }
}

/** Season dropdown shown at the end of the top bar, alongside the team selector. */
@Composable
fun DashboardTopBar(
    team: String?,
    season: String?,
    seasons: List<String>,
    onOpenTeamPicker: () -> Unit,
    onSelectSeason: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    Row(
        modifier = modifier
            .fillMaxWidth()
            .padding(end = 16.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        TeamSelectorChip(
            team = team,
            onClick = onOpenTeamPicker,
        )

        Spacer(Modifier.weight(1f))

        SeasonSelectorButton(
            season = season,
            seasons = seasons,
            onSelectSeason = onSelectSeason,
            modifier = Modifier.testTag(DashboardTopBarTags.SeasonSelector),
        )
    }
}
