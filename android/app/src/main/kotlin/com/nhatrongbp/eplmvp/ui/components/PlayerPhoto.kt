package com.nhatrongbp.eplmvp.ui.components

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.testTag
import coil3.compose.LocalPlatformContext
import coil3.compose.SubcomposeAsyncImage
import coil3.request.ImageRequest
import coil3.request.crossfade

object PlayerPhotoTestTags {
    const val Photo = "player_photo"
    const val Fallback = "player_photo_fallback"
}

/**
 * Player cutout with a graceful fallback. A null/blank URL never creates a
 * Coil request, which keeps offline starts and UI tests deterministic.
 */
@Composable
fun PlayerPhoto(
    imageUrl: String?,
    contentDescription: String?,
    modifier: Modifier = Modifier,
    fallback: @Composable () -> Unit = {},
) {
    val url = imageUrl?.trim().orEmpty()

    Box(
        modifier = modifier.testTag(PlayerPhotoTestTags.Photo),
        contentAlignment = Alignment.Center,
    ) {
        if (url.isEmpty()) {
            PhotoFallback(fallback = fallback)
        } else {
            val context = LocalPlatformContext.current
            SubcomposeAsyncImage(
                model = ImageRequest.Builder(context)
                    .data(url)
                    .crossfade(true)
                    .build(),
                contentDescription = contentDescription,
                contentScale = ContentScale.Fit,
                modifier = Modifier.fillMaxSize(),
                loading = { PhotoFallback(fallback = fallback) },
                error = { PhotoFallback(fallback = fallback) },
            )
        }
    }
}

@Composable
private fun PhotoFallback(fallback: @Composable () -> Unit) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .testTag(PlayerPhotoTestTags.Fallback),
        contentAlignment = Alignment.Center,
    ) {
        fallback()
    }
}
