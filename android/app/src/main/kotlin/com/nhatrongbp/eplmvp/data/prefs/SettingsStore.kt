package com.nhatrongbp.eplmvp.data.prefs

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.emptyPreferences
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.nhatrongbp.eplmvp.data.fetch.FetchSummary
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.map
import kotlinx.serialization.json.Json

private val Context.settingsDataStore by preferencesDataStore(name = "settings")

/** DataStore-backed last-fetch history; the only preference M4 needs. */
class SettingsStore(
    private val dataStore: DataStore<Preferences>,
    private val json: Json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
    },
) : FetchHistoryStore {

    constructor(context: Context) : this(context.settingsDataStore)

    override val fetchHistory: Flow<FetchSummary?> = dataStore.data
        .catch { emit(emptyPreferences()) }
        .map { preferences ->
            preferences[LAST_FETCH_SUMMARY]?.let { raw ->
                runCatching {
                    json.decodeFromString<FetchSummary>(raw)
                }.getOrNull()
            }
        }

    override suspend fun recordFetch(summary: FetchSummary) {
        val encoded = json.encodeToString(FetchSummary.serializer(), summary)
        dataStore.edit { preferences ->
            preferences[LAST_FETCH_SUMMARY] = encoded
        }
    }

    override suspend fun clearFetchHistory() {
        dataStore.edit { preferences ->
            preferences.remove(LAST_FETCH_SUMMARY)
        }
    }

    private companion object {
        val LAST_FETCH_SUMMARY = stringPreferencesKey("last_fetch_summary")
    }
}
