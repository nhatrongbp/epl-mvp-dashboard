package com.nhatrongbp.eplmvp.ui.matches

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DateRange
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.nhatrongbp.eplmvp.R
import com.nhatrongbp.eplmvp.domain.Match
import com.nhatrongbp.eplmvp.domain.MatchDates
import com.nhatrongbp.eplmvp.domain.MatchVotes
import com.nhatrongbp.eplmvp.domain.PlayerVote
import com.nhatrongbp.eplmvp.domain.TeamCodes
import com.nhatrongbp.eplmvp.ui.components.LoadingState
import com.nhatrongbp.eplmvp.ui.components.MessageState
import com.nhatrongbp.eplmvp.ui.components.SeasonSelectorButton
import com.nhatrongbp.eplmvp.ui.components.TeamLogo
import com.nhatrongbp.eplmvp.ui.components.TeamPickerSheet
import com.nhatrongbp.eplmvp.ui.components.TeamSelectorCard
import com.nhatrongbp.eplmvp.ui.dashboard.DashboardUiState
import com.nhatrongbp.eplmvp.ui.dashboard.DashboardViewModel
import com.nhatrongbp.eplmvp.ui.format.formatPercent
import com.nhatrongbp.eplmvp.ui.format.seasonLabel
import com.nhatrongbp.eplmvp.ui.theme.MVPPredictorTheme

object MatchesTestTags {
    const val Screen = "matches_screen"
    const val List = "matches_list"
    const val SeasonSelector = "matches_season_selector"
    const val TeamSelector = "matches_team_selector"
    const val Empty = "matches_empty"

    fun card(configId: String): String = "matches_card_$configId"
}

