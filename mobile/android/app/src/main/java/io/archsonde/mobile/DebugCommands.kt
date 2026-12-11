// SPDX-License-Identifier: GPL-3.0-only
package io.archsonde.mobile

/** Начальный диагностический UI не принимает произвольные shell-команды. */
object DebugCommands {
    const val PROBE = "getprop ro.build.version.sdk; getprop ro.product.model"
    const val MAX_OUTPUT_BYTES = 65536L

    fun endpoint(host: String, port: String): Pair<String, Int> {
        require(host.length in 1..253 && host.matches(Regex("[A-Za-z0-9.:_%\\-]+")) &&
            host.any { it.isLetterOrDigit() })
        val number = port.toIntOrNull()
        require(number != null && number in 1..65535 && port.all { it in '0'..'9' })
        return host to number
    }

    fun pairingCode(code: String): String {
        require(code.length == 6 && code.all { it in '0'..'9' })
        return code
    }

    fun logs(pid: String): String {
        val number = pid.toIntOrNull()
        require(number != null && number > 0 && pid.all { it in '0'..'9' })
        return "logcat -d -t 200 -v threadtime --pid=$number"
    }
}
