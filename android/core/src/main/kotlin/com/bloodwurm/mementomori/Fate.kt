package com.bloodwurm.mementomori

import java.security.MessageDigest
import java.time.LocalDate
import java.time.temporal.ChronoUnit

/**
 * The daily fate, derived from a seed rather than drawn at random.
 *
 * This is a port of the derivation in memento_mori.py, and the two must
 * agree exactly: a device showing a different date than the desktop for
 * the same seed and day is a bug, not a variation. `fate_fixtures.json`
 * pins the contract and [FateTest] enforces it.
 *
 *     digest = SHA-256("<seed>|<YYYY-MM-DD>|<nonce>")
 *     branch = digest[0..7]  as a big-endian UNSIGNED 64-bit integer
 *     pick   = digest[8..15] as a big-endian UNSIGNED 64-bit integer
 *
 * `branch < PAST_THRESHOLD` selects the "already dead" range, otherwise
 * the living range; `pick` indexes uniformly into whichever was chosen.
 *
 * Everything here is deliberately [ULong]. Kotlin's [Long] is signed, and
 * roughly half of all digests have the top bit set, so a signed `%` would
 * return a negative index on about 56% of days — verified against the
 * fixtures. Do not "simplify" these to Long.
 */
object Fate {

    const val SPEC_VERSION = 2

    /**
     * The past-branch cutoff: exactly (9 * 2^64) / 100.
     *
     * Do not recompute this as `(0.09 * 2.0.pow(64)).toULong()` — that is
     * 61 lower and disagrees with the desktop on rare draws.
     */
    val PAST_THRESHOLD: ULong = 1_660_206_966_633_859_645uL

    val RANGE_START: LocalDate = LocalDate.of(2017, 2, 12)
    val RANGE_END: LocalDate = LocalDate.of(2066, 12, 31)

    /** SHA-256 over the canonical payload. */
    fun digest(seed: String, day: LocalDate, nonce: Long = 0L): ByteArray =
        MessageDigest.getInstance("SHA-256")
            .digest("$seed|$day|$nonce".toByteArray(Charsets.UTF_8))

    /** Big-endian unsigned 64-bit read. The high bit is data, not a sign. */
    private fun u64(bytes: ByteArray, offset: Int): ULong {
        var value = 0uL
        for (i in offset until offset + 8) {
            value = (value shl 8) or (bytes[i].toInt() and 0xFF).toULong()
        }
        return value
    }

    /** The (digest, branch, pick) intermediates the fixtures pin. */
    fun values(seed: String, day: LocalDate, nonce: Long = 0L): Triple<ByteArray, ULong, ULong> {
        val d = digest(seed, day, nonce)
        return Triple(d, u64(d, 0), u64(d, 8))
    }

    /** The death date shown on [day] for [seed]. Pure and reproducible. */
    fun derive(seed: String, day: LocalDate, nonce: Long = 0L): LocalDate {
        val (_, branch, pick) = values(seed, day, nonce)

        if (branch < PAST_THRESHOLD) {
            // "Already dead" — a date in the past.
            var hi = day.minusDays(1)
            if (hi.isAfter(RANGE_END)) hi = RANGE_END
            if (hi.isBefore(RANGE_START)) return RANGE_START
            val span = ChronoUnit.DAYS.between(RANGE_START, hi).toULong()
            return RANGE_START.plusDays((pick % (span + 1uL)).toLong())
        }

        // Living — a date in the future.
        var lo = day.plusDays(1)
        if (lo.isBefore(RANGE_START)) lo = RANGE_START
        if (lo.isAfter(RANGE_END)) return RANGE_END
        val span = ChronoUnit.DAYS.between(lo, RANGE_END).toULong()
        return lo.plusDays((pick % (span + 1uL)).toLong())
    }

    /**
     * The fate for [day] given stored settings.
     *
     * [nonceDay] scopes [nonce] to a single day: "new fate" on the desktop
     * is a local override, so a device that has not rerolled still shows
     * nonce 0 and the two agree again tomorrow.
     */
    fun forDay(
        seed: String,
        day: LocalDate,
        nonce: Long = 0L,
        nonceDay: LocalDate? = null,
        // isEqual, not ==: LocalDate is a value-based class and Kotlin warns
        // that identity comparison on such types is not future-proof.
    ): LocalDate = derive(seed, day, if (nonceDay != null && nonceDay.isEqual(day)) nonce else 0L)
}
