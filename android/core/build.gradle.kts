plugins {
    kotlin("jvm") version "2.2.0"
}

repositories { mavenCentral() }

dependencies {
    implementation("org.json:json:20250517")
    testImplementation(kotlin("test"))
}

kotlin {
    jvmToolchain(17)
    sourceSets.all {
        languageSettings.optIn("kotlin.ExperimentalUnsignedTypes")
    }
}

sourceSets {
    main { kotlin.srcDirs("src/main/kotlin") }
    test { kotlin.srcDirs("src/test/kotlin") }
}

tasks.test {
    useJUnitPlatform()
    testLogging {
        events("passed", "failed", "skipped")
        showStandardStreams = true
    }
    // The fixtures live at the repo root; the desktop app checks the same file.
    workingDir = rootDir.parentFile
}
