// SPDX-License-Identifier: GPL-3.0-only
package io.archsonde.mobile

import android.app.Application
import com.flyfishxu.kadb.cert.KadbCert
import com.flyfishxu.kadb.cert.OkioFilePrivateKeyStore
import okio.Path.Companion.toPath

class ArchSondeApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        // App-private, no backup, never exported by the prototype.
        KadbCert.configure(OkioFilePrivateKeyStore(
            noBackupFilesDir.resolve("adb-key.pem").absolutePath.toPath()
        ))
    }
}
