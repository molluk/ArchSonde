// SPDX-License-Identifier: GPL-3.0-only
package io.archsonde.mobile

/** Проверяем тот же каскад, который используется в мобильном интерфейсе. */
fun main() {
    val catalogs = mapOf(
        "en" to mapOf("hello" to "Hello", "only.en" to "English", "blank" to "Not blank"),
        "ru" to mapOf("hello" to "Привет", "blank" to "Не пусто"),
        "uk" to mapOf("hello" to "Вітаю", "blank" to " ")
    )
    check(LocaleLookup.text(catalogs, "hello", "uk", "ru") == "Вітаю")
    check(LocaleLookup.text(catalogs, "blank", "uk", "ru") == "Не пусто")
    check(LocaleLookup.text(catalogs, "only.en", "uk", "ru") == "English")
    check(LocaleLookup.text(catalogs, "missing", "uk", "ru") == "missing")
    check(LocaleLookup.text(catalogs, "blank", "uk", "en") == "Not blank")
    check(LocaleLookup.text(catalogs, "hello", "unknown", "ru") == "Привет")
    println("LocaleLookup: 6 checks passed")
}
