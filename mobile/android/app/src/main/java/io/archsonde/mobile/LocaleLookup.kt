// SPDX-License-Identifier: GPL-3.0-only
package io.archsonde.mobile

/** Общий порядок выбора перевода, без зависимостей от Android. */
object LocaleLookup {
    fun text(catalogs: Map<String, Map<String, String>>, key: String, language: String, fallback: String): String {
        for (code in listOf(language, fallback, "en").distinct()) {
            val value = catalogs[code]?.get(key)
            if (!value.isNullOrBlank()) return value
        }
        return key
    }
}
