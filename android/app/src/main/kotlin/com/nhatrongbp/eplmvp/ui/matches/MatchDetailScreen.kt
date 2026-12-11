package com.nhatrongbp.eplmvp.ui.matches

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DateRange
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.nhatrongbp.eplmvp.R
import com.nhatrongbp.eplmvp.domain.Match
import com.nhatrongbp.eplmvp.domain.MatchDates
import com.nhatrongbp.eplmvp.domain.MatchVoteRow
import com.nhatrongbp.eplmvp.domain.MatchVotes
import com.nhatrongbp.eplmvp.domain.PlayerVote
import com.nhatrongbp.eplmvp.domain.TeamCodes
import com.nhatrongbp.eplmvp.ui.components.LoadingState
import com.nhatrongbp.eplmvp.ui.components.MessageState
import com.nhatrongbp.eplmvp.ui.components.PlayerPhoto
import com.nhatrongbp.eplmvp.ui.components.TeamLogo
import com.nhatrongbp.eplmvp.ui.format.formatPercent
import com.nhatrongbp.eplmvp.ui.format.formatVotes
import com.nhatrongbp.eplmvp.ui.format.seasonLabel
import com.nhatrongbp.eplmvp.ui.theme.EplGreen
import com.nhatrongbp.eplmvp.ui.theme.EplPink
import com.nhatrongbp.eplmvp.ui.theme.EplPurple
import com.nhatrongbp.eplmvp.ui.theme.MVPPredictorTheme

object MatchDetailTestTags {
    const val Screen = "match_detail_screen"
    const val List = "match_detail_list"
    const val Header = "match_detail_header"
    const val MotmCard = "match_detail_motm"
    const val NoMotm = "match_detail_no_motm"

    fun voteRow(index: Int): String = "match_detail_vote_$index"
}

@Composable
fun MatchDetailRoute(
    viewModel: MatchDetailViewModel,
    modifier: Modifier = Modifier,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    MatchDetailScreen(
        state = state,
        onRetry = viewModel::retry,
        modifier = modifier,
    )
}

@Composable
fun MatchDetailScreen(
    state: MatchDetailUiState,
    onRetry: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Box(
        modifier = modifier
            .fillMaxSize()
            .testTag(MatchDetailTestTags.Screen),
    ) {
        when {
            state.isLoading -> LoadingState(
                message = stringResource(R.string.matches_detail_loading),
            )

            state.loadFailed -> MessageState(
                icon = Icons.Filled.Warning,
                title = stringResource(R.string.matches_detail_error_title),
                body = stringResource(R.string.matches_detail_error_body),
                actionLabel = stringResource(R.string.matches_detail_retry),
                onAction = onRetry,
            )

            state.match == null -> MessageState(
                icon = Icons.Filled.Info,
                title = stringResource(R.string.matches_detail_not_found_title),
                body = stringResource(R.string.matches_detail_not_found_body),
                actionLabel = stringResource(R.string.matches_detail_retry),
                onAction = onRetry,
            )

            else -> MatchDetailContent(match = state.match)
        }
    }
}

@Composable
private fun MatchDetailContent(match: Match) {
    val rows = remember(match) { MatchVotes.rows(match) }
    val winner = remember(rows) { rows.firstOrNull { it.isWinner } }

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .testTag(MatchDetailTestTags.List),
        contentPadding = PaddingValues(
            start = 20.dp,
            end = 20.dp,
            top = 12.dp,
            bottom = 28.dp,
        ),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item(key = "header") {
            MatchHeaderCard(match = match)
        }

        item(key = "motm") {
            if (winner != null) {
                MotmHeroCard(winner = winner)
            } else {
                NoMotmCard()
            }
        }

        item(key = "breakdown_title") {
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    text = stringResource(R.string.matches_detail_votes_title),
                    style = MaterialTheme.typography.titleMedium,
                )
                Text(
                    text = stringResource(R.string.matches_detail_votes_body),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }

        if (rows.isEmpty()) {
            item(key = "no_players") {
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(18.dp),
                    color = MaterialTheme.colorScheme.surfaceContainerLow,
                ) {
                    Text(
                        text = stringResource(R.string.matches_detail_no_players),
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(16.dp),
                    )
                }
            }
        } else {
            itemsIndexed(
                items = rows,
                key = { _, row -> row.index },
            ) { index, row ->
                VoteRowCard(
                    rank = index + 1,
                    row = row,
                )
            }
        }
    }
}

