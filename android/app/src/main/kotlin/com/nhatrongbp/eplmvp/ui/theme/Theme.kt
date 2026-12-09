package com.nhatrongbp.eplmvp.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val LightColors = lightColorScheme(
    primary = EplPurple,
    onPrimary = Color.White,
    primaryContainer = Color(0xFFF3D9FF),
    onPrimaryContainer = Color(0xFF2A0030),
    secondary = Color(0xFF006B4F),
    onSecondary = Color.White,
    secondaryContainer = Color(0xFFA5F2D0),
    onSecondaryContainer = Color(0xFF002117),
    tertiary = Color(0xFFB00045),
    onTertiary = Color.White,
    tertiaryContainer = Color(0xFFFFD9E2),
    onTertiaryContainer = Color(0xFF3F0017),
    background = LightBackground,
    onBackground = Color(0xFF1E1B1F),
    surface = LightBackground,
    onSurface = Color(0xFF1E1B1F),
    surfaceVariant = Color(0xFFE9DDEB),
    onSurfaceVariant = Color(0xFF4A454E),
    outline = Color(0xFF7C757E),
    outlineVariant = Color(0xFFD5C7D8),
)

private val DarkColors = darkColorScheme(
    primary = Color(0xFFE9B8FF),
    onPrimary = Color(0xFF4B005C),
    primaryContainer = Color(0xFF6A007F),
    onPrimaryContainer = Color(0xFFF7D9FF),
    secondary = Color(0xFF53E6B0),
    onSecondary = Color(0xFF003828),
    secondaryContainer = Color(0xFF00513C),
    onSecondaryContainer = Color(0xFF70FFC7),
    tertiary = Color(0xFFFFB1C8),
    onTertiary = Color(0xFF65002A),
    tertiaryContainer = Color(0xFF8E0040),
    onTertiaryContainer = Color(0xFFFFD9E2),
    background = DarkBackground,
    onBackground = Color(0xFFE8E0E8),
    surface = Color(0xFF150D19),
    onSurface = Color(0xFFE8E0E8),
    surfaceVariant = Color(0xFF2B2330),
    onSurfaceVariant = Color(0xFFCFC4D1),
    outline = Color(0xFF988D9B),
    outlineVariant = Color(0xFF4A3F4D),
)

@Composable
fun MVPPredictorTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColors else LightColors,
        typography = MVPType,
        content = content,
    )
}
