package com.nhatrongbp.eplmvp.ui.data

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.nhatrongbp.eplmvp.data.fetch.FetchManager
import com.nhatrongbp.eplmvp.data.fetch.FetchState
import com.nhatrongbp.eplmvp.data.fetch.FetchSummary
import com.nhatrongbp.eplmvp.data.prefs.FetchHistoryStore
import com.nhatrongbp.eplmvp.data.repo.MatchRepository
import com.nhatrongbp.eplmvp.data.repo.SeasonOverview
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

enum class ResetStatus {
    IDLE,
    RUNNING,
    DONE,
    ERROR,
}

data class DataUiState(
    val isLoading: Boolean = true,
    val loadFailed: Boolean = false,
    val overviews: List<SeasonOverview> = emptyList(),
    val totalBytes: Long = 0L,
    val fetchState: FetchState = FetchState.Idle,
    val history: FetchSummary? = null,
    val resetStatus: ResetStatus = ResetStatus.IDLE,
)

/**
 * Drives the Data tab. It follows the application-scoped [FetchManager] so
 * progress is visible from any screen and survives rotation, and reloads the
 * local file summary whenever a fetch or reset changes the season files.
 */
class DataViewModel(
    private val repository: MatchRepository,
    private val fetchManager: FetchManager,
    private val historyStore: FetchHistoryStore,
) : ViewModel() {
    private val _uiState = MutableStateFlow(DataUiState())
    val uiState: StateFlow<DataUiState> = _uiState.asStateFlow()

    private var overviewJob: Job? = null

    init {
        refreshOverview()

        viewModelScope.launch {
            fetchManager.state.collect { fetchState ->
                _uiState.update { it.copy(fetchState = fetchState) }
                if (fetchState is FetchState.Done) {
                    refreshOverview()
                }
            }
        }

        viewModelScope.launch {
            historyStore.fetchHistory.collect { history ->
                _uiState.update { it.copy(history = history) }
            }
        }

        viewModelScope.launch {
            repository.dataVersion.drop(1).collect {
                refreshOverview()
            }
        }
    }

    fun startFetch(forceRefresh: Boolean) {
        if (_uiState.value.resetStatus == ResetStatus.RUNNING) return
        _uiState.update { it.copy(resetStatus = ResetStatus.IDLE) }
        fetchManager.start(forceRefresh)
    }

    fun cancelFetch() {
        fetchManager.cancel()
    }

    fun resetToSeed() {
        val state = _uiState.value
        if (state.fetchState.isRunning || state.resetStatus == ResetStatus.RUNNING) return

        _uiState.update { it.copy(resetStatus = ResetStatus.RUNNING) }
        viewModelScope.launch {
            try {
                repository.resetToSeed()
                historyStore.clearFetchHistory()
                fetchManager.clearCompletedState()
                _uiState.update { it.copy(resetStatus = ResetStatus.DONE) }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                _uiState.update { it.copy(resetStatus = ResetStatus.ERROR) }
            }
        }
    }

    fun reloadOverview() {
        refreshOverview()
    }

    private fun refreshOverview() {
        overviewJob?.cancel()
        overviewJob = viewModelScope.launch {
            try {
                val overviews = repository.seasonOverviews()
                _uiState.update {
                    it.copy(
                        isLoading = false,
                        loadFailed = false,
                        overviews = overviews,
                        totalBytes = overviews.sumOf { overview -> overview.bytes },
                    )
                }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                _uiState.update {
                    it.copy(isLoading = false, loadFailed = true)
                }
            }
        }
    }

    companion object {
        fun factory(
            repository: MatchRepository,
            fetchManager: FetchManager,
            historyStore: FetchHistoryStore,
        ): ViewModelProvider.Factory = viewModelFactory {
            initializer {
                DataViewModel(
                    repository = repository,
                    fetchManager = fetchManager,
                    historyStore = historyStore,
                )
            }
        }
    }
}
