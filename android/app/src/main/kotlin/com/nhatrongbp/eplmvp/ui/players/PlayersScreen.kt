package com.nhatrongbp.eplmvp.ui.players

import androidx.annotation.StringRes
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.DateRange
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.nhatrongbp.eplmvp.R
import com.nhatrongbp.eplmvp.domain.PlayerSortField
import com.nhatrongbp.eplmvp.domain.PlayerStat
import com.nhatrongbp.eplmvp.domain.TeamCodes
import com.nhatrongbp.eplmvp.ui.components.TeamLogo
import com.nhatrongbp.eplmvp.ui.dashboard.DashboardUiState
import com.nhatrongbp.eplmvp.ui.dashboard.DashboardViewModel
import com.nhatrongbp.eplmvp.ui.format.formatPercent
import com.nhatrongbp.eplmvp.ui.format.formatVotes
import com.nhatrongbp.eplmvp.ui.format.seasonLabel
import com.nhatrongbp.eplmvp.ui.theme.EplGreen
import com.nhatrongbp.eplmvp.ui.theme.EplPurple
import com.nhatrongbp.eplmvp.ui.theme.MVPPredictorTheme

object PlayersTestTags {
    const val Screen = "players_screen"
    const val List = "players_list"
    const val SeasonSelector = "players_season_selector"
    const val TeamSelector = "players_team_selector"
    const val MvpCard = "players_mvp_card"
    const val SortDirection = "players_sort_direction"
    const val CompareButton = "players_compare_button"
    const val CompareBar = "players_compare_bar"
    const val CompareOpen = "players_compare_open"
    const val TeamPickerSheet = "players_team_picker_sheet"
    const val CompareSheet = "players_compare_sheet"
    const val DetailSheet = "players_detail_sheet"

    fun sortChip(field: PlayerSortField): String =
        "players_sort_${field.name.lowercase()}"

    fun playerRow(key: String): String = "players_row_$key"

    fun teamOption(code: String): String = "players_team_option_$code"
}

@Composable
fun PlayersRoute(
    viewModel: DashboardViewModel,
    onOpenData: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    PlayersScreen(
        state = state,
        onSelectSeason = viewModel::selectSeason,
        onSelectTeam = viewModel::selectTeam,
        onSortField = viewModel::setSortField,
        onToggleSortDirection = viewModel::toggleSortDirection,
        onEnterCompareMode = viewModel::enterCompareMode,
        onExitCompareMode = viewModel::exitCompareMode,
        onToggleCompare = viewModel::toggleCompare,
        onOpenData = onOpenData,
        onRetry = viewModel::retry,
        modifier = modifier,
    )
}

