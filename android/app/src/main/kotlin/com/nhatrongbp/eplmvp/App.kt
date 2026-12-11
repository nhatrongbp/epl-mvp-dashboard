package com.nhatrongbp.eplmvp

import android.app.Application
import android.util.Log
import coil3.ImageLoader
import coil3.PlatformContext
import coil3.SingletonImageLoader
import coil3.disk.DiskCache
import coil3.request.crossfade
import com.nhatrongbp.eplmvp.di.AppContainer
import kotlinx.coroutines.launch
import okio.Path.Companion.toPath

class MvpPredictorApp : Application(), SingletonImageLoader.Factory {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)

        // Copy bundled seed seasons the first time the app runs. Repository
        // reads await the same single-flight import before touching data.
        container.applicationScope.launch {
            runCatching { container.matchRepository.ensureSeeded() }
                .onFailure { Log.e(TAG, "Seed import failed", it) }
        }
    }

    /**
     * Player photos are a best-effort enhancement: Coil's disk cache keeps
     * viewed photos available offline, and the UI falls back to a team logo
     * when a photo is missing.
     */
    override fun newImageLoader(context: PlatformContext): ImageLoader =
        ImageLoader.Builder(context)
            .diskCache {
                DiskCache.Builder()
                    .directory(cacheDir.resolve("image_cache").absolutePath.toPath())
                    .maxSizeBytes(64L * 1024 * 1024)
                    .build()
            }
            .crossfade(true)
            .build()

    private companion object {
        const val TAG = "MvpPredictorApp"
    }
}
