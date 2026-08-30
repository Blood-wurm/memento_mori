package com.bloodwurm.mementomori

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.activity.compose.BackHandler
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.delay
import java.time.Duration
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.abs

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { App() }
    }
}

/**
 * Two screens is not worth a navigation library, so this is a plain state
 * toggle. `revision` is bumped whenever settings change, which is what makes
 * the Today screen recompute its fate after a new seed is saved.
 */
@Composable
fun App() {
    val context = LocalContext.current
    val settings = remember { Settings(context) }

    var showSettings by remember { mutableStateOf(false) }
    var revision by remember { mutableIntStateOf(0) }

    if (showSettings) {
        BackHandler { showSettings = false }
        SettingsScreen(
            seed = remember(revision) { settings.seed },
            onSeedChange = { settings.seed = it; revision++ },
            onReroll = { settings.reroll(LocalDate.now()); revision++ },
            onBack = { showSettings = false },
            today = LocalDate.now(),
        )
    } else {
        TodayScreen(settings = settings, revision = revision) { showSettings = true }
    }
}

/**
 * Stateful wrapper: owns the clock and the asset lookup.
 *
 * Rendering lives in [TodayContent] so it can be previewed in the IDE with
 * sample data, without a device or the real assets.
 */
@Composable
fun TodayScreen(settings: Settings, revision: Int, onOpenSettings: () -> Unit) {
    val context = LocalContext.current

    // The day is state: a session left open past midnight must roll over to
    // the new fate and quote rather than sit on yesterday's.
    var today by remember { mutableStateOf(LocalDate.now()) }
    var now by remember { mutableStateOf(LocalDateTime.now()) }

    // Keyed on revision so saving a seed, or rerolling, redraws immediately.
    val fate = remember(today, revision) { settings.fateFor(today) }

    LaunchedEffect(Unit) {
        while (true) {
            now = LocalDateTime.now()
            val current = now.toLocalDate()
            if (!current.isEqual(today)) today = current
            // Tick on the second, so the display never drifts from the clock.
            delay(1000L - (System.currentTimeMillis() % 1000L))
        }
    }

    TodayContent(
        fate = fate,
        now = now,
        quote = remember(today) { Quotes.forDay(context, today) },
        onOpenSettings = onOpenSettings,
    )
}

@Composable
fun TodayContent(
    fate: LocalDate,
    now: LocalDateTime,
    quote: Quote,
    onOpenSettings: () -> Unit = {},
) {
    val deathAt = remember(fate) { fate.atStartOfDay() }
    val past = now.isAfter(deathAt)

    // Split the interval by hand rather than with Duration.toHoursPart() and
    // friends. Those are Java 9 methods that need API 31 on Android: they
    // compile happily against a modern compileSdk and then crash at runtime
    // on anything older, and minSdk here is 26. The lint gate in
    // build.gradle.kts now fails the build on that, but the arithmetic is
    // clearer anyway and matches format_duration() in the desktop app.
    val total = abs(Duration.between(now, deathAt).seconds)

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
            text = tracked(if (past) "BORROWED TIME." else "REMEMBER. YOU MUST DIE."),
            color = if (past) ACCENT else PRIMARY,
            fontFamily = FontFamily.Serif,
            fontSize = 15.sp,
            textAlign = TextAlign.Center,
        )

        Spacer(Modifier.height(18.dp))
        Countdown(
            days = total / 86_400,
            hours = (total % 86_400) / 3_600,
            minutes = (total % 3_600) / 60,
            seconds = total % 60,
        )

        Spacer(Modifier.height(14.dp))
        Text(
            text = fate.format(DateTimeFormatter.ofPattern("MMM dd, yyyy", Locale.ENGLISH))
                .uppercase(Locale.ENGLISH),
            color = PRIMARY,
            fontFamily = FontFamily.Serif,
            fontSize = 14.sp,
        )

        Spacer(Modifier.height(14.dp))
        HorizontalDivider(color = ACCENT, thickness = 1.dp)
        Spacer(Modifier.height(14.dp))

        if (quote.title.isNotEmpty()) {
            Text(
                text = tracked(quote.title.uppercase(Locale.ENGLISH)),
                color = ACCENT,
                fontFamily = FontFamily.Serif,
                fontSize = 11.sp,
                textAlign = TextAlign.Center,
            )
            Spacer(Modifier.height(10.dp))
        }

        Text(
            text = quote.text,
            color = QUOTE,
            fontFamily = FontFamily.Serif,
            fontStyle = FontStyle.Italic,
            fontSize = 15.sp,
            lineHeight = 23.sp,
            textAlign = TextAlign.Center,
        )

        if (quote.author.isNotEmpty()) {
            Spacer(Modifier.height(12.dp))
            Text(
                text = "— ${quote.author}",
                color = MUTED,
                fontFamily = FontFamily.Serif,
                fontSize = 13.sp,
                textAlign = TextAlign.Center,
            )
        }

        if (quote.reflection.isNotEmpty()) {
            Spacer(Modifier.height(18.dp))
            HorizontalDivider(
                color = MUTED,
                thickness = 1.dp,
                modifier = Modifier.padding(horizontal = 40.dp),
            )
            Spacer(Modifier.height(18.dp))
            Text(
                text = quote.reflection,
                color = QUOTE,
                fontFamily = FontFamily.Serif,
                fontStyle = FontStyle.Italic,
                fontSize = 14.sp,
                lineHeight = 22.sp,
                textAlign = TextAlign.Center,
            )
        }

        Spacer(Modifier.height(26.dp))
        // The footer is the way into settings: the design has no chrome to
        // hang an icon on, and this element is always at the end of the
        // scroll where a deliberate tap is easy and an accidental one is not.
        Text(
            text = tracked("MEMENTO MORI"),
            color = ACCENT,
            fontFamily = FontFamily.Serif,
            fontSize = 11.sp,
            modifier = Modifier.clickable(onClick = onOpenSettings),
        )
        Spacer(Modifier.height(6.dp))
        Text(
            text = "tap for settings",
            color = MUTED.copy(alpha = 0.5f),
            fontFamily = FontFamily.Serif,
            fontStyle = FontStyle.Italic,
            fontSize = 10.sp,
        )
    }
}

