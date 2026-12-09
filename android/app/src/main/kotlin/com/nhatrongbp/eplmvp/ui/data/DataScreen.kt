package com.nhatrongbp.eplmvp.ui.data

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.DateRange
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.nhatrongbp.eplmvp.BuildConfig
import com.nhatrongbp.eplmvp.R
import com.nhatrongbp.eplmvp.data.fetch.FailedMatch
import com.nhatrongbp.eplmvp.data.fetch.FetchStage
import com.nhatrongbp.eplmvp.data.fetch.FetchState
import com.nhatrongbp.eplmvp.data.fetch.FetchSummary
import com.nhatrongbp.eplmvp.data.repo.SeasonOverview
import com.nhatrongbp.eplmvp.domain.MatchDates
import com.nhatrongbp.eplmvp.ui.components.LoadingState
import com.nhatrongbp.eplmvp.ui.format.formatBytes
import com.nhatrongbp.eplmvp.ui.format.formatDateTime
import com.nhatrongbp.eplmvp.ui.format.seasonLabel
import com.nhatrongbp.eplmvp.ui.theme.MVPPredictorTheme
import java.time.Instant

object DataTestTags {
    const val Screen = "data_screen"
    const val List = "data_list"
    const val FetchStatus = "data_fetch_status"
    const val FetchProgress = "data_fetch_progress"
    const val FetchCancel = "data_fetch_cancel"
    const val FetchRetry = "data_fetch_retry"
    const val FetchNew = "data_fetch_new"
    const val ForceRefresh = "data_force_refresh"
    const val Reset = "data_reset"
    const val ConfirmForceDialog = "data_confirm_force"
    const val ConfirmResetDialog = "data_confirm_reset"
    const val ConfirmAction = "data_confirm_action"
    const val History = "data_history"
    const val Overview = "data_overview"
    const val About = "data_about"
}

@Composable
fun DataRoute(
    viewModel: DataViewModel,
    modifier: Modifier = Modifier,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()

    DataScreen(
        state = state,
        onFetchNew = { viewModel.startFetch(forceRefresh = false) },
        onForceRefresh = { viewModel.startFetch(forceRefresh = true) },
        onCancelFetch = viewModel::cancelFetch,
        onReset = viewModel::resetToSeed,
        onReloadInfo = viewModel::reloadOverview,
        modifier = modifier,
    )
}

@Composable
fun DataScreen(
    state: DataUiState,
    onFetchNew: () -> Unit,
    onForceRefresh: () -> Unit,
    onCancelFetch: () -> Unit,
    onReset: () -> Unit,
    onReloadInfo: () -> Unit,
    modifier: Modifier = Modifier,
) {
    var confirmForce by rememberSaveable { mutableStateOf(false) }
    var confirmReset by rememberSaveable { mutableStateOf(false) }

    if (confirmForce) {
        ConfirmDialog(
            tag = DataTestTags.ConfirmForceDialog,
            icon = Icons.Filled.Refresh,
            title = stringResource(R.string.data_confirm_force_title),
            body = stringResource(R.string.data_confirm_force_body),
            confirmLabel = stringResource(R.string.data_confirm_force_action),
            onConfirm = {
                confirmForce = false
                onForceRefresh()
            },
            onDismiss = { confirmForce = false },
        )
    }

    if (confirmReset) {
        ConfirmDialog(
            tag = DataTestTags.ConfirmResetDialog,
            icon = Icons.Filled.Delete,
            title = stringResource(R.string.data_confirm_reset_title),
            body = stringResource(R.string.data_confirm_reset_body),
            confirmLabel = stringResource(R.string.data_confirm_reset_action),
            destructive = true,
            onConfirm = {
                confirmReset = false
                onReset()
            },
            onDismiss = { confirmReset = false },
        )
    }

    if (state.isLoading) {
        LoadingState(
            message = stringResource(R.string.data_loading),
            modifier = modifier.testTag(DataTestTags.Screen),
        )
        return
    }

    LazyColumn(
        modifier = modifier
            .fillMaxSize()
            .testTag(DataTestTags.Screen),
        contentPadding = PaddingValues(
            start = 20.dp,
            end = 20.dp,
            top = 12.dp,
            bottom = 28.dp,
        ),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item(key = "status") {
            FetchStatusCard(
                state = state.fetchState,
                onCancelFetch = onCancelFetch,
                onFetchNew = onFetchNew,
                onForceRefresh = onForceRefresh,
            )
        }

        item(key = "actions") {
            ActionsCard(
                enabled = !state.fetchState.isRunning && state.resetStatus != ResetStatus.RUNNING,
                resetStatus = state.resetStatus,
                onFetchNew = onFetchNew,
                onForceRefreshClick = { confirmForce = true },
                onResetClick = { confirmReset = true },
            )
        }

        item(key = "history") {
            HistoryCard(
                history = state.history,
                modifier = Modifier.testTag(DataTestTags.History),
            )
        }

        item(key = "info") {
            DataInfoCard(
                overviews = state.overviews,
                totalBytes = state.totalBytes,
                loadFailed = state.loadFailed,
                onReload = onReloadInfo,
                modifier = Modifier.testTag(DataTestTags.Overview),
            )
        }

        item(key = "about") {
            AboutCard(modifier = Modifier.testTag(DataTestTags.About))
        }
    }
}