@Composable
private fun MatchHeaderCard(match: Match) {
    val teamAName = match.teamA.ifBlank {
        stringResource(R.string.matches_unknown_team)
    }
    val teamBName = match.teamB.ifBlank {
        stringResource(R.string.matches_unknown_team)
    }

    Card(
        modifier = Modifier
            .fillMaxWidth()
            .testTag(MatchDetailTestTags.Header),
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surfaceContainerLow,
        ),
        border = BorderStroke(
            width = 1.dp,
            color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.45f),
        ),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(
                    imageVector = Icons.Filled.DateRange,
                    contentDescription = null,
                    modifier = Modifier.size(16.dp),
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Text(
                    text = MatchDates.format(match.startAtIso) ?: "—",
                    style = MaterialTheme.typography.labelLarge,
                )
                Spacer(Modifier.weight(1f))
                Text(
                    text = seasonLabel(match.season),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                TeamSummary(
                    teamName = teamAName,
                    modifier = Modifier.weight(1f),
                )
                Surface(
                    shape = RoundedCornerShape(50),
                    color = MaterialTheme.colorScheme.primaryContainer,
                    contentColor = MaterialTheme.colorScheme.onPrimaryContainer,
                ) {
                    Text(
                        text = stringResource(R.string.matches_detail_versus),
                        style = MaterialTheme.typography.labelLarge,
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                    )
                }
                TeamSummary(
                    teamName = teamBName,
                    modifier = Modifier.weight(1f),
                )
            }

            HorizontalDivider(
                color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f),
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = stringResource(R.string.matches_detail_total_votes),
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Spacer(Modifier.weight(1f))
                Text(
                    text = formatVotes(match.totalVotes()),
                    style = MaterialTheme.typography.titleLarge,
                )
            }
        }
    }
}

