package com.cyberdefency.vpn_client_app

import android.app.Application
import com.tencent.mmkv.MMKV

/**
 * flutter_sing_box initializes MMKV lazily in onAttachedToEngine; without this
 * call plugin registration fails with "You should Call MMKV.initialize() first".
 */
class App : Application() {
    override fun onCreate() {
        super.onCreate()
        MMKV.initialize(this)
    }
}