@Composable
fun PlayersScreen(
    state: DashboardUiState,
    onSelectSeason: (String) -> Unit,
    onSelectTeam: (String) -> Unit,
    onSortField: (PlayerSortField) -> Unit,
    onToggleSortDirection: () -> Unit,
    onEnterCompareMode: () -> Unit,
    onExitCompareMode: () -> Unit,
    onToggleCompare: (String) -> Unit,
    onOpenData: () -> Unit,
    onRetry: () -> Unit,
    modifier: Modifier = Modifier,
) {
    var teamPickerOpen by rememberSaveable { mutableStateOf(false) }
    var compareSheetOpen by rememberSaveable { mutableStateOf(false) }
    var detailPlayerKey by rememberSaveable { mutableStateOf<String?>(null) }

    val detailPlayer = detailPlayerKey?.let { key ->
        state.players.firstOrNull { it.key == key }
    }
    val detailRank = detailPlayer?.let { player ->
        state.players.indexOf(player) + 1
    } ?: 0

    LaunchedEffect(state.selectedSeason, state.selectedTeam) {
        detailPlayerKey = null
        compareSheetOpen = false
    }

    Box(
        modifier = modifier
            .fillMaxSize()
            .testTag(PlayersTestTags.Screen),
    ) {
        when {
            state.isLoading -> LoadingState()
            state.loadError -> ErrorState(onRetry = onRetry)
            state.seasons.isEmpty() -> NoDataState(onOpenData = onOpenData)
            else -> {
                LazyColumn(
                    modifier = Modifier
                        .fillMaxSize()
                        .testTag(PlayersTestTags.List),
                    contentPadding = PaddingValues(
                        start = 20.dp,
                        end = 20.dp,
                        top = 12.dp,
                        bottom = if (state.compareMode) 124.dp else 28.dp,
                    ),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    item(key = "header") {
                        PlayersHeader(
                            season = state.selectedSeason,
                            seasons = state.seasons,
                            team = state.selectedTeam,
                            onSelectSeason = onSelectSeason,
                            onChangeTeam = { teamPickerOpen = true },
                        )
                    }

                    state.mvp?.let { mvp ->
                        item(key = "mvp") {
                            MvpHeroCard(mvp = mvp)
                        }
                    }

                    item(key = "sort") {
                        SortSection(
                            sortField = state.sortField,
                            ascending = state.ascending,
                            showCompareButton = state.players.size >= 2 && !state.compareMode,
                            onSortField = onSortField,
                            onToggleSortDirection = onToggleSortDirection,
                            onEnterCompareMode = onEnterCompareMode,
                        )
                    }

                    if (state.players.isEmpty()) {
                        item(key = "no_players") {
                            NoPlayersState(
                                teamCode = state.selectedTeam,
                                season = state.selectedSeason,
                            )
                        }
                    } else {
                        itemsIndexed(
                            items = state.players,
                            key = { _, player -> player.key },
                        ) { index, player ->
                            PlayerRowCard(
                                rank = index + 1,
                                player = player,
                                isMvp = player.key == state.mvp?.key,
                                compareMode = state.compareMode,
                                selectedForCompare = player.key in state.compareSelection,
                                selectionLimitReached =
                                    state.compareSelection.size >= DashboardViewModel.MAX_COMPARE_PLAYERS,
                                onClick = {
                                    if (state.compareMode) {
                                        onToggleCompare(player.key)
                                    } else {
                                        detailPlayerKey = player.key
                                    }
                                },
                            )
                        }
                    }
                }

                if (state.compareMode) {
                    CompareActionBar(
                        selectedCount = state.compareSelection.size,
                        onOpenCompare = { compareSheetOpen = true },
                        onExit = onExitCompareMode,
                        modifier = Modifier
                            .align(Alignment.BottomCenter)
                            .padding(horizontal = 16.dp, vertical = 12.dp),
                    )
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

    if (compareSheetOpen) {
        val selectedPlayers = state.players.filter { it.key in state.compareSelection }
        ComparePlayersSheet(
            players = selectedPlayers,
            onDismiss = { compareSheetOpen = false },
        )
    }

    if (detailPlayer != null) {
        PlayerDetailSheet(
            player = detailPlayer,
            rank = detailRank,
            isMvp = detailPlayer.key == state.mvp?.key,
            onDismiss = { detailPlayerKey = null },
        )
    }
}

// ---------------------------------------------------------------------------
// Header, MVP and controls
// ---------------------------------------------------------------------------

@Composable
private fun PlayersHeader(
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
            SeasonSelector(
                season = season,
                seasons = seasons,
                onSelectSeason = onSelectSeason,
            )
        }

        TeamSelectorCard(
            team = team,
            onChangeTeam = onChangeTeam,
        )
    }
}

@Composable
private fun SeasonSelector(
    season: String?,
    seasons: List<String>,
    onSelectSeason: (String) -> Unit,
) {
    var expanded by remember { mutableStateOf(false) }

    Box {
        FilledTonalButton(
            onClick = { expanded = true },
            modifier = Modifier.testTag(PlayersTestTags.SeasonSelector),
            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp),
        ) {
            Icon(
                imageVector = Icons.Filled.DateRange,
                contentDescription = null,
                modifier = Modifier.size(18.dp),
            )
            Spacer(Modifier.size(8.dp))
            Text(
                text = seasonLabel(season),
                style = MaterialTheme.typography.labelLarge,
            )
            Icon(
                imageVector = Icons.Filled.KeyboardArrowDown,
                contentDescription = null,
                modifier = Modifier.size(18.dp),
            )
        }

        DropdownMenu(
            expanded = expanded,
            onDismissRequest = { expanded = false },
        ) {
            seasons.forEach { item ->
                DropdownMenuItem(
                    text = { Text(seasonLabel(item)) },
                    onClick = {
                        expanded = false
                        onSelectSeason(item)
                    },
                    trailingIcon = {
                        if (item == season) {
                            Icon(
                                imageVector = Icons.Filled.Check,
                                contentDescription = null,
                            )
                        }
                    },
                )
            }
        }
    }
}

@Composable
private fun TeamSelectorCard(
    team: String?,
    onChangeTeam: () -> Unit,
) {
    Card(
        onClick = onChangeTeam,
        modifier = Modifier
            .fillMaxWidth()
            .testTag(PlayersTestTags.TeamSelector),
        shape = RoundedCornerShape(24.dp),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surfaceContainerLow,
        ),
        border = BorderStroke(
            width = 1.dp,
            color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f),
        ),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            horizontalArrangement = Arrangement.spacedBy(14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                modifier = Modifier
                    .size(62.dp)
                    .background(MaterialTheme.colorScheme.surfaceVariant, CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                if (team != null) {
                    TeamLogo(
                        teamCode = team,
                        contentDescription = stringResource(R.string.content_team_logo, team),
                        modifier = Modifier.size(52.dp),
                    )
                } else {
                    Icon(
                        imageVector = Icons.Filled.Person,
                        contentDescription = null,
                        modifier = Modifier.size(30.dp),
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                Text(
                    text = stringResource(R.string.players_team_label),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Text(
                    text = team ?: "—",
                    style = MaterialTheme.typography.headlineSmall,
                )
                if (team != null) {
                    Text(
                        text = TeamCodes.displayName(team),
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }

            Text(
                text = stringResource(R.string.players_change_team),
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.primary,
            )
            Icon(
                imageVector = Icons.AutoMirrored.Filled.KeyboardArrowRight,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
            )
        }
    }
}

@Composable
private fun MvpHeroCard(mvp: PlayerStat) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .testTag(PlayersTestTags.MvpCard),
        shape = RoundedCornerShape(28.dp),
        colors = CardDefaults.cardColors(containerColor = Color.Transparent),
        elevation = CardDefaults.cardElevation(defaultElevation = 6.dp),
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .background(
                    Brush.linearGradient(
                        colors = listOf(
                            EplPurple,
                            Color(0xFF7A0A7D),
                            Color(0xFF17001F),
                        ),
                    ),
                ),
        ) {
            TeamLogo(
                teamCode = mvp.team,
                contentDescription = null,
                modifier = Modifier
                    .size(210.dp)
                    .align(Alignment.TopEnd)
                    .offset(x = 56.dp, y = (-48).dp)
                    .alpha(0.16f),
            )

            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(9.dp),
            ) {
                Surface(
                    shape = RoundedCornerShape(50),
                    color = EplGreen,
                    contentColor = EplPurple,
                ) {
                    Text(
                        text = stringResource(R.string.players_mvp_badge),
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                    )
                }

                Text(
                    text = mvp.name,
                    style = MaterialTheme.typography.headlineMedium,
                    color = Color.White,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )

                Text(
                    text = "${mvp.team} · ${TeamCodes.displayName(mvp.team)}",
                    style = MaterialTheme.typography.labelLarge,
                    color = Color.White.copy(alpha = 0.78f),
                )

                Row(
                    modifier = Modifier.padding(top = 4.dp),
                    horizontalArrangement = Arrangement.spacedBy(22.dp),
                ) {
                    HeroMetric(
                        value = mvp.mvpCount.toString(),
                        label = stringResource(R.string.players_metric_motm),
                    )
                    HeroMetric(
                        value = formatVotes(mvp.totalVotes),
                        label = stringResource(R.string.players_metric_votes),
                    )
                    HeroMetric(
                        value = formatPercent(mvp.avgPct),
                        label = stringResource(R.string.players_metric_avg),
                    )
                }
            }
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
private fun SortSection(
    sortField: PlayerSortField,
    ascending: Boolean,
    showCompareButton: Boolean,
    onSortField: (PlayerSortField) -> Unit,
    onToggleSortDirection: () -> Unit,
    onEnterCompareMode: () -> Unit,
) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = stringResource(R.string.players_sort_label),
                style = MaterialTheme.typography.titleMedium,
                modifier = Modifier.weight(1f),
            )

            IconButton(
                onClick = onToggleSortDirection,
                modifier = Modifier.testTag(PlayersTestTags.SortDirection),
            ) {
                Icon(
                    imageVector = if (ascending) {
                        Icons.Filled.KeyboardArrowUp
                    } else {
                        Icons.Filled.KeyboardArrowDown
                    },
                    contentDescription = stringResource(
                        if (ascending) {
                            R.string.players_sort_ascending
                        } else {
                            R.string.players_sort_descending
                        },
                    ),
                )
            }

            if (showCompareButton) {
                FilledTonalButton(
                    onClick = onEnterCompareMode,
                    modifier = Modifier.testTag(PlayersTestTags.CompareButton),
                    contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp),
                ) {
                    Text(stringResource(R.string.players_compare))
                }
            }
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            SORT_FIELDS.forEach { field ->
                FilterChip(
                    selected = sortField == field,
                    onClick = { onSortField(field) },
                    label = { Text(stringResource(sortFieldLabel(field))) },
                    modifier = Modifier.testTag(PlayersTestTags.sortChip(field)),
                )
            }
        }
    }
}

