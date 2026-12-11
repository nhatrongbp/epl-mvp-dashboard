package com.nhatrongbp.eplmvp.data.registry

import android.content.res.AssetManager
import android.util.Log
import com.nhatrongbp.eplmvp.domain.PlayerRegistry
import com.nhatrongbp.eplmvp.domain.PlayerRegistryFile
import com.nhatrongbp.eplmvp.domain.PlayerRegistryProvider
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json

/**
 * Loads the bundled `player_registry.json` once. A missing or malformed asset
 * is logged and treated as an empty registry so the app still opens; only name
 * merging and legacy-row photos are lost in that case.
 */
class AssetPlayerRegistryProvider(
    private val assets: AssetManager,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    private val assetName: String = ASSET_NAME,
) : PlayerRegistryProvider {
    private val mutex = Mutex()

    @Volatile
    private var cached: PlayerRegistry? = null

    override suspend fun get(): PlayerRegistry {
        cached?.let { return it }
        return mutex.withLock {
            cached ?: load().also { cached = it }
        }
    }

    private suspend fun load(): PlayerRegistry = withContext(ioDispatcher) {
        try {
            val text = assets.open(assetName)
                .bufferedReader(Charsets.UTF_8)
                .use { it.readText() }
            val file = json.decodeFromString<PlayerRegistryFile>(text)
            PlayerRegistry.from(file.players)
        } catch (e: Exception) {
            Log.e(TAG, "Could not load $assetName; player names will not be merged", e)
            PlayerRegistry.EMPTY
        }
    }

    private companion object {
        const val TAG = "PlayerRegistry"
        const val ASSET_NAME = "player_registry.json"
        val json = Json { ignoreUnknownKeys = true }
    }
}
