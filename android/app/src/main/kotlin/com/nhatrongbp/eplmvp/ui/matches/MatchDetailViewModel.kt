package com.nhatrongbp.eplmvp.ui.matches

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.nhatrongbp.eplmvp.data.repo.MatchRepository
import com.nhatrongbp.eplmvp.domain.Match
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class MatchDetailUiState(
    val isLoading: Boolean = true,
    val loadFailed: Boolean = false,
    val match: Match? = null,
)

/**
 * Loads one saved match by season and config id. Season data comes from the
 * repository cache, so opening a card does not touch the file again unless the
 * user retries.
 */
class MatchDetailViewModel(
    private val repository: MatchRepository,
    private val season: String,
    private val configId: String,
) : ViewModel() {
    private val _uiState = MutableStateFlow(MatchDetailUiState())
    val uiState: StateFlow<MatchDetailUiState> = _uiState.asStateFlow()

    private var loadJob: Job? = null

    init {
        load()
    }

    fun retry() {
        load(forceReload = true)
    }

    private fun load(forceReload: Boolean = false) {
        loadJob?.cancel()
        _uiState.update {
            it.copy(
                isLoading = true,
                loadFailed = false,
                match = if (forceReload) null else it.match,
            )
        }
        loadJob = viewModelScope.launch {
            try {
                val match = repository
                    .seasonData(season, forceReload = forceReload)
                    .matches
                    .firstOrNull { it.configId == configId }
                _uiState.update {
                    it.copy(
                        isLoading = false,
                        loadFailed = false,
                        match = match,
                    )
                }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                _uiState.update {
                    it.copy(
                        isLoading = false,
                        loadFailed = true,
                    )
                }
            }
        }
    }

    companion object {
        fun factory(
            repository: MatchRepository,
            season: String,
            configId: String,
        ): ViewModelProvider.Factory = viewModelFactory {
            initializer { MatchDetailViewModel(repository, season, configId) }
        }
    }
}
