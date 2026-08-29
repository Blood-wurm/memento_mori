package com.bloodwurm.mementomori

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Divider
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.delay
import java.time.Duration
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale

// The desktop palette, kept identical so the two feel like one thing.
private val BG = Color(0xFF0A0A0A)
private val PRIMARY = Color(0xFFE3DAC9)   // bone
private val ACCENT = Color(0xFF8B1A1A)    // muted red
private val QUOTE = Color(0xFFB0A898)     // warm grey
private val MUTED = Color(0xFFAD927B)     // dim taupe

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { TodayScreen() }
    }
}

/** Letter-spacing by hand, as the desktop does, so headings read the same. */
private fun tracked(s: String): String = s.toCharArray().joinToString(" ")

@Composable
private fun TodayScreen() {
    val context = LocalContext.current
    val settings = remember { Settings(context) }

    // The day is state: a session left open past midnight must roll over to
    // the new fate and quote rather than sit on yesterday's.
    var today by remember { mutableStateOf(LocalDate.now()) }
    var now by remember { mutableStateOf(LocalDateTime.now()) }
    var fate by remember { mutableStateOf(settings.fateFor(today)) }

    LaunchedEffect(Unit) {
        while (true) {
            now = LocalDateTime.now()
            val current = now.toLocalDate()
            if (!current.isEqual(today)) {
                today = current
                fate = settings.fateFor(current)
            }
            // Tick on the second, so the display never drifts from the clock.
            delay(1000L - (System.currentTimeMillis() % 1000L))
        }
    }

    val quote = remember(today) { Quotes.forDay(context, today) }
    val deathAt = remember(fate) { fate.atStartOfDay() }
    val past = remember(now, deathAt) { now.isAfter(deathAt) }
    val d = remember(now, deathAt) { Duration.between(now, deathAt).abs() }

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
            days = d.toDays(),
            hours = d.toHoursPart().toLong(),
            minutes = d.toMinutesPart().toLong(),
            seconds = d.toSecondsPart().toLong(),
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
        Divider(color = ACCENT, thickness = 1.dp)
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
            Divider(color = MUTED, thickness = 1.dp, modifier = Modifier.padding(horizontal = 40.dp))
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
        Text(
            text = tracked("MEMENTO MORI"),
            color = ACCENT,
            fontFamily = FontFamily.Serif,
            fontSize = 11.sp,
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