@Composable
private fun RowScope.TeamSummary(
    teamName: String,
    modifier: Modifier = Modifier,
) {
    val code = if (teamName.isBlank()) "" else TeamCodes.prefix(teamName)
    Column(
        modifier = modifier,
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        TeamLogo(
            teamCode = code,
            contentDescription = stringResource(R.string.content_team_logo, teamName),
            modifier = Modifier.size(40.dp),
        )
        Text(
            text = teamName,
            style = MaterialTheme.typography.bodyMedium,
            textAlign = TextAlign.Center,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun MotmHeroCard(winner: MatchVoteRow) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .testTag(MatchDetailTestTags.MotmCard),
        shape = RoundedCornerShape(28.dp),
        colors = CardDefaults.cardColors(containerColor = Color.Transparent),
        elevation = CardDefaults.cardElevation(defaultElevation = 6.dp),
    ) {
        BoxWithConstraints(
            modifier = Modifier
                .fillMaxWidth()
                .background(
                    Brush.linearGradient(
                        colors = listOf(
                            EplPurple,
                            Color(0xFF7A0A7D),
                            EplPink,
                        ),
                    ),
                ),
        ) {
            val compact = maxWidth < 340.dp
            val photoWidth = if (compact) 88.dp else 108.dp
            val photoHeight = if (compact) 112.dp else 138.dp
            val contentEndPadding = if (compact) 80.dp else 96.dp
            val nameEndPadding = if (compact) 56.dp else 72.dp
            val heroMinHeight = 190.dp

            TeamLogo(
                teamCode = winner.teamCode,
                contentDescription = null,
                modifier = Modifier
                    .size(heroMinHeight)
                    .align(Alignment.TopEnd)
                    .offset(x = 52.dp, y = (-44).dp)
                    .alpha(0.16f),
            )

            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = heroMinHeight)
                    .padding(20.dp),
                verticalArrangement = Arrangement.SpaceBetween,
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(9.dp)) {
                    Surface(
                        modifier = Modifier.padding(end = contentEndPadding),
                        shape = RoundedCornerShape(50),
                        color = EplGreen,
                        contentColor = EplPurple,
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                            horizontalArrangement = Arrangement.spacedBy(4.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Icon(
                                imageVector = Icons.Filled.Star,
                                contentDescription = null,
                                modifier = Modifier.size(13.dp),
                            )
                            Text(
                                text = stringResource(R.string.matches_detail_motm),
                                style = MaterialTheme.typography.labelSmall,
                                fontWeight = FontWeight.Bold,
                            )
                        }
                    }

                    Text(
                        text = winner.name,
                        style = MaterialTheme.typography.headlineMedium,
                        color = Color.White,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.padding(end = nameEndPadding),
                    )

                    Text(
                        text = "${winner.teamCode} · ${TeamCodes.displayName(winner.teamCode)}",
                        style = MaterialTheme.typography.labelLarge,
                        color = Color.White.copy(alpha = 0.78f),
                        modifier = Modifier.padding(end = contentEndPadding),
                    )
                }

                FlowRow(
                    modifier = Modifier.padding(top = 4.dp, end = contentEndPadding),
                    horizontalArrangement = Arrangement.spacedBy(18.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    HeroMetric(
                        value = formatVotes(winner.votes),
                        label = stringResource(R.string.players_metric_votes),
                    )
                    HeroMetric(
                        value = formatPercent(winner.percentage),
                        label = stringResource(R.string.matches_detail_share),
                    )
                }
            }

            PlayerPhoto(
                imageUrl = winner.statImageUrl ?: winner.imageUrl,
                contentDescription = null,
                modifier = Modifier
                    .align(Alignment.BottomEnd)
                    .padding(end = 8.dp)
                    .size(width = photoWidth, height = photoHeight),
                fallback = {
                    TeamLogo(
                        teamCode = winner.teamCode,
                        contentDescription = null,
                        modifier = Modifier
                            .size(56.dp)
                            .alpha(0.45f),
                    )
                },
            )
        }
    }
}

@Composable
private fun HeroMetric(
    value: String,
    label: String,
) {
    Column(verticalArrangement = Arrangement.spacedBy(1.dp)) {
        Text(
            text = value,
            style = MaterialTheme.typography.titleLarge,
            color = Color.White,
        )
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            color = Color.White.copy(alpha = 0.62f),
        )
    }
}