@Composable
fun MatchesRoute(
    viewModel: DashboardViewModel,
    isRefreshing: Boolean,
    onRefresh: () -> Unit,
    onOpenData: () -> Unit,
    onOpenMatch: (season: String, configId: String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    MatchesScreen(
        state = state,
        onSelectSeason = viewModel::selectSeason,
        onSelectTeam = viewModel::selectTeam,
        onRetry = viewModel::retry,
        onOpenData = onOpenData,
        onOpenMatch = { match ->
            state.selectedSeason?.let { season ->
                onOpenMatch(season, match.configId)
            }
        },
        isRefreshing = isRefreshing,
        onRefresh = onRefresh,
        modifier = modifier,
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MatchesScreen(
    state: DashboardUiState,
    onSelectSeason: (String) -> Unit,
    onSelectTeam: (String) -> Unit,
    onRetry: () -> Unit,
    onOpenData: () -> Unit,
    onOpenMatch: (Match) -> Unit,
    modifier: Modifier = Modifier,
    isRefreshing: Boolean = false,
    onRefresh: () -> Unit = {},
) {
    var teamPickerOpen by rememberSaveable { mutableStateOf(false) }

    Box(
        modifier = modifier
            .fillMaxSize()
            .testTag(MatchesTestTags.Screen),
    ) {
        when {
            state.isLoading -> LoadingState(
                message = stringResource(R.string.matches_loading),
            )

            state.loadError -> MessageState(
                icon = Icons.Filled.Warning,
                title = stringResource(R.string.matches_error_title),
                body = stringResource(R.string.matches_error_body),
                actionLabel = stringResource(R.string.matches_retry),
                onAction = onRetry,
            )

            state.seasons.isEmpty() -> MessageState(
                icon = Icons.Filled.Info,
                title = stringResource(R.string.players_no_data_title),
                body = stringResource(R.string.players_no_data_body),
                actionLabel = stringResource(R.string.players_no_data_action),
                onAction = onOpenData,
            )

            else -> PullToRefreshBox(
                isRefreshing = isRefreshing,
                onRefresh = onRefresh,
                modifier = Modifier.fillMaxSize(),
            ) {
                LazyColumn(
                    modifier = Modifier
                        .fillMaxSize()
                        .testTag(MatchesTestTags.List),
                    contentPadding = PaddingValues(
                        start = 20.dp,
                        end = 20.dp,
                        top = 12.dp,
                        bottom = 28.dp,
                    ),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    item(key = "header") {
                        MatchesHeader(
                            season = state.selectedSeason,
                            seasons = state.seasons,
                            team = state.selectedTeam,
                            onSelectSeason = onSelectSeason,
                            onChangeTeam = { teamPickerOpen = true },
                        )
                    }

                    if (state.matches.isEmpty()) {
                        item(key = "empty") {
                            MessageState(
                                icon = Icons.Filled.DateRange,
                                title = stringResource(
                                    R.string.matches_no_matches_title,
                                    state.selectedTeam ?: "—",
                                ),
                                body = stringResource(
                                    R.string.matches_no_matches_body,
                                    seasonLabel(state.selectedSeason),
                                ),
                                actionLabel = stringResource(R.string.matches_change_team),
                                onAction = { teamPickerOpen = true },
                                modifier = Modifier
                                    .fillParentMaxHeight(0.68f)
                                    .testTag(MatchesTestTags.Empty),
                            )
                        }
                    } else {
                        item(key = "summary") {
                            Text(
                                text = pluralStringResource(
                                    R.plurals.matches_count,
                                    state.matches.size,
                                    state.matches.size,
                                ),
                                style = MaterialTheme.typography.labelLarge,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }

                        items(
                            items = state.matches,
                            key = { it.configId },
                        ) { match ->
                            MatchCard(
                                match = match,
                                teamCode = state.selectedTeam,
                                onClick = { onOpenMatch(match) },
                            )
                        }
                    }
                }
            }
        }
    }

    if (teamPickerOpen) {
        TeamPickerSheet(
            teams = state.teams,
            selectedTeam = state.selectedTeam,
            season = state.selectedSeason,
            onSelect = { teamCode ->
                onSelectTeam(teamCode)
                teamPickerOpen = false
            },
            onDismiss = { teamPickerOpen = false },
        )
    }
}

@Composable
private fun MatchesHeader(
    season: String?,
    seasons: List<String>,
    team: String?,
    onSelectSeason: (String) -> Unit,
    onChangeTeam: () -> Unit,
) {
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = stringResource(R.string.players_season_label),
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.weight(1f))
            SeasonSelectorButton(
                season = season,
                seasons = seasons,
                onSelectSeason = onSelectSeason,
                modifier = Modifier.testTag(MatchesTestTags.SeasonSelector),
            )
        }

        TeamSelectorCard(
            team = team,
            onChangeTeam = onChangeTeam,
            modifier = Modifier.testTag(MatchesTestTags.TeamSelector),
        )
    }
}

@Composable
private fun MatchCard(
    match: Match,
    teamCode: String?,
    onClick: () -> Unit,
) {
    val winner = MatchVotes.winner(match)
    val isHome = teamCode != null && match.isHomeTeam(teamCode)

    Card(
        onClick = onClick,
        modifier = Modifier
            .fillMaxWidth()
            .testTag(MatchesTestTags.card(match.configId)),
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
                if (teamCode != null) {
                    VenueChip(isHome = isHome)
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                MatchTeam(
                    teamName = match.teamA,
                    highlight = isHome,
                    modifier = Modifier.weight(1f),
                )
                Text(
                    text = stringResource(R.string.matches_detail_versus),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                MatchTeam(
                    teamName = match.teamB,
                    highlight = teamCode != null && !isHome,
                    modifier = Modifier.weight(1f),
                )
            }

            HorizontalDivider(
                color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f),
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Surface(
                    modifier = Modifier.size(28.dp),
                    shape = RoundedCornerShape(50),
                    color = MaterialTheme.colorScheme.tertiaryContainer,
                    contentColor = MaterialTheme.colorScheme.onTertiaryContainer,
                ) {
                    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                        Icon(
                            imageVector = Icons.Filled.Star,
                            contentDescription = null,
                            modifier = Modifier.size(16.dp),
                        )
                    }
                }

                Column(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(1.dp),
                ) {
                    if (winner != null) {
                        Text(
                            text = stringResource(R.string.matches_card_motm, winner.name),
                            style = MaterialTheme.typography.titleMedium,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                        Text(
                            text = winner.teamCode,
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    } else {
                        Text(
                            text = stringResource(R.string.matches_card_no_motm),
                            style = MaterialTheme.typography.titleMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }

                if (winner != null) {
                    Text(
                        text = formatPercent(winner.percentage),
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.tertiary,
                    )
                }
            }
        }
    }
}

@Composable
private fun RowScope.MatchTeam(
    teamName: String,
    highlight: Boolean,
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
            contentDescription = stringResource(
                R.string.content_team_logo,
                teamName.ifBlank { stringResource(R.string.matches_unknown_team) },
            ),
            modifier = Modifier.size(40.dp),
        )
        Text(
            text = teamName.ifBlank { stringResource(R.string.matches_unknown_team) },
            style = MaterialTheme.typography.bodyMedium,
            textAlign = TextAlign.Center,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
            color = if (highlight) {
                MaterialTheme.colorScheme.primary
            } else {
                MaterialTheme.colorScheme.onSurface
            },
        )
    }
}

@Composable
private fun VenueChip(isHome: Boolean) {
    Surface(
        shape = RoundedCornerShape(50),
        color = if (isHome) {
            MaterialTheme.colorScheme.primaryContainer
        } else {
            MaterialTheme.colorScheme.surfaceVariant
        },
        contentColor = if (isHome) {
            MaterialTheme.colorScheme.onPrimaryContainer
        } else {
            MaterialTheme.colorScheme.onSurfaceVariant
        },
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
            horizontalArrangement = Arrangement.spacedBy(4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (isHome) {
                Icon(
                    imageVector = Icons.Filled.Home,
                    contentDescription = null,
                    modifier = Modifier.size(12.dp),
                )
            }
            Text(
                text = stringResource(
                    if (isHome) R.string.matches_home else R.string.matches_away,
                ),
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
private fun MatchesScreenPreview() {
    val matches = listOf(
        Match(
            configId = "preview-1",
            startAtIso = "2026-02-21T15:00:00Z",
            name = "MOTM: Arsenal vs Chelsea 2026-02-21 15:00:00",
            teamA = "Arsenal",
            teamB = "Chelsea",
            mvpIndex = 0,
            players = listOf(
                PlayerVote("Bukayo Saka", 62, 52.0),
                PlayerVote("Cole Palmer", 40, 33.0),
            ),
        ),
        Match(
            configId = "preview-2",
            startAtIso = "2026-02-14T12:30:00Z",
            name = "MOTM: Liverpool vs Arsenal 2026-02-14 12:30:00",
            teamA = "Liverpool",
            teamB = "Arsenal",
            mvpIndex = 1,
            players = listOf(
                PlayerVote("Mohamed Salah", 35, 40.0),
                PlayerVote("Martin Odegaard", 45, 51.0),
            ),
        ),
    )

    MVPPredictorTheme {
        MatchesScreen(
            state = DashboardUiState(
                isLoading = false,
                seasons = listOf("2026-2027", "2025-2026"),
                selectedSeason = "2026-2027",
                teams = listOf("ARS", "CHE", "LIV"),
                selectedTeam = "ARS",
                matches = matches,
            ),
            onSelectSeason = {},
            onSelectTeam = {},
            onRetry = {},
            onOpenData = {},
            onOpenMatch = {},
        )
    }
}
