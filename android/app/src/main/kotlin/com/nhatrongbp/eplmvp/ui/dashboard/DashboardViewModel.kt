package com.nhatrongbp.eplmvp.ui.dashboard

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.nhatrongbp.eplmvp.data.repo.MatchRepository
import com.nhatrongbp.eplmvp.data.repo.SeasonData
import com.nhatrongbp.eplmvp.domain.Match
import com.nhatrongbp.eplmvp.domain.MatchSelection
import com.nhatrongbp.eplmvp.domain.PlayerSortField
import com.nhatrongbp.eplmvp.domain.PlayerStat
import com.nhatrongbp.eplmvp.domain.PlayerStats
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/**
 * Shared Players/Matches state. The selected season and team live here so both
 * tabs stay in sync and survive rotation and tab changes.
 */
data class DashboardUiState(
    val isLoading: Boolean = true,
    val loadError: Boolean = false,
    val seasons: List<String> = emptyList(),
    val selectedSeason: String? = null,
    val teams: List<String> = emptyList(),
    val selectedTeam: String? = null,
    val players: List<PlayerStat> = emptyList(),
    val mvp: PlayerStat? = null,
    val matches: List<Match> = emptyList(),
    val sortField: PlayerSortField = PlayerSortField.MVP_COUNT,
    val ascending: Boolean = false,
    val compareMode: Boolean = false,
    val compareSelection: Set<String> = emptySet(),
)

