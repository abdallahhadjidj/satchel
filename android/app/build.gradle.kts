import java.util.Properties

plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

// Phones are arm64. The emulator needs: ./gradlew assembleDebug -Pabi=x86_64
val abi = (findProperty("abi") as String?) ?: "arm64-v8a"

// The signing key lives outside the repository; without it only debug builds work.
val signing = Properties().apply {
    val file = File(System.getenv("SATCHEL_SIGNING") ?: "${System.getProperty("user.home")}/Android/satchel/signing.properties")
    if (file.exists()) file.inputStream().use { load(it) }
}

android {
    namespace = "io.github.abdallahhadjidj.satchel"
    compileSdk = 36

    defaultConfig {
        applicationId = "io.github.abdallahhadjidj.satchel"
        minSdk = 24
        targetSdk = 36
        versionCode = 22
        versionName = "1.15"
        ndk { abiFilters += abi }
    }

    // Lint needs a large download of its own, so it is run separately: ./gradlew lintDebug
    lint { checkReleaseBuilds = false }

    if (signing.isNotEmpty()) {
        signingConfigs.create("release") {
            storeFile = file(signing.getProperty("storeFile"))
            storePassword = signing.getProperty("password")
            keyAlias = signing.getProperty("alias") ?: "satchel"
            keyPassword = signing.getProperty("password")
        }
        buildTypes.getByName("release").signingConfig = signingConfigs.getByName("release")
    }
}

chaquopy {
    defaultConfig {
        version = "3.14"
        pip { install("-r", "../../requirements.txt") }
    }
    // The Python package shared by every version of Satchel.
    sourceSets.getByName("main") { srcDir("../../src") }
}
