// SPDX-License-Identifier: GPL-3.0-only
package io.archsonde.mobile

import android.app.Activity
import android.app.PendingIntent
import android.content.Intent
import android.hardware.usb.UsbDevice
import android.hardware.usb.UsbManager
import android.os.Bundle
import android.text.InputType
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import com.flyfishxu.kadb.Kadb
import com.flyfishxu.kadb.usb.KadbUsb
import okio.Buffer
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

/**
 * Экспериментальный прямой ADB Host. Без произвольного shell, автоматического
 * выбора цели и экспорта. Каждая диагностическая операция разрешается пользователем.
 */
class MainActivity : Activity() {
    private val worker = Executors.newSingleThreadExecutor()
    private val timer = Executors.newSingleThreadScheduledExecutor()
    private val active = AtomicReference<Kadb?>(null)
    private val gate = Any()
    @Volatile private var destroyed = false
    private var busy = false
    @Volatile private var cancelled = false
    private lateinit var host: EditText
    private lateinit var port: EditText
    private lateinit var pid: EditText
    private lateinit var usb: Spinner
    private lateinit var output: TextView
    private var attached: List<UsbDevice> = emptyList()
    private lateinit var locales: MobileLocales
    private fun tr(key: String): String = locales.text("mobile." + key)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        locales = MobileLocales(this)
        // Не допускаем попадания диагностических данных в скриншоты и список недавних приложений.
        window.addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
        val page = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val margin = (16 * resources.displayMetrics.density).toInt()
            setPadding(margin, margin, margin, margin)
        }
        val scroll = ScrollView(this).apply { addView(page) }
        setContentView(scroll)
        fun label(value: String) { page.addView(TextView(this).apply { text = value }) }
        fun field(value: String, type: Int): EditText = EditText(this).apply {
            hint = value
            inputType = type
            isSaveEnabled = false
            page.addView(this)
        }
        fun button(value: String, action: () -> Unit) {
            page.addView(Button(this).apply {
                text = value
                minHeight = (48 * resources.displayMetrics.density).toInt()
                setOnClickListener { action() }
            })
        }
        // Языки независимы: основной и резервный. Применение не прерывает активную отладку.
        val choices = locales.languages()
        fun languagePicker(key: String, selected: String): Spinner {
            label(locales.text(key))
            return Spinner(this).apply {
                adapter = ArrayAdapter(this@MainActivity, android.R.layout.simple_spinner_dropdown_item,
                    choices.map { it.name + " (" + it.code + ")" })
                setSelection(choices.indexOfFirst { it.code == selected }.coerceAtLeast(0))
                page.addView(this)
            }
        }
        val primaryPicker = languagePicker("language", locales.language)
        val fallbackPicker = languagePicker("fallback", locales.fallback)
        button(locales.text("save_language")) {
            if (busy) {
                Toast.makeText(this, locales.text("language_busy"), Toast.LENGTH_SHORT).show()
            } else {
                try {
                    locales.save(choices[primaryPicker.selectedItemPosition].code,
                        choices[fallbackPicker.selectedItemPosition].code)
                    recreate()
                } catch (_: Exception) {
                    Toast.makeText(this, locales.text("language_invalid"), Toast.LENGTH_SHORT).show()
                }
            }
        }
        button(locales.text("import_language")) {
            if (busy) {
                Toast.makeText(this, locales.text("language_busy"), Toast.LENGTH_SHORT).show()
            } else {
                startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "*/*"
                }, LANGUAGE_REQUEST)
            }
        }
        button(locales.text("refresh_languages")) {
            if (!busy) recreate()
            else Toast.makeText(this, locales.text("language_busy"), Toast.LENGTH_SHORT).show()
        }
        if (locales.invalidCount > 0) label(locales.text("language_reload_failed"))
        label(tr("warning"))
        host = field(tr("host"), InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI)
        port = field(tr("port"), InputType.TYPE_CLASS_NUMBER).apply { setText("5555") }
        pid = field(tr("pid"), InputType.TYPE_CLASS_NUMBER)
        button(tr("probe_tcp")) { tcp(false) }
        button(tr("logs_tcp")) { tcp(true) }
        label(tr("usb_label"))
        usb = Spinner(this).also { page.addView(it) }
        updateUsbList(emptyList())
        button(tr("refresh_usb")) { refreshUsb() }
        button(tr("probe_usb")) { usb(false) }
        button(tr("logs_usb")) { usb(true) }
        button(tr("cancel")) { cancelActive() }
        button(tr("clear")) { output.text = "" }
        output = TextView(this).apply {
            isSaveEnabled = false
            setTextIsSelectable(true)
            typeface = android.graphics.Typeface.MONOSPACE
        }
        page.addView(output)
    }

    /** Импорт через системный picker; внешний файл никогда не исполняется. */
    @Deprecated("Используется системный API без дополнительных AndroidX-зависимостей")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != LANGUAGE_REQUEST || resultCode != RESULT_OK || busy) return
        val uri = data?.data ?: return
        busy = true
        worker.execute {
            val success = runCatching { locales.importPack(uri) }.isSuccess
            runOnUiThread {
                if (!destroyed) {
                    busy = false
                    Toast.makeText(this, locales.text(if (success) "language_imported" else "language_invalid"),
                        Toast.LENGTH_SHORT).show()
                    if (success) recreate()
                }
            }
        }
    }

    private companion object {
        const val LANGUAGE_REQUEST = 124
    }

    private fun tcp(logs: Boolean) {
        if (busy) return
        try {
            val (address, number) = DebugCommands.endpoint(host.text.toString().trim(), port.text.toString())
            val command = command(logs)
            execute({ Kadb.create(address, number, connectTimeout = 10000, socketTimeout = 10000) }, command)
        } catch (_: IllegalArgumentException) {
            output.setText(tr("invalid_input"))
        }
    }

    private fun command(logs: Boolean): String =
        if (logs) DebugCommands.logs(pid.text.toString()) else DebugCommands.PROBE

    private fun updateUsbList(devices: List<UsbDevice>) {
        attached = devices
        val names = listOf(tr("select_usb")) + devices.map { it.deviceName }
        usb.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, names)
        usb.setSelection(0)
    }

    private fun refreshUsb() {
        if (busy) return
        val manager = getSystemService(UsbManager::class.java)
        if (manager == null) {
            output.setText(tr("usb_unavailable"))
            return
        }
        updateUsbList(KadbUsb.devices(manager))
    }

    private fun usb(logs: Boolean) {
        if (busy) return
        val manager = getSystemService(UsbManager::class.java) ?: return
        val selected = attached.getOrNull(usb.selectedItemPosition - 1)
        // Адрес шины действителен только для текущего подключения.
        if (selected == null || manager.deviceList[selected.deviceName] != selected) {
            output.setText(tr("select_usb"))
            return
        }
        val command = try { command(logs) } catch (_: IllegalArgumentException) {
            output.setText(tr("invalid_input"))
            return
        }
        if (!manager.hasPermission(selected)) {
            val intent = Intent("io.archsonde.mobile.USB_PERMISSION").setPackage(packageName)
            val pending = PendingIntent.getBroadcast(this, 0, intent,
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            manager.requestPermission(selected, pending)
            // Не подключаемся автоматически: после разрешения пользователь повторяет действие.
            output.setText(tr("usb_permission"))
            return
        }
        execute({ KadbUsb.create(applicationContext, selected) }, command)
    }

    private fun execute(factory: () -> Kadb, command: String) {
        if (busy) return
        busy = true
        cancelled = false
        output.setText(tr("connecting"))
        worker.execute {
            var result = tr("operation_failed")
            var client: Kadb? = null
            var deadline: java.util.concurrent.ScheduledFuture<*>? = null
            try {
                val current = factory()
                client = current
                synchronized(gate) {
                    check(!destroyed && !cancelled)
                    active.set(current)
                }
                deadline = timer.schedule({
                    if (active.compareAndSet(current, null)) current.close()
                }, 20, TimeUnit.SECONDS)
                // Legacy shell не даёт надёжного кода завершения. Ограничиваем объём вывода.
                val buffer = Buffer()
                current.open("shell:$command").use { stream ->
                    while (buffer.size < DebugCommands.MAX_OUTPUT_BYTES) {
                        val remaining = DebugCommands.MAX_OUTPUT_BYTES - buffer.size
                        if (stream.source.read(buffer, minOf(4096L, remaining)) == -1L) break
                    }
                }
                val capped = buffer.size >= DebugCommands.MAX_OUTPUT_BYTES
                val raw = buffer.readUtf8()
                result = if (active.get() !== current) tr("cancelled")
                    else raw + if (capped) "\n" + tr("truncated") else ""
                if (result.isEmpty()) result = tr("empty_result")
            } catch (_: Exception) {
                // Сообщения исключений могут содержать секреты цели; не экспортируем и не логируем их.
                if (cancelled || (client != null && active.get() == null)) result = tr("cancelled")
            } finally {
                deadline?.cancel(false)
                client?.let {
                    active.compareAndSet(it, null)
                    runCatching { it.close() }
                }
            }
            runOnUiThread {
                if (!destroyed) {
                    busy = false
                    output.text = result
                }
            }
        }
    }

    private fun cancelActive() {
        val pending = synchronized(gate) {
            cancelled = true
            active.getAndSet(null)
        }
        pending?.let { client ->
            // Закрываем транспорт вне UI-потока, включая ожидание USB-авторизации.
            Thread { runCatching { client.close() } }.start()
        }
    }

    override fun onDestroy() {
        synchronized(gate) { destroyed = true }
        cancelActive()
        timer.shutdownNow()
        worker.shutdownNow()
        super.onDestroy()
    }
}
