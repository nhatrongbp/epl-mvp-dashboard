package com.nhatrongbp.eplmvp

import android.app.Application
import android.util.Log
import com.nhatrongbp.eplmvp.di.AppContainer
import kotlinx.coroutines.launch

class MvpPredictorApp : Application() {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)

        // Copy bundled seed seasons the first time the app runs. Repository
        // reads await the same single-flight import before touching data.
        container.applicationScope.launch {
            runCatching { container.matchRepository.ensureSeeded() }
                .onFailure { Log.e(TAG, "Seed import failed", it) }
        }
    }

    private companion object {
        const val TAG = "MvpPredictorApp"
    }
}
