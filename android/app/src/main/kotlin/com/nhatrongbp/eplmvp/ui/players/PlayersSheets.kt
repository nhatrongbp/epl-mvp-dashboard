package com.nhatrongbp.eplmvp.ui.players

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.nhatrongbp.eplmvp.R
import com.nhatrongbp.eplmvp.domain.PlayerStat
import com.nhatrongbp.eplmvp.domain.TeamCodes
import com.nhatrongbp.eplmvp.ui.components.PlayerPhoto
import com.nhatrongbp.eplmvp.ui.components.TeamLogo
import com.nhatrongbp.eplmvp.ui.format.formatPercent
import com.nhatrongbp.eplmvp.ui.format.formatVotes

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ComparePlayersSheet(
    players: List<PlayerStat>,
    onDismiss: () -> Unit,
) {
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 20.dp)
                .padding(bottom = 24.dp)
                .testTag(PlayersTestTags.CompareSheet),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(
                    text = stringResource(R.string.players_compare_title),
                    style = MaterialTheme.typography.headlineSmall,
                )
                Text(
                    text = stringResource(R.string.players_compare_body),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }

            if (players.isEmpty()) {
                Text(
                    text = stringResource(R.string.players_compare_hint),
                    style = MaterialTheme.typography.bodyMedium,
                )
            } else {
                CompareTable(players = players)
            }

            TextButton(
                onClick = onDismiss,
                modifier = Modifier.align(Alignment.End),
            ) {
                Text(stringResource(R.string.players_detail_close))
            }
        }
    }
}

@Composable
private fun CompareTable(players: List<PlayerStat>) {
    val metrics = listOf(
        stringResource(R.string.players_metric_motm) to
            { player: PlayerStat -> player.mvpCount.toString() },
        stringResource(R.string.players_metric_matches_10) to
            { player: PlayerStat -> player.over10PctMatches.toString() },
        stringResource(R.string.players_metric_votes) to
            { player: PlayerStat -> formatVotes(player.totalVotes) },
        stringResource(R.string.players_metric_total_pct) to
            { player: PlayerStat -> formatPercent(player.totalPercentage) },
        stringResource(R.string.players_metric_avg) to
            { player: PlayerStat -> formatPercent(player.avgPct) },
    )

    Column(Modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.Bottom,
        ) {
            Spacer(Modifier.width(84.dp))
            players.forEach { player ->
                ComparePlayerHeader(
                    player = player,
                    modifier = Modifier.weight(1f),
                )
            }
        }

        Spacer(Modifier.height(8.dp))
        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f))

        metrics.forEachIndexed { index, (label, value) ->
            CompareMetricRow(
                label = label,
                players = players,
                value = value,
            )
            if (index != metrics.lastIndex) {
                HorizontalDivider(
                    color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f),
                )
            }
        }
    }
}

@Composable
private fun RowScope.ComparePlayerHeader(
    player: PlayerStat,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier,
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        TeamLogo(
            teamCode = player.team,
            contentDescription = stringResource(R.string.content_team_logo, player.team),
            modifier = Modifier.size(38.dp),
        )
        Text(
            text = player.name,
            style = MaterialTheme.typography.labelLarge,
            textAlign = TextAlign.Center,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        Text(
            text = player.team,
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun CompareMetricRow(
    label: String,
    players: List<PlayerStat>,
    value: (PlayerStat) -> String,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.width(84.dp),
        )
        players.forEach { player ->
            Text(
                text = value(player),
                style = MaterialTheme.typography.titleMedium,
                textAlign = TextAlign.Center,
                modifier = Modifier.weight(1f),
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PlayerDetailSheet(
    player: PlayerStat,
    rank: Int,
    isMvp: Boolean,
    onDismiss: () -> Unit,
) {
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .padding(bottom = 24.dp)
                .testTag(PlayersTestTags.DetailSheet),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Text(
                text = stringResource(R.string.players_detail_title),
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.primary,
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(14.dp),
                verticalAlignment = Alignment.Top,
            ) {
                PlayerPhoto(
                    imageUrl = player.imageUrl,
                    contentDescription = null,
                    modifier = Modifier.size(108.dp),
                    fallback = {
                        TeamLogo(
                            teamCode = player.team,
                            contentDescription = null,
                            modifier = Modifier.size(64.dp),
                        )
                    },
                )
                Column(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(3.dp),
                ) {
                    if (isMvp) {
                        SuggestedMvpBadge()
                    }
                    Text(
                        text = player.name,
                        style = MaterialTheme.typography.headlineSmall,
                    )
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        TeamLogo(
                            teamCode = player.team,
                            contentDescription = stringResource(
                                R.string.content_team_logo,
                                player.team,
                            ),
                            modifier = Modifier.size(18.dp),
                        )
                        Text(
                            text = "${player.team} · ${TeamCodes.displayName(player.team)}",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }

            Text(
                text = stringResource(R.string.players_detail_rank, rank),
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.primary,
            )

            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    DetailMetric(
                        label = stringResource(R.string.players_metric_motm),
                        value = player.mvpCount.toString(),
                        modifier = Modifier.weight(1f),
                    )
                    DetailMetric(
                        label = stringResource(R.string.players_metric_matches_10),
                        value = player.over10PctMatches.toString(),
                        modifier = Modifier.weight(1f),
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    DetailMetric(
                        label = stringResource(R.string.players_metric_votes),
                        value = formatVotes(player.totalVotes),
                        modifier = Modifier.weight(1f),
                    )
                    DetailMetric(
                        label = stringResource(R.string.players_metric_total_pct),
                        value = formatPercent(player.totalPercentage),
                        modifier = Modifier.weight(1f),
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    DetailMetric(
                        label = stringResource(R.string.players_metric_avg),
                        value = formatPercent(player.avgPct),
                        modifier = Modifier.weight(1f),
                    )
                    Spacer(Modifier.weight(1f))
                }
            }

            TextButton(
                onClick = onDismiss,
                modifier = Modifier.align(Alignment.End),
            ) {
                Text(stringResource(R.string.players_detail_close))
            }
        }
    }
}

@Composable
private fun SuggestedMvpBadge() {
    Surface(
        shape = RoundedCornerShape(50),
        color = MaterialTheme.colorScheme.tertiaryContainer,
        contentColor = MaterialTheme.colorScheme.onTertiaryContainer,
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
            horizontalArrangement = Arrangement.spacedBy(3.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(
                imageVector = Icons.Filled.Star,
                contentDescription = null,
                modifier = Modifier.size(12.dp),
            )
            Text(
                text = stringResource(R.string.players_mvp_badge),
                style = MaterialTheme.typography.labelSmall,
            )
        }
    }
}

@Composable
private fun RowScope.DetailMetric(
    label: String,
    value: String,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(16.dp),
        color = MaterialTheme.colorScheme.surfaceContainerHigh,
        border = BorderStroke(
            width = 1.dp,
            color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.45f),
        ),
    ) {
        Column(
            modifier = Modifier.padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(2.dp),
        ) {
            Text(
                text = value,
                style = MaterialTheme.typography.titleLarge,
            )
            Text(
                text = label,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}