@StringRes
private fun sortFieldLabel(field: PlayerSortField): Int = when (field) {
    PlayerSortField.MVP_COUNT -> R.string.players_sort_mvp
    PlayerSortField.OVER_10_PCT_MATCHES -> R.string.players_sort_over_10
    PlayerSortField.TOTAL_VOTES -> R.string.players_sort_votes
    PlayerSortField.TOTAL_PERCENTAGE -> R.string.players_sort_total_pct
    PlayerSortField.AVG_PCT -> R.string.players_sort_avg_pct
}

private val SORT_FIELDS = listOf(
    PlayerSortField.MVP_COUNT,
    PlayerSortField.OVER_10_PCT_MATCHES,
    PlayerSortField.TOTAL_VOTES,
    PlayerSortField.TOTAL_PERCENTAGE,
    PlayerSortField.AVG_PCT,
)

// ---------------------------------------------------------------------------
// Player list
// ---------------------------------------------------------------------------

@Composable
private fun PlayerRowCard(
    rank: Int,
    player: PlayerStat,
    isMvp: Boolean,
    compareMode: Boolean,
    selectedForCompare: Boolean,
    selectionLimitReached: Boolean,
    onClick: () -> Unit,
) {
    val selectDescription = stringResource(
        R.string.players_compare_select_player,
        player.name,
    )

    Card(
        onClick = onClick,
        modifier = Modifier
            .fillMaxWidth()
            .testTag(PlayersTestTags.playerRow(player.key)),
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(
            containerColor = if (isMvp) {
                MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.42f)
            } else {
                MaterialTheme.colorScheme.surfaceContainerLow
            },
        ),
        border = if (isMvp) {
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
                .padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                RankBadge(rank = rank, isMvp = isMvp)

                TeamLogo(
                    teamCode = player.team,
                    contentDescription = stringResource(
                        R.string.content_team_logo,
                        player.team,
                    ),
                    modifier = Modifier.size(34.dp),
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
                            text = player.name,
                            style = MaterialTheme.typography.titleMedium,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f),
                        )
                        if (isMvp) {
                            MvpBadge()
                        }
                    }
                    Text(
                        text = "${player.team} · ${TeamCodes.displayName(player.team)}",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }

                if (compareMode) {
                    Checkbox(
                        checked = selectedForCompare,
                        onCheckedChange = { onClick() },
                        enabled = selectedForCompare || !selectionLimitReached,
                        modifier = Modifier.semantics {
                            contentDescription = selectDescription
                        },
                    )
                } else {
                    Icon(
                        imageVector = Icons.AutoMirrored.Filled.KeyboardArrowRight,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                MetricBlock(
                    value = player.mvpCount.toString(),
                    label = stringResource(R.string.players_metric_motm),
                    modifier = Modifier.weight(0.8f),
                )
                MetricBlock(
                    value = player.over10PctMatches.toString(),
                    label = stringResource(R.string.players_metric_matches_10),
                    modifier = Modifier.weight(0.9f),
                )
                MetricBlock(
                    value = formatVotes(player.totalVotes),
                    label = stringResource(R.string.players_metric_votes),
                    modifier = Modifier.weight(1.2f),
                )
                MetricBlock(
                    value = formatPercent(player.avgPct),
                    label = stringResource(R.string.players_metric_avg),
                    modifier = Modifier.weight(1.1f),
                )
            }

            LinearProgressIndicator(
                progress = { (player.avgPct / 100.0).toFloat().coerceIn(0f, 1f) },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(5.dp)
                    .clip(RoundedCornerShape(50)),
                color = if (isMvp) {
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
private fun RowScope.MetricBlock(
    value: String,
    label: String,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier,
        verticalArrangement = Arrangement.spacedBy(1.dp),
    ) {
        Text(
            text = value,
            style = MaterialTheme.typography.titleMedium,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 1,
        )
    }
}

@Composable
private fun RankBadge(rank: Int, isMvp: Boolean) {
    Surface(
        shape = CircleShape,
        color = if (isMvp) {
            MaterialTheme.colorScheme.primary
        } else {
            MaterialTheme.colorScheme.surfaceVariant
        },
        contentColor = if (isMvp) {
            MaterialTheme.colorScheme.onPrimary
        } else {
            MaterialTheme.colorScheme.onSurfaceVariant
        },
    ) {
        Box(
            modifier = Modifier.size(28.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = rank.toString(),
                style = MaterialTheme.typography.labelMedium,
            )
        }
    }
}

@Composable
private fun MvpBadge() {
    Surface(
        shape = RoundedCornerShape(50),
        color = MaterialTheme.colorScheme.tertiaryContainer,
        contentColor = MaterialTheme.colorScheme.onTertiaryContainer,
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp),
            horizontalArrangement = Arrangement.spacedBy(3.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(
                imageVector = Icons.Filled.Star,
                contentDescription = null,
                modifier = Modifier.size(12.dp),
            )
            Text(
                text = stringResource(R.string.players_mvp_short),
                style = MaterialTheme.typography.labelSmall,
            )
        }
    }
}

@Composable
private fun CompareActionBar(
    selectedCount: Int,
    onOpenCompare: () -> Unit,
    onExit: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier
            .widthIn(max = 620.dp)
            .fillMaxWidth()
            .testTag(PlayersTestTags.CompareBar),
        shape = RoundedCornerShape(24.dp),
        color = MaterialTheme.colorScheme.surfaceContainerHigh,
        tonalElevation = 6.dp,
        shadowElevation = 10.dp,
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(start = 16.dp, end = 6.dp, top = 8.dp, bottom = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(1.dp),
            ) {
                Text(
                    text = stringResource(
                        R.string.players_compare_selected,
                        selectedCount,
                        DashboardViewModel.MAX_COMPARE_PLAYERS,
                    ),
                    style = MaterialTheme.typography.titleMedium,
                )
                if (selectedCount < 2) {
                    Text(
                        text = stringResource(R.string.players_compare_hint),
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            TextButton(
                onClick = onOpenCompare,
                enabled = selectedCount >= 2,
                modifier = Modifier.testTag(PlayersTestTags.CompareOpen),
            ) {
                Text(stringResource(R.string.players_compare_open))
            }

            IconButton(onClick = onExit) {
                Icon(
                    imageVector = Icons.Filled.Close,
                    contentDescription = stringResource(R.string.players_compare_exit),
                )
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Loading / empty / error states
// ---------------------------------------------------------------------------

@Composable
private fun LoadingState() {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(28.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        CircularProgressIndicator()
        Spacer(Modifier.height(16.dp))
        Text(
            text = stringResource(R.string.players_loading),
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun ErrorState(onRetry: () -> Unit) {
    MessageState(
        icon = Icons.Filled.Warning,
        title = stringResource(R.string.players_error_title),
        body = stringResource(R.string.players_error_body),
        actionLabel = stringResource(R.string.players_retry),
        onAction = onRetry,
    )
}

@Composable
private fun NoDataState(onOpenData: () -> Unit) {
    MessageState(
        icon = Icons.Filled.Info,
        title = stringResource(R.string.players_no_data_title),
        body = stringResource(R.string.players_no_data_body),
        actionLabel = stringResource(R.string.players_no_data_action),
        onAction = onOpenData,
    )
}

@Composable
private fun NoPlayersState(teamCode: String?, season: String?) {
    MessageState(
        icon = Icons.Filled.Person,
        title = stringResource(
            R.string.players_no_players_title,
            teamCode ?: "—",
        ),
        body = stringResource(
            R.string.players_no_players_body,
            seasonLabel(season),
        ),
        actionLabel = null,
        onAction = null,
    )
}

@Composable
private fun MessageState(
    icon: ImageVector,
    title: String,
    body: String,
    actionLabel: String?,
    onAction: (() -> Unit)?,
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(28.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Surface(
            modifier = Modifier.size(84.dp),
            shape = RoundedCornerShape(28.dp),
            color = MaterialTheme.colorScheme.primaryContainer,
            contentColor = MaterialTheme.colorScheme.onPrimaryContainer,
        ) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Icon(
                    imageVector = icon,
                    contentDescription = null,
                    modifier = Modifier.size(38.dp),
                )
            }
        }

        Spacer(Modifier.height(16.dp))
        Text(
            text = title,
            style = MaterialTheme.typography.headlineSmall,
        )
        Spacer(Modifier.height(6.dp))
        Text(
            text = body,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        if (actionLabel != null && onAction != null) {
            Spacer(Modifier.height(18.dp))
            Button(onClick = onAction) {
                Text(actionLabel)
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Preview
// ---------------------------------------------------------------------------

@Preview(showBackground = true, backgroundColor = 0xFFFFFBFF)
@Composable
private fun PlayersScreenPreview() {
    val players = listOf(
        PlayerStat(
            key = "ARS Bukayo Saka",
            name = "Bukayo Saka",
            team = "ARS",
            mvpCount = 6,
            over10PctMatches = 18,
            totalVotes = 2450,
            totalPercentage = 415.5,
            avgPct = 23.08,
        ),
        PlayerStat(
            key = "ARS Martin Odegaard",
            name = "Martin Odegaard",
            team = "ARS",
            mvpCount = 4,
            over10PctMatches = 15,
            totalVotes = 1930,
            totalPercentage = 332.0,
            avgPct = 22.13,
        ),
        PlayerStat(
            key = "ARS Declan Rice",
            name = "Declan Rice",
            team = "ARS",
            mvpCount = 3,
            over10PctMatches = 14,
            totalVotes = 1440,
            totalPercentage = 286.4,
            avgPct = 20.46,
        ),
    )

    MVPPredictorTheme {
        PlayersScreen(
            state = DashboardUiState(
                isLoading = false,
                seasons = listOf("2026-2027", "2025-2026"),
                selectedSeason = "2026-2027",
                teams = listOf("ARS", "CHE", "LIV"),
                selectedTeam = "ARS",
                players = players,
                mvp = players.first(),
            ),
            onSelectSeason = {},
            onSelectTeam = {},
            onSortField = {},
            onToggleSortDirection = {},
            onEnterCompareMode = {},
            onExitCompareMode = {},
            onToggleCompare = {},
            onOpenData = {},
            onRetry = {},
        )
    }
}