@Composable
private fun Countdown(days: Long, hours: Long, minutes: Long, seconds: Long) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceEvenly,
    ) {
        Cell(days.toString().padStart(4, '0'), "d")
        Cell(hours.toString().padStart(2, '0'), "h")
        Cell(minutes.toString().padStart(2, '0'), "m")
        Cell(seconds.toString().padStart(2, '0'), "s")
    }
}

@Composable
private fun Cell(value: String, unit: String) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Text(
            text = value,
            color = PRIMARY,
            fontFamily = FontFamily.Serif,
            fontSize = 34.sp,
        )
        Text(
            text = unit,
            color = ACCENT,
            fontFamily = FontFamily.Serif,
            fontSize = 11.sp,
        )
    }
}

// ── IDE previews ───────────────────────────────────────────────────────
// These render in Android Studio's design pane with no device or emulator.
// The sample entry is the real August 28 text, so the preview shows a
// realistic amount of prose rather than a flattering short one.

private val SAMPLE = Quote(
    title = "The Opulent Stoic",
    text = "The founder of the universe, who assigned to us the laws of life, " +
        "provided that we should live well, but not in luxury.",
    author = "Seneca, Moral Letters, 119.15b",
    reflection = "Even in his own time, Seneca was criticized for preaching Stoic " +
        "virtues while accumulating one of the largest fortunes in Rome. His critics' " +
        "derisive nickname for him was \"The Opulent Stoic.\"\n\nSeneca's response to " +
        "this criticism is pretty simple: he might have wealth, but he wasn't dependent " +
        "on it or addicted to it.",
)

@Preview(name = "Today", showBackground = true, backgroundColor = 0xFF0A0A0A, heightDp = 900)
@Composable
private fun PreviewToday() {
    TodayContent(
        fate = LocalDate.of(2051, 6, 18),
        now = LocalDateTime.of(2026, 8, 29, 11, 18, 23),
        quote = SAMPLE,
    )
}

@Preview(name = "Borrowed time", showBackground = true, backgroundColor = 0xFF0A0A0A, heightDp = 900)
@Composable
private fun PreviewPast() {
    TodayContent(
        fate = LocalDate.of(2019, 7, 23),
        now = LocalDateTime.of(2026, 8, 29, 11, 18, 23),
        quote = SAMPLE,
    )
}

@Preview(name = "No reflection", showBackground = true, backgroundColor = 0xFF0A0A0A, heightDp = 500)
@Composable
private fun PreviewMinimal() {
    TodayContent(
        fate = LocalDate.of(2036, 1, 11),
        now = LocalDateTime.of(2026, 8, 29, 11, 18, 23),
        quote = Quote.FALLBACK,
    )
}
