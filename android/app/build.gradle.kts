import org.gradle.api.DefaultTask
import org.gradle.api.file.ConfigurableFileCollection
import org.gradle.api.file.DirectoryProperty
import org.gradle.api.tasks.InputFiles
import org.gradle.api.tasks.OutputDirectory
import org.gradle.api.tasks.TaskAction

plugins {
    // AGP 9 has built-in Kotlin support; applying kotlin("android") as well
    // fails with a duplicate "kotlin" extension.
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
}

/**
 * Copies the files shared with the desktop app into the APK's assets.
 *
 * quotes.json and fate_fixtures.json are deliberately not duplicated here:
 * both implementations read the same files, so the daily entries and the
 * fate contract cannot drift apart.
 */
abstract class CopySharedAssets : DefaultTask() {
    @get:InputFiles abstract val sources: ConfigurableFileCollection
    @get:OutputDirectory abstract val outputDir: DirectoryProperty

    @TaskAction
    fun copy() {
        val out = outputDir.get().asFile
        out.mkdirs()
        sources.files.forEach { it.copyTo(out.resolve(it.name), overwrite = true) }
    }
}

val repoRoot = rootProject.projectDir.parentFile

val copySharedAssets = tasks.register<CopySharedAssets>("copySharedAssets") {
    sources.from(repoRoot.resolve("quotes.json"), repoRoot.resolve("fate_fixtures.json"))
}

android {
    namespace = "com.bloodwurm.mementomori"
    compileSdk = 37

    defaultConfig {
        applicationId = "com.bloodwurm.mementomori"
        minSdk = 26              // java.time available without desugaring
        targetSdk = 37
        versionCode = 1
        versionName = "1.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
    }

    lint {
        // assembleDebug compiles happily against a modern compileSdk and then
        // crashes at runtime on older devices, which is exactly how the
        // Java 9 Duration methods got in. Make NewApi a build failure.
        abortOnError = true
        warningsAsErrors = false
        checkReleaseBuilds = true
        error += listOf("NewApi", "InlinedApi")
    }
}

androidComponents {
    onVariants { variant ->
        // The sanctioned way to contribute generated files: AGP wires the task
        // dependency itself, so the assets can never be stale.
        variant.sources.assets?.addGeneratedSourceDirectory(
            copySharedAssets, CopySharedAssets::outputDir
        )
    }
}

dependencies {
    implementation(project(":core"))

    implementation(platform("androidx.compose:compose-bom:2025.09.00"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.material3:material3")
    // Renders @Preview composables in Android Studio's design pane, so the
    // screen can be inspected without a device or emulator.
    implementation("androidx.compose.ui:ui-tooling-preview")
    debugImplementation("androidx.compose.ui:ui-tooling")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")

    testImplementation(kotlin("test"))
}
