package com.nhatrongbp.eplmvp.ui.components

import android.content.Context
import android.graphics.BitmapFactory
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.IOException

/** Loads team PNGs from `assets/logos/` and caches decoded bitmaps in memory. */
object TeamLogoLoader {
    private val cache = mutableMapOf<String, ImageBitmap>()

    fun peek(teamCode: String): ImageBitmap? =
        synchronized(cache) { cache[teamCode] }

    suspend fun load(context: Context, teamCode: String): ImageBitmap? =
        withContext(Dispatchers.IO) {
            synchronized(cache) { cache[teamCode] }?.let { return@withContext it }

            val bitmap = decode(context, teamCode)
            if (bitmap != null) {
                synchronized(cache) { cache[teamCode] = bitmap }
            }
            bitmap
        }

    private fun decode(context: Context, teamCode: String): ImageBitmap? {
        val assets = context.assets
        val stream = try {
            assets.open("logos/$teamCode.png")
        } catch (_: IOException) {
            try {
                assets.open("logos/NONE.png")
            } catch (_: IOException) {
                return null
            }
        }

        return stream.use { input ->
            BitmapFactory.decodeStream(input)?.asImageBitmap()
        }
    }
}

@Composable
fun TeamLogo(
    teamCode: String,
    contentDescription: String?,
    modifier: Modifier = Modifier,
) {
    val appContext = LocalContext.current.applicationContext
    var image by remember(teamCode) {
        mutableStateOf(TeamLogoLoader.peek(teamCode))
    }

    LaunchedEffect(teamCode) {
        if (image == null) {
            image = TeamLogoLoader.load(appContext, teamCode)
        }
    }

    val loaded = image
    if (loaded != null) {
        Image(
            bitmap = loaded,
            contentDescription = contentDescription,
            modifier = modifier,
            contentScale = ContentScale.Fit,
        )
    } else {
        Box(
            modifier = modifier.background(
                color = MaterialTheme.colorScheme.surfaceVariant,
                shape = CircleShape,
            ),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = teamCode.take(3),
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}
