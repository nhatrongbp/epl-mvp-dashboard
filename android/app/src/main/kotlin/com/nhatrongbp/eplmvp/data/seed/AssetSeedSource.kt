package com.nhatrongbp.eplmvp.data.seed

import android.content.res.AssetManager
import java.io.InputStream

/** Reads seed NDJSON files from the APK's `assets/seed/` directory. */
class AssetSeedSource(
    private val assets: AssetManager,
    private val directory: String = "seed",
) : SeedSource {
    override fun listSeedNames(): List<String> =
        assets.list(directory)
            ?.filter { it.endsWith(".json", ignoreCase = true) }
            ?.sorted()
            .orEmpty()

    override fun openSeed(name: String): InputStream = assets.open("$directory/$name")
}
