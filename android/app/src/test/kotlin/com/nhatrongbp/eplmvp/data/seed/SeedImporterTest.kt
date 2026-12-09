package com.nhatrongbp.eplmvp.data.seed

import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.runTest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Before
import org.junit.Test
import java.io.File
import java.io.InputStream
import java.nio.file.Files

@OptIn(ExperimentalCoroutinesApi::class)
class SeedImporterTest {
    private lateinit var tempDir: File

    @Before
    fun setUp() {
        tempDir = Files.createTempDirectory("seed-importer").toFile()
    }

    @After
    fun tearDown() {
        tempDir.deleteRecursively()
    }

    @Test
    fun `imports missing seeds and keeps existing seasons`() = runTest {
        File(tempDir, "2025-2026.json").writeText("existing season")
        val importer = importer(
            mapOf(
                "2025-2026.json" to "bundled old season",
                "2026-2027.json" to "bundled new season",
            ),
        )

        val imported = importer.importMissingSeeds()

        assertEquals(listOf("2026-2027"), imported)
        assertEquals("existing season", File(tempDir, "2025-2026.json").readText())
        assertEquals("bundled new season", File(tempDir, "2026-2027.json").readText())
        assertFalse(tempDir.listFiles().orEmpty().any { it.name.endsWith(".tmp") })
    }

    @Test
    fun `creates the match directory on first launch`() = runTest {
        val importer = importer(mapOf("2025-2026.json" to "seed"))

        assertEquals(listOf("2025-2026"), importer.importMissingSeeds())
        assertEquals("seed", File(tempDir, "2025-2026.json").readText())
    }

    @Test
    fun `overwrite mode replaces existing seasons`() = runTest {
        File(tempDir, "2025-2026.json").writeText("user data")
        val importer = importer(mapOf("2025-2026.json" to "fresh seed"))

        val imported = importer.importSeeds(overwrite = true)

        assertEquals(listOf("2025-2026"), imported)
        assertEquals("fresh seed", File(tempDir, "2025-2026.json").readText())
    }

    @Test
    fun `unsafe names are ignored`() = runTest {
        val importer = importer(
            mapOf(
                "../escape.json" to "bad",
                "2025-2026.json" to "good",
            ),
        )

        assertEquals(listOf("2025-2026"), importer.importMissingSeeds())
        assertFalse(File(tempDir.parentFile, "escape.json").exists())
    }

    private fun TestScope.importer(seeds: Map<String, String>) = SeedImporter(
        seedSource = FakeSeedSource(seeds),
        matchDir = tempDir,
        ioDispatcher = UnconfinedTestDispatcher(testScheduler),
    )

    private class FakeSeedSource(
        private val seeds: Map<String, String>,
    ) : SeedSource {
        override fun listSeedNames(): List<String> = seeds.keys.sorted()

        override fun openSeed(name: String): InputStream =
            seeds.getValue(name).toByteArray(Charsets.UTF_8).inputStream()
    }
}
