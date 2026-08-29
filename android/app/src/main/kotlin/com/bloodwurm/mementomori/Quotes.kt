package com.bloodwurm.mementomori

import android.content.Context
import org.json.JSONObject
import java.time.LocalDate
import java.time.format.DateTimeFormatter

/**
 * A day's entry from quotes.json.
 *
 * The file is the same one the desktop app reads, copied into assets at
 * build time rather than duplicated.
 */
data class Quote(
    val title: String,
    val text: String,
    val author: String,
    val reflection: String,
) {
    companion object {
        /** Shown only if the asset is unreadable, matching the desktop fallback. */
        val FALLBACK = Quote(
            title = "",
            text = "You could leave life right now.\n" +
                "Let that determine what you do and say and think.",
            author = "Marcus Aurelius",
            reflection = "",
        )
    }
}

object Quotes {

    private const val ASSET = "quotes.json"
    private val KEY_FORMAT = DateTimeFormatter.ofPattern("MM-dd")

    @Volatile private var cache: JSONObject? = null

    /** The quotes.json key for a date: "MM-DD". */
    fun key(day: LocalDate): String = day.format(KEY_FORMAT)

    /**
     * Keys to try in order. February 29 falls back to the 28th so a leap
     * day is never blank, matching the desktop behaviour.
     */
    private fun keysFor(day: LocalDate): List<String> {
        val k = key(day)
        return if (k == "02-29") listOf(k, "02-28") else listOf(k)
    }

    private fun load(context: Context): JSONObject? {
        cache?.let { return it }
        return synchronized(this) {
            cache ?: runCatching {
                val text = context.assets.open(ASSET).bufferedReader().use { it.readText() }
                JSONObject(text).also { cache = it }
            }.getOrNull()
        }
    }

    /**
     * The entry for [day], or [Quote.FALLBACK] if the asset or that day's
     * entry is unusable. An entry needs text to be worth showing; the other
     * fields are optional.
     */
    fun forDay(context: Context, day: LocalDate): Quote {
        val data = load(context) ?: return Quote.FALLBACK
        for (k in keysFor(day)) {
            val entry = data.optJSONObject(k) ?: continue
            val text = entry.optString("text").trim()
            if (text.isEmpty()) continue
            return Quote(
                title = entry.optString("title").trim(),
                text = text,
                author = entry.optString("author").trim(),
                reflection = entry.optString("reflection").trim(),
            )
        }
        return Quote.FALLBACK
    }
}