// ---------------------------------------------------------------------------
// Fetch status
// ---------------------------------------------------------------------------

@Composable
private fun FetchStatusCard(
    state: FetchState,
    onCancelFetch: () -> Unit,
    onFetchNew: () -> Unit,
    onForceRefresh: () -> Unit,
) {
    SectionCard(modifier = Modifier.testTag(DataTestTags.FetchStatus)) {
        when (state) {
            FetchState.Idle -> StatusHeader(
                icon = Icons.Filled.Refresh,
                title = stringResource(R.string.data_fetch_idle_title),
                body = stringResource(R.string.data_fetch_idle_body),
            )

            is FetchState.Running -> RunningStatus(state, onCancelFetch)

            is FetchState.Done -> {
                StatusHeader(
                    icon = Icons.Filled.CheckCircle,
                    title = stringResource(R.string.data_fetch_done_title),
                    body = stringResource(
                        R.string.data_fetch_counts,
                        state.summary.saved,
                        state.summary.skipped,
                        state.summary.failed,
                    ),
                )
                if (state.summary.seasons.isNotEmpty()) {
                    Text(
                        text = stringResource(
                            R.string.data_fetch_seasons,
                            state.summary.seasons.joinToString(", "),
                        ),
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            is FetchState.Error -> {
                StatusHeader(
                    icon = Icons.Filled.Warning,
                    title = stringResource(R.string.data_fetch_error_title),
                    body = stringResource(R.string.data_fetch_error_body),
                )
                Text(
                    text = state.message,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 4,
                    overflow = TextOverflow.Ellipsis,
                )
                TextButton(
                    onClick = if (state.forceRefresh) onForceRefresh else onFetchNew,
                    modifier = Modifier.testTag(DataTestTags.FetchRetry),
                ) {
                    Text(stringResource(R.string.data_fetch_retry))
                }
            }
        }
    }
}

@Composable
private fun RunningStatus(
    state: FetchState.Running,
    onCancelFetch: () -> Unit,
) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        CircularProgressIndicator(
            modifier = Modifier.size(20.dp),
            strokeWidth = 2.dp,
        )
        Text(
            text = stringResource(R.string.data_fetch_running_title),
            style = MaterialTheme.typography.titleMedium,
        )
    }

    Text(
        text = runningStageLabel(state),
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.primary,
        maxLines = 2,
        overflow = TextOverflow.Ellipsis,
    )

    if (state.total > 0) {
        LinearProgressIndicator(
            progress = {
                (state.position.toFloat() / state.total.toFloat()).coerceIn(0f, 1f)
            },
            modifier = Modifier
                .fillMaxWidth()
                .height(8.dp)
                .clip(RoundedCornerShape(50))
                .testTag(DataTestTags.FetchProgress),
        )
        Text(
            text = stringResource(
                R.string.data_fetch_progress,
                state.position,
                state.total,
            ),
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    } else {
        LinearProgressIndicator(
            modifier = Modifier
                .fillMaxWidth()
                .height(8.dp)
                .clip(RoundedCornerShape(50)),
        )
    }

    Text(
        text = stringResource(
            R.string.data_fetch_counts,
            state.saved,
            state.skipped,
            state.failed,
        ),
        style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )

    OutlinedButton(
        onClick = onCancelFetch,
        modifier = Modifier.testTag(DataTestTags.FetchCancel),
    ) {
        Text(stringResource(R.string.data_fetch_cancel))
    }
}

@Composable
private fun runningStageLabel(state: FetchState.Running): String {
    val name = state.currentMatchName.orEmpty()
    return when (state.stage) {
        FetchStage.LISTING -> stringResource(R.string.data_fetch_stage_list)
        FetchStage.FETCHING -> stringResource(R.string.data_fetch_stage_fetching, name)
        FetchStage.SAVED -> stringResource(R.string.data_fetch_stage_saved, name)
        FetchStage.SKIPPED -> stringResource(R.string.data_fetch_stage_skipped, name)
        FetchStage.FAILED -> stringResource(R.string.data_fetch_stage_failed, name)
    }
}

// ---------------------------------------------------------------------------
// Actions
// ---------------------------------------------------------------------------

@Composable
private fun ActionsCard(
    enabled: Boolean,
    resetStatus: ResetStatus,
    onFetchNew: () -> Unit,
    onForceRefreshClick: () -> Unit,
    onResetClick: () -> Unit,
) {
    SectionCard {
        Text(
            text = stringResource(R.string.data_actions_title),
            style = MaterialTheme.typography.titleMedium,
        )

        FilledTonalButton(
            onClick = onFetchNew,
            enabled = enabled,
            modifier = Modifier
                .fillMaxWidth()
                .testTag(DataTestTags.FetchNew),
        ) {
            Icon(
                imageVector = Icons.Filled.Refresh,
                contentDescription = null,
                modifier = Modifier.size(18.dp),
            )
            Spacer(Modifier.width(8.dp))
            Text(stringResource(R.string.data_fetch_new))
        }

        OutlinedButton(
            onClick = onForceRefreshClick,
            enabled = enabled,
            modifier = Modifier
                .fillMaxWidth()
                .testTag(DataTestTags.ForceRefresh),
        ) {
            Text(stringResource(R.string.data_fetch_force))
        }
        Text(
            text = stringResource(R.string.data_fetch_force_hint),
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        HorizontalDivider(
            color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f),
        )

        TextButton(
            onClick = onResetClick,
            enabled = enabled,
            colors = ButtonDefaults.textButtonColors(
                contentColor = MaterialTheme.colorScheme.error,
            ),
            modifier = Modifier
                .fillMaxWidth()
                .testTag(DataTestTags.Reset),
        ) {
            Icon(
                imageVector = Icons.Filled.Delete,
                contentDescription = null,
                modifier = Modifier.size(18.dp),
            )
            Spacer(Modifier.width(8.dp))
            Text(stringResource(R.string.data_reset))
        }
        Text(
            text = stringResource(R.string.data_reset_hint),
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        when (resetStatus) {
            ResetStatus.IDLE -> Unit

            ResetStatus.RUNNING -> Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                CircularProgressIndicator(
                    modifier = Modifier.size(16.dp),
                    strokeWidth = 2.dp,
                )
                Text(
                    text = stringResource(R.string.data_reset_running),
                    style = MaterialTheme.typography.bodySmall,
                )
            }

            ResetStatus.DONE -> Text(
                text = stringResource(R.string.data_reset_done),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.secondary,
            )

            ResetStatus.ERROR -> Text(
                text = stringResource(R.string.data_reset_error),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.error,
            )
        }
    }
}

// ---------------------------------------------------------------------------
// History
// ---------------------------------------------------------------------------

@Composable
private fun HistoryCard(
    history: FetchSummary?,
    modifier: Modifier = Modifier,
) {
    SectionCard(modifier = modifier) {
        SectionTitle(
            icon = Icons.Filled.DateRange,
            title = stringResource(R.string.data_history_title),
        )

        if (history == null) {
            Text(
                text = stringResource(R.string.data_history_empty),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            return@SectionCard
        }

        Text(
            text = formatDateTime(history.fetchedAtEpochMs),
            style = MaterialTheme.typography.titleMedium,
        )
        Text(
            text = stringResource(
                R.string.data_history_summary,
                history.saved,
                history.skipped,
                history.failed,
            ),
            style = MaterialTheme.typography.bodyMedium,
        )
        Text(
            text = stringResource(
                R.string.data_history_events,
                history.validEvents,
                history.notMotm,
            ),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        if (history.forced) {
            Text(
                text = stringResource(R.string.data_history_forced),
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.primary,
            )
        }
        if (history.seasons.isNotEmpty()) {
            Text(
                text = stringResource(
                    R.string.data_history_seasons,
                    history.seasons.joinToString(", "),
                ),
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }

        if (history.failedMatches.isNotEmpty()) {
            HorizontalDivider(
                color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f),
            )
            Text(
                text = stringResource(R.string.data_history_failed_title),
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.error,
            )
            history.failedMatches.take(MAX_VISIBLE_FAILURES).forEach { failed ->
                FailedMatchRow(failed)
            }
            if (history.failedMatches.size > MAX_VISIBLE_FAILURES) {
                Text(
                    text = stringResource(
                        R.string.data_history_failed_more,
                        history.failedMatches.size - MAX_VISIBLE_FAILURES,
                    ),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun FailedMatchRow(failed: FailedMatch) {
    Column(verticalArrangement = Arrangement.spacedBy(1.dp)) {
        Text(
            text = failed.name,
            style = MaterialTheme.typography.bodySmall,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        Text(
            text = failed.configId,
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

// ---------------------------------------------------------------------------
// Local data and about
// ---------------------------------------------------------------------------

@Composable
private fun DataInfoCard(
    overviews: List<SeasonOverview>,
    totalBytes: Long,
    loadFailed: Boolean,
    onReload: () -> Unit,
    modifier: Modifier = Modifier,
) {
    SectionCard(modifier = modifier) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = stringResource(R.string.data_info_title),
                style = MaterialTheme.typography.titleMedium,
                modifier = Modifier.weight(1f),
            )
            if (loadFailed) {
                TextButton(onClick = onReload) {
                    Text(stringResource(R.string.data_info_retry))
                }
            }
        }

        if (loadFailed) {
            Text(
                text = stringResource(R.string.data_info_error),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.error,
            )
            return@SectionCard
        }

        if (overviews.isEmpty()) {
            Text(
                text = stringResource(R.string.data_info_empty),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            return@SectionCard
        }

        val totalMatches = overviews.sumOf { it.matchCount }
        overviews.forEachIndexed { index, overview ->
            if (index > 0) {
                HorizontalDivider(
                    color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f),
                )
            }
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(2.dp),
                ) {
                    Text(
                        text = seasonLabel(overview.season),
                        style = MaterialTheme.typography.titleSmall,
                    )
                    Text(
                        text = overviewDateRange(overview),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                Column(horizontalAlignment = Alignment.End) {
                    Text(
                        text = stringResource(
                            R.string.data_info_matches,
                            overview.matchCount,
                        ),
                        style = MaterialTheme.typography.labelLarge,
                    )
                    Text(
                        text = formatBytes(overview.bytes),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }

        HorizontalDivider(
            color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f),
        )
        Text(
            text = stringResource(
                R.string.data_info_total,
                totalMatches,
                formatBytes(totalBytes),
            ),
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun overviewDateRange(overview: SeasonOverview): String {
    val first = MatchDates.format(overview.firstDateIso)
    val last = MatchDates.format(overview.lastDateIso)
    if (first == null && last == null) return "—"
    return stringResource(
        R.string.data_info_dates,
        first ?: "—",
        last ?: first ?: "—",
    )
}

@Composable
private fun AboutCard(modifier: Modifier = Modifier) {
    SectionCard(modifier = modifier) {
        SectionTitle(
            icon = Icons.Filled.Info,
            title = stringResource(R.string.data_about_title),
        )
        Text(
            text = stringResource(R.string.data_about_source),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Text(
            text = stringResource(
                R.string.data_about_version,
                BuildConfig.VERSION_NAME,
            ),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Text(
            text = stringResource(R.string.data_about_note),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

// ---------------------------------------------------------------------------
// Shared pieces
// ---------------------------------------------------------------------------

@Composable
private fun SectionCard(
    modifier: Modifier = Modifier,
    content: @Composable ColumnScope.() -> Unit,
) {
    Card(
        modifier = modifier.fillMaxWidth(),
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
            verticalArrangement = Arrangement.spacedBy(10.dp),
            content = content,
        )
    }
}

@Composable
private fun StatusHeader(
    icon: ImageVector,
    title: String,
    body: String,
) {
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Surface(
            modifier = Modifier.size(40.dp),
            shape = RoundedCornerShape(14.dp),
            color = MaterialTheme.colorScheme.primaryContainer,
            contentColor = MaterialTheme.colorScheme.onPrimaryContainer,
        ) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Icon(
                    imageVector = icon,
                    contentDescription = null,
                    modifier = Modifier.size(22.dp),
                )
            }
        }
        Column(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(3.dp),
        ) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleMedium,
            )
            Text(
                text = body,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun SectionTitle(
    icon: ImageVector,
    title: String,
) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Icon(
            imageVector = icon,
            contentDescription = null,
            modifier = Modifier.size(18.dp),
            tint = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Text(
            text = title,
            style = MaterialTheme.typography.titleMedium,
        )
    }
}

@Composable
private fun ConfirmDialog(
    tag: String,
    icon: ImageVector,
    title: String,
    body: String,
    confirmLabel: String,
    onConfirm: () -> Unit,
    onDismiss: () -> Unit,
    destructive: Boolean = false,
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        modifier = Modifier.testTag(tag),
        icon = {
            Icon(
                imageVector = icon,
                contentDescription = null,
            )
        },
        title = { Text(title) },
        text = { Text(body) },
        confirmButton = {
            TextButton(
                onClick = onConfirm,
                modifier = Modifier.testTag(DataTestTags.ConfirmAction),
                colors = if (destructive) {
                    ButtonDefaults.textButtonColors(
                        contentColor = MaterialTheme.colorScheme.error,
                    )
                } else {
                    ButtonDefaults.textButtonColors()
                },
            ) {
                Text(confirmLabel, fontWeight = FontWeight.SemiBold)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.data_confirm_cancel))
            }
        },
    )
}

private const val MAX_VISIBLE_FAILURES = 20

// ---------------------------------------------------------------------------
// Preview
// ---------------------------------------------------------------------------

@Preview(showBackground = true, backgroundColor = 0xFFFFFBFF)
@Composable
private fun DataScreenPreview() {
    val now = Instant.parse("2026-12-09T08:30:00Z").toEpochMilli()
    MVPPredictorTheme {
        DataScreen(
            state = DataUiState(
                isLoading = false,
                overviews = listOf(
                    SeasonOverview(
                        season = "2026-2027",
                        matchCount = 138,
                        firstDateIso = "2026-08-15T14:00:00Z",
                        lastDateIso = "2026-12-06T16:30:00Z",
                        bytes = 118_000,
                    ),
                    SeasonOverview(
                        season = "2025-2026",
                        matchCount = 380,
                        firstDateIso = "2025-08-16T13:25:17Z",
                        lastDateIso = "2026-05-24T15:00:00Z",
                        bytes = 323_000,
                    ),
                ),
                totalBytes = 441_000,
                history = FetchSummary(
                    fetchedAtEpochMs = now,
                    totalEvents = 501,
                    validEvents = 496,
                    notMotm = 5,
                    saved = 3,
                    skipped = 493,
                    failed = 0,
                    seasons = listOf("2026-2027"),
                ),
            ),
            onFetchNew = {},
            onForceRefresh = {},
            onCancelFetch = {},
            onReset = {},
            onReloadInfo = {},
        )
    }
}

@Preview(showBackground = true, backgroundColor = 0xFFFFFBFF)
@Composable
private fun DataScreenRunningPreview() {
    MVPPredictorTheme {
        DataScreen(
            state = DataUiState(
                isLoading = false,
                fetchState = FetchState.Running(
                    stage = FetchStage.FETCHING,
                    position = 42,
                    total = 138,
                    saved = 12,
                    skipped = 29,
                    failed = 1,
                    currentMatchName = "MOTM: Arsenal vs Chelsea 2026-12-05 15:00:00",
                ),
            ),
            onFetchNew = {},
            onForceRefresh = {},
            onCancelFetch = {},
            onReset = {},
            onReloadInfo = {},
        )
    }
}
