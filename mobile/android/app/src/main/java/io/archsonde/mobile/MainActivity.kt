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
import com.flyfishxu.kadb.Kadb
import com.flyfishxu.kadb.usb.KadbUsb
import okio.Buffer
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

/**
 * Experimental direct ADB host. No arbitrary shell, no automatic target selection,
 * no screenshots or export. The user authorizes every diagnostic operation.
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

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Prevent diagnostics from appearing in screenshots or recents.
        window.addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
        val page = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24, 24, 24, 24)
        }
        val scroll = ScrollView(this).apply { addView(page) }
        setContentView(scroll)
        fun label(id: Int) { page.addView(TextView(this).apply { setText(id) }) }
        fun field(id: Int, type: Int): EditText = EditText(this).apply {
            setHint(id)
            inputType = type
            isSaveEnabled = false
            page.addView(this)
        }
        fun button(id: Int, action: () -> Unit) {
            page.addView(Button(this).apply {
                setText(id)
                setOnClickListener { action() }
            })
        }
        label(R.string.warning)
        host = field(R.string.host, InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI)
        port = field(R.string.port, InputType.TYPE_CLASS_NUMBER).apply { setText("5555") }
        pid = field(R.string.pid, InputType.TYPE_CLASS_NUMBER)
        button(R.string.probe_tcp) { tcp(false) }
        button(R.string.logs_tcp) { tcp(true) }
        label(R.string.usb_label)
        usb = Spinner(this).also { page.addView(it) }
        updateUsbList(emptyList())
        button(R.string.refresh_usb) { refreshUsb() }
        button(R.string.probe_usb) { usb(false) }
        button(R.string.logs_usb) { usb(true) }
        button(R.string.cancel) { cancelActive() }
        button(R.string.clear) { output.text = "" }
        output = TextView(this).apply {
            isSaveEnabled = false
            setTextIsSelectable(true)
            typeface = android.graphics.Typeface.MONOSPACE
        }
        page.addView(output)
    }

    private fun tcp(logs: Boolean) {
        if (busy) return
        try {
            val (address, number) = DebugCommands.endpoint(host.text.toString().trim(), port.text.toString())
            val command = command(logs)
            execute({ Kadb.create(address, number, connectTimeout = 10000, socketTimeout = 10000) }, command)
        } catch (_: IllegalArgumentException) {
            output.setText(R.string.invalid_input)
        }
    }

    private fun command(logs: Boolean): String =
        if (logs) DebugCommands.logs(pid.text.toString()) else DebugCommands.PROBE

    private fun updateUsbList(devices: List<UsbDevice>) {
        attached = devices
        val names = listOf(getString(R.string.select_usb)) + devices.map { it.deviceName }
        usb.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, names)
        usb.setSelection(0)
    }

    private fun refreshUsb() {
        if (busy) return
        val manager = getSystemService(UsbManager::class.java)
        if (manager == null) {
            output.setText(R.string.usb_unavailable)
            return
        }
        updateUsbList(KadbUsb.devices(manager))
    }

    private fun usb(logs: Boolean) {
        if (busy) return
        val manager = getSystemService(UsbManager::class.java) ?: return
        val selected = attached.getOrNull(usb.selectedItemPosition - 1)
        // A bus address is only valid for the current attachment.
        if (selected == null || manager.deviceList[selected.deviceName] != selected) {
            output.setText(R.string.select_usb)
            return
        }
        val command = try { command(logs) } catch (_: IllegalArgumentException) {
            output.setText(R.string.invalid_input)
            return
        }
        if (!manager.hasPermission(selected)) {
            val intent = Intent("io.archsonde.mobile.USB_PERMISSION").setPackage(packageName)
            val pending = PendingIntent.getBroadcast(this, 0, intent,
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            manager.requestPermission(selected, pending)
            // No implicit connect in a broadcast receiver. User presses again after grant.
            output.setText(R.string.usb_permission)
            return
        }
        execute({ KadbUsb.create(applicationContext, selected) }, command)
    }

    private fun execute(factory: () -> Kadb, command: String) {
        if (busy) return
        busy = true
        cancelled = false
        output.setText(R.string.connecting)
        worker.execute {
            var result = getString(R.string.operation_failed)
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
                // Legacy shell intentionally used on this spike. It has no reliable exit status.
                // Bound bytes without consuming unbounded output from the target.
                val buffer = Buffer()
                current.open("shell:$command").use { stream ->
                    while (buffer.size < DebugCommands.MAX_OUTPUT_BYTES) {
                        val remaining = DebugCommands.MAX_OUTPUT_BYTES - buffer.size
                        if (stream.source.read(buffer, minOf(4096L, remaining)) == -1L) break
                    }
                }
                val capped = buffer.size >= DebugCommands.MAX_OUTPUT_BYTES
                val raw = buffer.readUtf8()
                result = if (active.get() !== current) getString(R.string.cancelled)
                    else raw + if (capped) "\n" + getString(R.string.truncated) else ""
                if (result.isEmpty()) result = getString(R.string.empty_result)
            } catch (_: Exception) {
                // Exception messages can contain target data and are not exported or logged.
                if (cancelled || (client != null && active.get() == null)) result = getString(R.string.cancelled)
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
            // Close transport outside UI thread, including pending USB authorization.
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
