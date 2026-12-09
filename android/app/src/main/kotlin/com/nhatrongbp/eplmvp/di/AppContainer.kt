package com.nhatrongbp.eplmvp.di

import android.content.Context
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob

/**
 * Manual dependency container for the app.
 *
 * M0 only owns the application scope. The match store, repository and fetch
 * manager are added here in M1/M4.
 */
class AppContainer(context: Context) {
    val appContext: Context = context.applicationContext

    val applicationScope: CoroutineScope =
        CoroutineScope(SupervisorJob() + Dispatchers.Default)
}
