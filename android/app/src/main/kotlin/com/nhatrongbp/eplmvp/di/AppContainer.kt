package com.nhatrongbp.eplmvp.di

import android.content.Context
import com.nhatrongbp.eplmvp.data.api.MonterosaApi
import com.nhatrongbp.eplmvp.data.fetch.FetchManager
import com.nhatrongbp.eplmvp.data.prefs.SettingsStore
import com.nhatrongbp.eplmvp.data.registry.AssetPlayerRegistryProvider
import com.nhatrongbp.eplmvp.data.repo.MatchRepository
import com.nhatrongbp.eplmvp.data.seed.AssetSeedSource
import com.nhatrongbp.eplmvp.data.seed.SeedImporter
import com.nhatrongbp.eplmvp.data.store.MatchFileStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.sync.Mutex
import java.io.File

/**
 * Manual dependency container for the app.
 *
 * The store and seed importer share one mutex so a startup seed import cannot
 * race a fetch write against the same season files. The fetch manager is
 * application-scoped so progress and already-written matches survive rotation
 * and tab changes.
 */
class AppContainer(context: Context) {
    val appContext: Context = context.applicationContext

    val applicationScope: CoroutineScope =
        CoroutineScope(SupervisorJob() + Dispatchers.Default)

    private val storageMutex = Mutex()
    private val matchDir = File(appContext.filesDir, "matches")

    val matchFileStore = MatchFileStore(
        matchDir = matchDir,
        mutex = storageMutex,
    )

    val seedImporter = SeedImporter(
        seedSource = AssetSeedSource(appContext.assets),
        matchDir = matchDir,
        mutex = storageMutex,
    )

    val playerRegistryProvider = AssetPlayerRegistryProvider(appContext.assets)

    val matchRepository = MatchRepository(
        store = matchFileStore,
        seedImporter = seedImporter,
        playerRegistryProvider = playerRegistryProvider,
    )

    val settingsStore = SettingsStore(appContext)

    val monterosaApi = MonterosaApi()

    val fetchManager = FetchManager(
        api = monterosaApi,
        repository = matchRepository,
        historyStore = settingsStore,
        scope = applicationScope,
    )
}