@Composable
private fun NoMotmCard() {
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .testTag(MatchDetailTestTags.NoMotm),
        shape = RoundedCornerShape(20.dp),
        color = MaterialTheme.colorScheme.surfaceContainerHigh,
    ) {
        Row(
            modifier = Modifier.padding(16.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(
                imageVector = Icons.Filled.Star,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    text = stringResource(R.string.matches_detail_no_motm),
                    style = MaterialTheme.typography.titleMedium,
                )
                Text(
                    text = stringResource(R.string.matches_detail_no_motm_body),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun VoteRowCard(
    rank: Int,
    row: MatchVoteRow,
) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .testTag(MatchDetailTestTags.voteRow(row.index)),
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.cardColors(
            containerColor = if (row.isWinner) {
                MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.42f)
            } else {
                MaterialTheme.colorScheme.surfaceContainerLow
            },
        ),
        border = if (row.isWinner) {
            BorderStroke(
                width = 1.dp,
                color = MaterialTheme.colorScheme.primary.copy(alpha = 0.45f),
            )
        } else {
            null
        },
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(9.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Surface(
                    modifier = Modifier.size(28.dp),
                    shape = CircleShape,
                    color = if (row.isWinner) {
                        MaterialTheme.colorScheme.primary
                    } else {
                        MaterialTheme.colorScheme.surfaceVariant
                    },
                    contentColor = if (row.isWinner) {
                        MaterialTheme.colorScheme.onPrimary
                    } else {
                        MaterialTheme.colorScheme.onSurfaceVariant
                    },
                ) {
                    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                        Text(
                            text = rank.toString(),
                            style = MaterialTheme.typography.labelMedium,
                        )
                    }
                }

                TeamLogo(
                    teamCode = row.teamCode,
                    contentDescription = stringResource(
                        R.string.content_team_logo,
                        row.teamCode,
                    ),
                    modifier = Modifier.size(30.dp),
                )

                Column(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(2.dp),
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Text(
                            text = row.name,
                            style = MaterialTheme.typography.titleMedium,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f, fill = false),
                        )
                        if (row.isWinner) {
                            MotmTag()
                        }
                    }
                    Text(
                        text = row.teamCode,
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }

                Column(
                    horizontalAlignment = Alignment.End,
                    verticalArrangement = Arrangement.spacedBy(1.dp),
                ) {
                    Text(
                        text = formatVotes(row.votes),
                        style = MaterialTheme.typography.titleMedium,
                    )
                    Text(
                        text = formatPercent(row.percentage),
                        style = MaterialTheme.typography.labelSmall,
                        color = if (row.isWinner) {
                            MaterialTheme.colorScheme.tertiary
                        } else {
                            MaterialTheme.colorScheme.onSurfaceVariant
                        },
                    )
                }
            }

            LinearProgressIndicator(
                progress = { (row.percentage / 100.0).toFloat().coerceIn(0f, 1f) },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(5.dp)
                    .clip(RoundedCornerShape(50)),
                color = if (row.isWinner) {
                    MaterialTheme.colorScheme.tertiary
                } else {
                    MaterialTheme.colorScheme.primary
                },
                trackColor = MaterialTheme.colorScheme.surfaceVariant,
            )
        }
    }
}

@Composable
private fun MotmTag() {
    Surface(
        shape = RoundedCornerShape(50),
        color = MaterialTheme.colorScheme.tertiaryContainer,
        contentColor = MaterialTheme.colorScheme.onTertiaryContainer,
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 7.dp, vertical = 2.dp),
            horizontalArrangement = Arrangement.spacedBy(3.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(
                imageVector = Icons.Filled.Star,
                contentDescription = null,
                modifier = Modifier.size(11.dp),
            )
            Text(
                text = stringResource(R.string.matches_detail_motm),
                style = MaterialTheme.typography.labelSmall,
            )
        }
    }
}

// ---------------------------------------------------------------------------
// Preview
// ---------------------------------------------------------------------------

@Preview(showBackground = true, backgroundColor = 0xFFFFFBFF)
@Composable
private fun MatchDetailScreenPreview() {
    val match = Match(
        configId = "preview-match",
        startAtIso = "2026-02-21T15:00:00Z",
        season = "2026-2027",
        name = "MOTM: Arsenal vs Chelsea 2026-02-21 15:00:00",
        teamA = "Arsenal",
        teamB = "Chelsea",
        mvpIndex = 0,
        players = listOf(
            PlayerVote("Bukayo Saka", 62, 52.0),
            PlayerVote("Declan Rice", 12, 10.0),
            PlayerVote("Martin Odegaard", 11, 9.0),
            PlayerVote("Cole Palmer", 35, 29.0),
        ),
    )

    MVPPredictorTheme {
        MatchDetailScreen(
            state = MatchDetailUiState(
                isLoading = false,
                match = match,
            ),
            onRetry = {},
        )
    }
}