class DashboardViewModel(
    private val repository: MatchRepository,
) : ViewModel() {
    private val _uiState = MutableStateFlow(DashboardUiState())
    val uiState: StateFlow<DashboardUiState> = _uiState.asStateFlow()

    private var seasonData: SeasonData? = null
    private var loadJob: Job? = null

    init {
        loadInitial()
        viewModelScope.launch {
            repository.dataVersion.drop(1).collect {
                reloadAfterDataChange()
            }
        }
    }

    fun selectSeason(season: String) {
        val state = _uiState.value
        if (season == state.selectedSeason && !state.loadError) return

        loadJob?.cancel()
        _uiState.update {
            it.copy(
                isLoading = true,
                loadError = false,
                selectedSeason = season,
                compareMode = false,
                compareSelection = emptySet(),
            )
        }
        loadJob = viewModelScope.launch {
            loadSeason(season, preferredTeam = state.selectedTeam)
        }
    }

    fun selectTeam(teamCode: String) {
        val data = seasonData ?: return
        if (teamCode !in _uiState.value.teams) return

        _uiState.update {
            it.copy(
                selectedTeam = teamCode,
                compareMode = false,
                compareSelection = emptySet(),
            )
        }
        applyTeam(data, teamCode)
    }

    fun setSortField(field: PlayerSortField) {
        if (field == _uiState.value.sortField) return
        _uiState.update { it.copy(sortField = field) }
        resortPlayers()
    }

    fun toggleSortDirection() {
        _uiState.update { it.copy(ascending = !it.ascending) }
        resortPlayers()
    }

    fun enterCompareMode() {
        _uiState.update {
            it.copy(compareMode = true, compareSelection = emptySet())
        }
    }

    fun exitCompareMode() {
        _uiState.update {
            it.copy(compareMode = false, compareSelection = emptySet())
        }
    }

    fun toggleCompare(playerKey: String) {
        _uiState.update { state ->
            if (!state.compareMode) return@update state

            when {
                playerKey in state.compareSelection -> state.copy(
                    compareSelection = state.compareSelection - playerKey,
                )

                state.compareSelection.size >= MAX_COMPARE_PLAYERS -> state
                else -> state.copy(
                    compareSelection = state.compareSelection + playerKey,
                )
            }
        }
    }

    fun retry() {
        loadJob?.cancel()
        val state = _uiState.value
        val season = state.selectedSeason
        if (season == null || state.seasons.isEmpty()) {
            loadInitial()
            return
        }

        _uiState.update { it.copy(isLoading = true, loadError = false) }
        loadJob = viewModelScope.launch {
            loadSeason(
                season = season,
                preferredTeam = state.selectedTeam,
                forceReload = true,
            )
        }
    }

    private fun loadInitial() {
        loadJob?.cancel()
        _uiState.update { it.copy(isLoading = true, loadError = false) }
        loadJob = viewModelScope.launch {
            try {
                val seasons = repository.seasons()
                if (seasons.isEmpty()) {
                    _uiState.update {
                        it.copy(
                            isLoading = false,
                            seasons = emptyList(),
                            selectedSeason = null,
                            teams = emptyList(),
                            selectedTeam = null,
                            players = emptyList(),
                            mvp = null,
                            matches = emptyList(),
                        )
                    }
                    return@launch
                }

                _uiState.update { it.copy(seasons = seasons) }
                loadSeason(seasons.first(), preferredTeam = null)
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                _uiState.update { it.copy(isLoading = false, loadError = true) }
            }
        }
    }

    /**
     * Reloads after a fetch or reset wrote season files elsewhere. Keeps the
     * current team when it still exists and falls back to the newest season if
     * the selected one disappeared (for example after a reset).
     */
    private suspend fun reloadAfterDataChange() {
        loadJob?.cancel()
        try {
            val seasons = repository.seasons()
            val state = _uiState.value
            if (seasons.isEmpty()) {
                _uiState.update {
                    it.copy(
                        isLoading = false,
                        loadError = false,
                        seasons = emptyList(),
                        selectedSeason = null,
                        teams = emptyList(),
                        selectedTeam = null,
                        players = emptyList(),
                        mvp = null,
                        matches = emptyList(),
                        compareMode = false,
                        compareSelection = emptySet(),
                    )
                }
                return
            }

            val season = state.selectedSeason?.takeIf { it in seasons } ?: seasons.first()
            _uiState.update {
                it.copy(
                    isLoading = true,
                    loadError = false,
                    seasons = seasons,
                    selectedSeason = season,
                    compareMode = false,
                    compareSelection = emptySet(),
                )
            }
            loadSeason(
                season = season,
                preferredTeam = state.selectedTeam,
                forceReload = true,
            )
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            _uiState.update { it.copy(isLoading = false, loadError = true) }
        }
    }

    private suspend fun loadSeason(
        season: String,
        preferredTeam: String?,
        forceReload: Boolean = false,
    ) {
        try {
            val data = repository.seasonData(season, forceReload)
            seasonData = data

            val team = preferredTeam?.takeIf { it in data.teams } ?: data.teams.firstOrNull()
            val state = _uiState.value
            val teamPlayers = playersForTeam(data, team)
            _uiState.update {
                it.copy(
                    isLoading = false,
                    loadError = false,
                    selectedSeason = season,
                    teams = data.teams,
                    selectedTeam = team,
                    players = PlayerStats.sort(teamPlayers, state.sortField, state.ascending),
                    mvp = PlayerStats.suggestedMvp(teamPlayers),
                    matches = team?.let { code -> MatchSelection.forTeam(data.matches, code) }
                        .orEmpty(),
                    compareMode = false,
                    compareSelection = emptySet(),
                )
            }
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            _uiState.update { it.copy(isLoading = false, loadError = true) }
        }
    }

    private fun applyTeam(data: SeasonData, teamCode: String) {
        val state = _uiState.value
        val teamPlayers = playersForTeam(data, teamCode)
        _uiState.update {
            it.copy(
                players = PlayerStats.sort(teamPlayers, state.sortField, state.ascending),
                mvp = PlayerStats.suggestedMvp(teamPlayers),
                matches = MatchSelection.forTeam(data.matches, teamCode),
            )
        }
    }

    private fun resortPlayers() {
        val data = seasonData ?: return
        val state = _uiState.value
        val teamPlayers = playersForTeam(data, state.selectedTeam)
        _uiState.update {
            it.copy(
                players = PlayerStats.sort(teamPlayers, state.sortField, state.ascending),
            )
        }
    }

    private fun playersForTeam(
        data: SeasonData,
        teamCode: String?,
    ): List<PlayerStat> =
        if (teamCode == null) emptyList() else data.players.filter { it.team == teamCode }

    companion object {
        const val MAX_COMPARE_PLAYERS = 3

        fun factory(repository: MatchRepository): ViewModelProvider.Factory =
            viewModelFactory {
                initializer { DashboardViewModel(repository) }
            }
    }
}
