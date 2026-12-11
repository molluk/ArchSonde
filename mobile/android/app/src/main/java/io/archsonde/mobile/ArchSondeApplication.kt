// SPDX-License-Identifier: GPL-3.0-only
package io.archsonde.mobile

import android.app.Application
import com.flyfishxu.kadb.cert.KadbCert
import com.flyfishxu.kadb.cert.OkioFilePrivateKeyStore
import okio.Path.Companion.toPath

/** Настройка приватного ключа ADB без резервного копирования и экспорта. */
class ArchSondeApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        // Приватная папка приложения, без backup и экспорта.
        KadbCert.configure(OkioFilePrivateKeyStore(
            noBackupFilesDir.resolve("adb-key.pem").absolutePath.toPath()
        ))
    }
}
