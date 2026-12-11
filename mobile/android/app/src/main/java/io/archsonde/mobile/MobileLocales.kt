// SPDX-License-Identifier: GPL-3.0-only
package io.archsonde.mobile

import android.content.Context
import android.net.Uri
import android.util.AtomicFile
import android.util.JsonReader
import android.util.JsonToken
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.InputStream
import java.io.StringReader
import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction

/** Общие JSON-словари из assets и импортированные файлы в приватном хранилище. */
class MobileLocales(private val context: Context) {
    data class Pack(val code: String, val name: String, val strings: Map<String, String>)

    private val preferences = context.getSharedPreferences("locale", Context.MODE_PRIVATE)
    private val folder = File(context.filesDir, "locales")
    private val packs: Map<String, Pack>
    private val translations: Map<String, Map<String, String>>
    val invalidCount: Int
    val language: String
    val fallback: String

    init {
        val loaded = sortedMapOf<String, Pack>()
        var invalid = 0
        for (name in context.assets.list("") ?: emptyArray()) {
            if (!name.endsWith(".json")) continue
            val code = name.removeSuffix(".json")
            if (!CODE.matches(code)) continue
            try {
                loaded[code] = context.assets.open(name).use { parse(readBounded(it), code) }
            } catch (_: Exception) {
                invalid++
            }
        }
        require("en" in loaded && "ru" in loaded) { "Missing built-in locales" }
        for (file in folder.listFiles()?.sortedBy { it.name } ?: emptyList()) {
            if (!file.name.endsWith(".json")) continue
            val code = file.name.removeSuffix(".json")
            try {
                require(code !in setOf("en", "ru") && CODE.matches(code))
                require(file.canonicalFile == file.absoluteFile)
                loaded[code] = AtomicFile(file).openRead().use { parse(readBounded(it), code) }
            } catch (_: Exception) {
                invalid++
            }
        }
        packs = loaded
        translations = packs.mapValues { it.value.strings }
        invalidCount = invalid
        @Suppress("DEPRECATION")
        val systemLocale = if (android.os.Build.VERSION.SDK_INT >= 24)
            context.resources.configuration.locales.get(0)
        else context.resources.configuration.locale
        val system = systemLocale.language.lowercase(java.util.Locale.ROOT)
        language = preferences.getString("language", null) ?: if (system in packs) system else "en"
        fallback = preferences.getString("fallback", null) ?: "en"
    }

    /** Выбор строк не зависит от языка операционной системы после явного сохранения. */
    fun text(key: String): String = LocaleLookup.text(translations, key, language, fallback)
    fun languages(): List<Pack> = packs.values.toList()

    fun save(language: String, fallback: String) {
        require(language in packs && fallback in packs)
        check(preferences.edit().putString("language", language).putString("fallback", fallback).commit())
    }

    /** Импортируем только данные, имя файла определяется проверенным кодом языка. */
    fun importPack(uri: Uri): String {
        val data = requireNotNull(context.contentResolver.openInputStream(uri)).use { readBounded(it) }
        val pack = parse(data, null)
        require(pack.code !in setOf("en", "ru"))
        require(folder.isDirectory || folder.mkdirs())
        val file = AtomicFile(File(folder, pack.code + ".json"))
        val stream = file.startWrite()
        try {
            stream.write(data)
            file.finishWrite(stream)
        } catch (error: Exception) {
            file.failWrite(stream)
            throw error
        }
        return pack.code
    }

    companion object {
        private const val MAX_BYTES = 512 * 1024
        private val CODE = Regex("[a-z]{2,3}(?:-[a-z0-9]{2,8}){0,3}")
        private val KEY = Regex("[a-z][a-z0-9_.]{0,127}")

        private fun readBounded(input: InputStream): ByteArray {
            val out = ByteArrayOutputStream()
            val buffer = ByteArray(4096)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                require(count > 0)
                require(out.size() + count <= MAX_BYTES)
                out.write(buffer, 0, count)
            }
            return out.toByteArray()
        }

        /** Строго читаем типы и дубликаты; повреждённый файл не заменяет старый. */
        private fun parse(data: ByteArray, expected: String?): Pack {
            val json = Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(data)).toString()
            var code: String? = null
            var name: String? = null
            val strings = linkedMapOf<String, String>()
            val keys = mutableSetOf<String>()
            JsonReader(StringReader(json)).use { reader ->
                reader.isLenient = false
                fun readString(): String {
                    require(reader.peek() == JsonToken.STRING)
                    return reader.nextString()
                }
                reader.beginObject()
                while (reader.hasNext()) {
                    val key = reader.nextName()
                    require(keys.add(key))
                    when (key) {
                        "locale" -> code = readString()
                        "name" -> name = readString()
                        "strings" -> {
                            reader.beginObject()
                            while (reader.hasNext()) {
                                val id = reader.nextName()
                                val value = readString()
                                require(KEY.matches(id) && value.length <= 16384 && strings.size < 5000 && id !in strings)
                                strings[id] = value
                            }
                            reader.endObject()
                        }
                        else -> error("Unknown catalog field")
                    }
                }
                reader.endObject()
                require(reader.peek() == JsonToken.END_DOCUMENT)
            }
            val id = requireNotNull(code)
            val display = requireNotNull(name)
            require(keys == setOf("locale", "name", "strings") && CODE.matches(id) &&
                (expected == null || id == expected) && display.isNotBlank() && display.length <= 128)
            return Pack(id, display, strings)
        }
    }
}
