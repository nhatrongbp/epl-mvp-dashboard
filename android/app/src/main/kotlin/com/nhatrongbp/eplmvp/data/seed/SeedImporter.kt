package com.nhatrongbp.eplmvp.data.seed

import com.nhatrongbp.eplmvp.data.store.replaceFile
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File

/**
 * Imports season seed files bundled in the APK.
 *
 * First launch copies every missing season; app updates only fill in seasons
 * that do not exist locally, so data fetched by the user is never overwritten.
 * The optional `overwrite` mode is reserved for the future reset action.
 */
class SeedImporter(
    private val seedSource: SeedSource,
    private val matchDir: File,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    private val mutex: Mutex = Mutex(),
) {
    suspend fun importMissingSeeds(): List<String> = importSeeds(overwrite = false)

    suspend fun importSeeds(overwrite: Boolean = false): List<String> =
        withContext(ioDispatcher) {
            mutex.withLock {
                matchDir.mkdirs()
                val imported = mutableListOf<String>()

                for (name in seedSource.listSeedNames()) {
                    if (!isSafeSeedName(name)) continue

                    val target = File(matchDir, name)
                    if (!overwrite && target.exists()) continue

                    val tmp = File(matchDir, "$name.tmp")
                    try {
                        seedSource.openSeed(name).use { input ->
                            tmp.outputStream().use { output -> input.copyTo(output) }
                        }
                        replaceFile(tmp, target)
                        imported += name.removeSuffix(".json")
                    } finally {
                        if (tmp.exists()) tmp.delete()
                    }
                }

                imported
            }
        }

    private fun isSafeSeedName(name: String): Boolean =
        name.endsWith(".json") && File(name).name == name
}
