// SPDX-License-Identifier: GPL-3.0-only
package io.archsonde.mobile

fun main() {
    check(DebugCommands.endpoint("192.168.1.20", "5555") == ("192.168.1.20" to 5555))
    check(DebugCommands.endpoint("fe80::1", "37001") == ("fe80::1" to 37001))
    check(DebugCommands.pairingCode("012345") == "012345")
    check(DebugCommands.logs("42") == "logcat -d -t 200 -v threadtime --pid=42")
    for (host in listOf("", "host;id", "https://host", "host with space")) {
        check(runCatching { DebugCommands.endpoint(host, "5555") }.isFailure)
    }
    for (port in listOf("0", "65536", "-1", "+5555", "x")) {
        check(runCatching { DebugCommands.endpoint("host", port) }.isFailure)
    }
    for (code in listOf("12345", "1234567", "12345x", "１２３４５６")) {
        check(runCatching { DebugCommands.pairingCode(code) }.isFailure)
    }
    for (pid in listOf("0", "-1", "42; id", "1 2", "99999999999999")) {
        check(runCatching { DebugCommands.logs(pid) }.isFailure)
    }
    println("DebugCommands smoke tests passed (22 checks)")
}
