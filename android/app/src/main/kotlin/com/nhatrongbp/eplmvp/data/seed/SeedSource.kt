package com.nhatrongbp.eplmvp.data.seed

import java.io.InputStream

/** Abstraction over packaged seed files so the importer is unit-testable. */
interface SeedSource {
    fun listSeedNames(): List<String>
    fun openSeed(name: String): InputStream
}
