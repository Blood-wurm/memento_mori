package com.bloodwurm.mementomori

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

private val DATE_FMT = DateTimeFormatter.ofPattern("MMM dd, yyyy", Locale.ENGLISH)

/**
 * Seed entry and the daily reroll.
 *
 * The seed is the entire sync mechanism: two devices holding the same one
 * derive the same fate for the same day, with no account and no server.
 * The screen shows the resulting dates as you type so a paste from the
 * desktop's `--seed` can be checked against it immediately, rather than
 * discovering tomorrow that the two disagree.
 */
@Composable
fun SettingsScreen(
    seed: String,
    onSeedChange: (String) -> Unit,
    onReroll: () -> Unit,
    onBack: () -> Unit,
    today: LocalDate,
) {
    var draft by remember(seed) { mutableStateOf(seed) }
    val trimmed = draft.trim()
    val dirty = trimmed != seed && trimmed.isNotEmpty()

    // Derived live from the draft, so the preview reflects what you typed
    // rather than what is stored.
    val previewToday = remember(trimmed) {
        if (trimmed.isEmpty()) null else Fate.derive(trimmed, today)
    }
    val previewTomorrow = remember(trimmed) {
        if (trimmed.isEmpty()) null else Fate.derive(trimmed, today.plusDays(1))
    }

    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = Modifier
            .fillMaxSize()
            .background(BG)
            .verticalScroll(rememberScrollState())
            .safeDrawingPadding()
            .padding(horizontal = 24.dp, vertical = 20.dp),
    ) {
        Text(
            text = tracked("THE SEED"),
            color = PRIMARY,
            fontFamily = FontFamily.Serif,
            fontSize = 15.sp,
        )

        Spacer(Modifier.height(16.dp))
        Text(
            text = "Any device holding this seed shows the same fate on the same " +
                "day. Run  memento_mori.py --seed  on the desktop and paste the " +
                "value here.",
            color = QUOTE,
            fontFamily = FontFamily.Serif,
            fontSize = 14.sp,
            lineHeight = 21.sp,
            textAlign = TextAlign.Center,
        )

        Spacer(Modifier.height(20.dp))
        OutlinedTextField(
            value = draft,
            onValueChange = { draft = it },
            singleLine = true,
            label = { Text("Seed", fontFamily = FontFamily.Serif) },
            textStyle = androidx.compose.ui.text.TextStyle(
                fontFamily = FontFamily.Monospace,
                fontSize = 14.sp,
            ),
            colors = OutlinedTextFieldDefaults.colors(
                focusedTextColor = PRIMARY,
                unfocusedTextColor = PRIMARY,
                focusedBorderColor = ACCENT,
                unfocusedBorderColor = MUTED,
                focusedLabelColor = ACCENT,
                unfocusedLabelColor = MUTED,
                cursorColor = ACCENT,
            ),
            modifier = Modifier.fillMaxWidth(),
        )

        Spacer(Modifier.height(18.dp))
        HorizontalDivider(color = ACCENT, thickness = 1.dp)
        Spacer(Modifier.height(18.dp))

        if (previewToday != null && previewTomorrow != null) {
            Text(
                text = tracked("THIS SEED YIELDS"),
                color = ACCENT,
                fontFamily = FontFamily.Serif,
                fontSize = 11.sp,
            )
            Spacer(Modifier.height(10.dp))
            FateRow("today", previewToday)
            Spacer(Modifier.height(6.dp))
            FateRow("tomorrow", previewTomorrow)
            Spacer(Modifier.height(10.dp))
            Text(
                text = "Compare these against the desktop to confirm the two agree.",
                color = MUTED,
                fontFamily = FontFamily.Serif,
                fontStyle = FontStyle.Italic,
                fontSize = 12.sp,
                textAlign = TextAlign.Center,
            )
        } else {
            Text(
                text = "Enter a seed.",
                color = MUTED,
                fontFamily = FontFamily.Serif,
                fontSize = 13.sp,
            )
        }

        Spacer(Modifier.height(24.dp))
        TextButton(onClick = { if (dirty) onSeedChange(trimmed) }, enabled = dirty) {
            Text(
                text = tracked(if (dirty) "SAVE SEED" else "SAVED"),
                color = if (dirty) PRIMARY else MUTED,
                fontFamily = FontFamily.Serif,
                fontSize = 13.sp,
            )
        }

        Spacer(Modifier.height(4.dp))
        TextButton(onClick = onReroll) {
            Text(
                text = tracked("NEW FATE FOR TODAY"),
                color = ACCENT,
                fontFamily = FontFamily.Serif,
                fontSize = 13.sp,
            )
        }
        Text(
            text = "A local override for today only. Other devices on this seed " +
                "are unaffected, and tomorrow they agree again.",
            color = MUTED,
            fontFamily = FontFamily.Serif,
            fontStyle = FontStyle.Italic,
            fontSize = 12.sp,
            lineHeight = 18.sp,
            textAlign = TextAlign.Center,
        )

        Spacer(Modifier.height(28.dp))
        TextButton(onClick = onBack) {
            Text(
                text = tracked("BACK"),
                color = MUTED,
                fontFamily = FontFamily.Serif,
                fontSize = 13.sp,
            )
        }
    }
}

@Composable
private fun FateRow(label: String, date: LocalDate) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(
            text = label.padEnd(9),
            color = MUTED,
            fontFamily = FontFamily.Monospace,
            fontSize = 13.sp,
        )
        SelectionContainer {
            Text(
                text = date.format(DATE_FMT).uppercase(Locale.ENGLISH),
                color = PRIMARY,
                fontFamily = FontFamily.Serif,
                fontSize = 15.sp,
            )
        }
    }
}

@Preview(name = "Settings", showBackground = true, backgroundColor = 0xFF0A0A0A, heightDp = 900)
@Composable
private fun PreviewSettings() {
    SettingsScreen(
        seed = "c266cab93b264c69a5013ffdf56f2b1a",
        onSeedChange = {},
        onReroll = {},
        onBack = {},
        today = LocalDate.of(2026, 8, 29),
    )
}
