pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

// core is deliberately plain Kotlin/JVM with no Android dependency, so the
// fate derivation can be verified with only a JDK: `gradle :core:test` needs
// no SDK, emulator or device.
rootProject.name = "memento-mori"

include(":core")
include(":app")
