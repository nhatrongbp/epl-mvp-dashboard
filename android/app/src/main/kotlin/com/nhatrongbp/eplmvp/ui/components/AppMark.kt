package com.nhatrongbp.eplmvp.ui.components

import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.nhatrongbp.eplmvp.R
import com.nhatrongbp.eplmvp.ui.theme.IconBackground

@Composable
fun AppMark(
    modifier: Modifier = Modifier,
    size: Dp = 36.dp,
) {
    Surface(
        modifier = modifier.size(size),
        shape = RoundedCornerShape(size * 0.3f),
        color = IconBackground,
    ) {
        Image(
            painter = painterResource(R.drawable.logo_cursed),
            contentDescription = stringResource(R.string.content_app_logo),
            modifier = Modifier.fillMaxSize().padding(size * 0.07f),
            contentScale = ContentScale.Fit,
        )
    }
}
