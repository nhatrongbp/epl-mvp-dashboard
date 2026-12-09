package com.nhatrongbp.eplmvp.data.store

import java.io.File
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.StandardCopyOption

/**
 * Replaces [targetFile] with [tmpFile] in one step when the filesystem supports
 * atomic moves, so a killed process never leaves a half-written season file.
 */
internal fun replaceFile(tmpFile: File, targetFile: File) {
    val tmp = tmpFile.toPath()
    val target = targetFile.toPath()
    try {
        Files.move(
            tmp,
            target,
            StandardCopyOption.REPLACE_EXISTING,
            StandardCopyOption.ATOMIC_MOVE,
        )
    } catch (_: AtomicMoveNotSupportedException) {
        Files.move(tmp, target, StandardCopyOption.REPLACE_EXISTING)
    } catch (_: UnsupportedOperationException) {
        Files.move(tmp, target, StandardCopyOption.REPLACE_EXISTING)
    }
}
