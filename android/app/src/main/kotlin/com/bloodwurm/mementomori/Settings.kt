package com.bloodwurm.mementomori

import android.content.Context
import java.time.LocalDate
import java.util.UUID

/**
 * Persisted settings. The seed is the only thing that matters for agreeing
 * with another device: paste the desktop's `--seed` value here and the two
 * show the same fate, with nothing to sync.
 */
class Settings(context: Context) {

    private val prefs = context.getSharedPreferences("memento", Context.MODE_PRIVATE)

    var seed: String
        get() {
            prefs.getString(KEY_SEED, null)?.takeIf { it.isNotBlank() }?.let { return it }
            // First run: generate one. The user can replace it with the
            // desktop's seed to bring the two devices into agreement.
            val fresh = UUID.randomUUID().toString().replace("-", "")
            prefs.edit().putString(KEY_SEED, fresh).apply()
            return fresh
        }
        set(value) {
            // A reroll of the previous seed means nothing under a new one.
            prefs.edit()
                .putString(KEY_SEED, value.trim())
                .remove(KEY_NONCE)
                .remove(KEY_NONCE_DAY)
                .apply()
        }

    private var nonce: Long
        get() = prefs.getLong(KEY_NONCE, 0L)
        set(v) = prefs.edit().putLong(KEY_NONCE, v).apply()

    private var nonceDay: LocalDate?
        get() = prefs.getString(KEY_NONCE_DAY, null)
            ?.let { runCatching { LocalDate.parse(it) }.getOrNull() }
        set(v) {
            prefs.edit().putString(KEY_NONCE_DAY, v?.toString()).apply()
        }

    /** Today's fate, honouring a same-day reroll. */
    fun fateFor(day: LocalDate): LocalDate =
        Fate.forDay(seed, day, nonce, nonceDay)

    /**
     * Draw a different fate for [day]. A local override only: a device that
     * has not rerolled still shows nonce 0, and the two agree again tomorrow.
     */
    fun reroll(day: LocalDate): LocalDate {
        nonce = if (nonceDay == day) nonce + 1 else 1
        nonceDay = day
        return fateFor(day)
    }

    private companion object {
        const val KEY_SEED = "seed"
        const val KEY_NONCE = "fate_nonce"
        const val KEY_NONCE_DAY = "fate_nonce_day"
    }
}
