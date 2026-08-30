package com.bloodwurm.mementomori

import androidx.compose.ui.graphics.Color

// The desktop palette, kept identical so the two feel like one thing.
// Mirrors the constants at the top of memento_mori.py.
internal val BG = Color(0xFF0A0A0A)       // deep black background
internal val PRIMARY = Color(0xFFE3DAC9)  // bone — headings, numbers
internal val ACCENT = Color(0xFF8B1A1A)   // muted red — labels, dividers
internal val QUOTE = Color(0xFFB0A898)    // warm grey — quote body
internal val MUTED = Color(0xFFAD927B)    // dim taupe — attribution

/**
 * Simulated letter-spacing, as the desktop does it: a space between every
 * character. Kept identical so headings read the same on both.
 */
internal fun tracked(s: String): String = s.toCharArray().joinToString(" ")
