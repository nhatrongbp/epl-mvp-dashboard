package com.nhatrongbp.eplmvp

import android.app.Application
import com.nhatrongbp.eplmvp.di.AppContainer

class MvpPredictorApp : Application() {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
    }
}
