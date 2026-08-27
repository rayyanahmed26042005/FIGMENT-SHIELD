package com.figmentshield

import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.provider.ContactsContract
import android.content.pm.ResolveInfo
import android.net.Uri
import com.facebook.react.bridge.Arguments
import com.facebook.react.bridge.Promise
import com.facebook.react.bridge.ReactApplicationContext
import com.facebook.react.bridge.ReactContextBaseJavaModule
import com.facebook.react.bridge.ReactMethod
import com.facebook.react.module.annotations.ReactModule

@ReactModule(name = UpiLauncherModule.NAME)
class UpiLauncherModule(reactContext: ReactApplicationContext) :
    ReactContextBaseJavaModule(reactContext) {

    override fun getName(): String = NAME

    @ReactMethod
    fun getInstalledUpiApps(promise: Promise) {
        try {
            val intent = Intent(Intent.ACTION_VIEW).apply {
                data = Uri.parse("upi://pay?pa=test@upi&pn=Test&am=1")
            }
            val resolveInfos: List<ResolveInfo> =
                reactApplicationContext.packageManager.queryIntentActivities(intent, PackageManager.MATCH_DEFAULT_ONLY)

            val knownPackages = mapOf(
                "com.google.android.apps.nbu.paisa.user" to "Google Pay",
                "com.phonepe.app" to "PhonePe",
                "net.one97.paytm" to "Paytm",
                "in.org.npci.upiapp" to "BHIM",
                "in.amazon.mShop.android.shopping" to "Amazon Pay",
                "com.cred.app" to "CRED UPI"
            )

            val array = Arguments.createArray()
            for (info in resolveInfos) {
                val pkg = info.activityInfo.packageName
                val name = knownPackages[pkg] ?: info.loadLabel(reactApplicationContext.packageManager).toString()
                val map = Arguments.createMap().apply {
                    putString("packageName", pkg)
                    putString("name", name)
                    putString("activity", info.activityInfo.name)
                }
                array.pushMap(map)
            }
            promise.resolve(array)
        } catch (e: Exception) {
            promise.reject("UPI_ERROR", e.message)
        }
    }

    /**
     * Check a single payer-entered number locally. The native bridge returns
     * only true/false, never a contact name or contact list, so no address-book
     * data is sent to JavaScript or to the FIGMENT backend.
     */
    @ReactMethod
    fun isPhoneInContacts(phone: String, promise: Promise) {
        try {
            val normalized = phone.filter { it.isDigit() }.takeLast(10)
            if (normalized.length != 10) {
                promise.resolve(false)
                return
            }

            val projection = arrayOf(ContactsContract.CommonDataKinds.Phone.NUMBER)
            reactApplicationContext.contentResolver.query(
                ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
                projection,
                null,
                null,
                null
            ).use { cursor ->
                if (cursor == null) {
                    promise.resolve(false)
                    return
                }
                val column = cursor.getColumnIndex(ContactsContract.CommonDataKinds.Phone.NUMBER)
                while (cursor.moveToNext()) {
                    val candidate = cursor.getString(column).orEmpty()
                        .filter { it.isDigit() }
                        .takeLast(10)
                    if (candidate == normalized) {
                        promise.resolve(true)
                        return
                    }
                }
            }
            promise.resolve(false)
        } catch (e: Exception) {
            promise.reject("CONTACT_LOOKUP_ERROR", e.message)
        }
    }

    @ReactMethod
    fun launchUpiApp(packageName: String, vpa: String, name: String, amount: String, note: String, promise: Promise) {
        try {
            val uri = Uri.parse(
                "upi://pay?pa=${Uri.encode(vpa)}&pn=${Uri.encode(name)}&am=${Uri.encode(amount)}&tn=${Uri.encode(note)}&cu=INR"
            )
            val intent = Intent(Intent.ACTION_VIEW, uri).apply {
                setPackage(packageName)
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            if (intent.resolveActivity(reactApplicationContext.packageManager) == null) {
                promise.reject("UPI_APP_UNAVAILABLE", "The selected UPI app is not available on this device")
                return
            }
            reactApplicationContext.startActivity(intent)
            promise.resolve(true)
        } catch (e: Exception) {
            promise.reject("UPI_LAUNCH_ERROR", e.message)
        }
    }

    companion object {
        const val NAME = "UpiLauncher"
    }
}
