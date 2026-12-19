package com.kc.laptopwatch

import android.content.Context
import com.facebook.react.ReactPackage
import com.facebook.react.bridge.NativeModule
import com.facebook.react.bridge.Promise
import com.facebook.react.bridge.ReactApplicationContext
import com.facebook.react.bridge.ReactContextBaseJavaModule
import com.facebook.react.bridge.ReactMethod
import com.facebook.react.uimanager.ViewManager
import com.google.firebase.FirebaseApp
import com.google.firebase.messaging.FirebaseMessaging
import com.kc.laptopwatch.mobile.BuildConfig

/** Optional FCM bridge. This source is excluded entirely unless the owner has
 * explicitly enabled FCM and supplied the project's google-services.json.
 */
class LaptopWatchPushModule(private val context: ReactApplicationContext) :
    ReactContextBaseJavaModule(context) {
    override fun getName() = "LaptopWatchPush"

    @ReactMethod
    fun available(promise: Promise) {
        promise.resolve(BuildConfig.LAPTOPWATCH_FCM_ENABLED &&
            FirebaseApp.getApps(context).isNotEmpty())
    }

    @ReactMethod
    fun needsTokenSync(promise: Promise) {
        promise.resolve(BuildConfig.LAPTOPWATCH_FCM_ENABLED &&
            context.getSharedPreferences("laptopwatch-fcm", Context.MODE_PRIVATE)
                .getBoolean("token_sync_pending", false))
    }

    @ReactMethod
    fun acknowledgeTokenSync(promise: Promise) {
        context.getSharedPreferences("laptopwatch-fcm", Context.MODE_PRIVATE)
            .edit().putBoolean("token_sync_pending", false).apply()
        promise.resolve(true)
    }

    @ReactMethod
    fun getToken(promise: Promise) {
        if (!BuildConfig.LAPTOPWATCH_FCM_ENABLED ||
            FirebaseApp.getApps(context).isEmpty()) {
            promise.reject("FCM_DISABLED", "Firebase is not provisioned by the owner")
            return
        }
        FirebaseMessaging.getInstance().token.addOnCompleteListener { task ->
            if (task.isSuccessful && !task.result.isNullOrBlank()) promise.resolve(task.result)
            else promise.reject("FCM_UNAVAILABLE", "Push registration unavailable")
        }
    }

    @ReactMethod
    fun deleteToken(promise: Promise) {
        if (!BuildConfig.LAPTOPWATCH_FCM_ENABLED ||
            FirebaseApp.getApps(context).isEmpty()) {
            promise.resolve(true)
            return
        }
        FirebaseMessaging.getInstance().deleteToken().addOnCompleteListener { task ->
            if (task.isSuccessful) promise.resolve(true)
            else promise.reject("FCM_DELETE_FAILED", "FCM token deletion failed")
        }
    }
}

class LaptopWatchPushPackage : ReactPackage {
    override fun createNativeModules(context: ReactApplicationContext): List<NativeModule> =
        listOf(LaptopWatchPushModule(context))
    override fun createViewManagers(context: ReactApplicationContext): List<ViewManager<*, *>> =
        emptyList()
}
