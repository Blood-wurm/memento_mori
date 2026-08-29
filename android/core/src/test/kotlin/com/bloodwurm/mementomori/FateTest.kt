package com.bloodwurm.mementomori

import org.json.JSONObject
import java.io.File
import java.time.LocalDate
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue
import kotlin.test.fail

/**
 * Enforces that this port agrees with the desktop implementation.
 *
 * fate_fixtures.json is the shared contract: the same file is verified by
 * `python memento_mori.py --check`. If this test fails, the two will show
 * different death dates on the same seed, which is the one thing the
 * design must never do.
 */
class FateTest {

    private fun fixtures(): JSONObject {
        // Repo layout: android/app/src/test/... -> ../../../fate_fixtures.json
        val candidates = listOf(
            File("../../fate_fixtures.json"),
            File("../fate_fixtures.json"),
            File("fate_fixtures.json"),
        )
        val f = candidates.firstOrNull { it.exists() }
            ?: fail("fate_fixtures.json not found; looked in " +
                    candidates.joinToString { it.absolutePath })
        return JSONObject(f.readText())
    }

    private fun ByteArray.hex() = joinToString("") { "%02x".format(it) }

    @Test
    fun `spec version matches the fixtures`() {
        assertEquals(fixtures().getInt("spec_version"), Fate.SPEC_VERSION,
            "This port implements a different spec version than the fixtures")
    }

    @Test
    fun `threshold and range match the fixtures`() {
        val fx = fixtures()
        assertEquals(fx.getString("past_threshold_uint64"), Fate.PAST_THRESHOLD.toString())
        assertEquals(fx.getString("range_start"), Fate.RANGE_START.toString())
        assertEquals(fx.getString("range_end"), Fate.RANGE_END.toString())
    }

    @Test
    fun `every fixture case reproduces exactly`() {
        val cases = fixtures().getJSONArray("cases")
        val failures = mutableListOf<String>()
        var branchHighBit = 0
        var pickHighBit = 0

        for (i in 0 until cases.length()) {
            val c = cases.getJSONObject(i)
            val seed = c.getString("seed")
            val day = LocalDate.parse(c.getString("day"))
            val nonce = c.optLong("nonce", 0L)

            val (digest, branch, pick) = Fate.values(seed, day, nonce)
            if (branch > Long.MAX_VALUE.toULong()) branchHighBit++
            if (pick > Long.MAX_VALUE.toULong()) pickHighBit++

            val where = "case $i (day=${c.getString("day")} nonce=$nonce)"
            // Check intermediates first so a divergence names the failing step.
            when {
                digest.hex() != c.getString("digest_sha256") ->
                    failures += "$where: digest ${digest.hex()} != ${c.getString("digest_sha256")}"
                branch.toString() != c.getString("branch_uint64") ->
                    failures += "$where: branch $branch != ${c.getString("branch_uint64")}"
                pick.toString() != c.getString("pick_uint64") ->
                    failures += "$where: pick $pick != ${c.getString("pick_uint64")}"
                else -> {
                    val got = Fate.derive(seed, day, nonce).toString()
                    if (got != c.getString("death_date"))
                        failures += "$where: date $got != ${c.getString("death_date")}"
                }
            }
        }

        // If these are zero the fixtures stopped covering the signed-overflow
        // path, and this test would no longer catch the most likely port bug.
        assertTrue(branchHighBit > 0, "no fixture exercises a high-bit branch value")
        assertTrue(pickHighBit > 0, "no fixture exercises a high-bit pick value")

        if (failures.isNotEmpty()) {
            fail("${failures.size} of ${cases.length()} fixture cases diverged:\n" +
                 failures.take(8).joinToString("\n"))
        }
    }

    @Test
    fun `unsigned arithmetic is actually required`() {
        // Guards the comment in Fate: if someone "simplifies" ULong to Long,
        // this documents how often that silently produces a wrong date.
        val cases = fixtures().getJSONArray("cases")
        var wouldDiffer = 0
        for (i in 0 until cases.length()) {
            val c = cases.getJSONObject(i)
            val (_, _, pick) = Fate.values(
                c.getString("seed"), LocalDate.parse(c.getString("day")), c.optLong("nonce", 0L))
            val signed = pick.toLong()
            if (signed < 0) wouldDiffer++
        }
        assertTrue(wouldDiffer > 0,
            "expected fixtures to include values that are negative as signed longs")
        println("$wouldDiffer of ${cases.length()} cases would break with signed arithmetic")
    }

    @Test
    fun `derivation is deterministic and in range`() {
        val day = LocalDate.of(2026, 8, 29)
        val first = Fate.derive("stability", day)
        repeat(50) { assertEquals(first, Fate.derive("stability", day)) }

        for (i in 0 until 2000) {
            val d = Fate.derive("range-probe", LocalDate.of(2017, 1, 1).plusDays(i * 7L))
            assertTrue(!d.isBefore(Fate.RANGE_START) && !d.isAfter(Fate.RANGE_END),
                "$d outside ${Fate.RANGE_START}..${Fate.RANGE_END}")
        }
    }

    @Test
    fun `nonce is scoped to its day`() {
        val day = LocalDate.of(2026, 8, 29)
        val plain = Fate.forDay("shared", day)
        val rerolled = Fate.forDay("shared", day, nonce = 1, nonceDay = day)
        assertTrue(!plain.isEqual(rerolled), "reroll did not change today's fate")
        // A device that has not rerolled still agrees, and tomorrow they realign.
        assertEquals(plain, Fate.forDay("shared", day, nonce = 1, nonceDay = day.minusDays(1)))
    }
}
