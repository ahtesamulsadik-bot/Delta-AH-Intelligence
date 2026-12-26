plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("com.chaquo.python")
}

val deltaKeystorePath = System.getenv("DELTA_ANDROID_KEYSTORE_PATH")
val deltaKeystorePassword = System.getenv("DELTA_ANDROID_KEYSTORE_PASSWORD")
val deltaKeyAlias = System.getenv("DELTA_ANDROID_KEY_ALIAS")
val deltaKeyPassword = System.getenv("DELTA_ANDROID_KEY_PASSWORD")
val deltaReleaseSigningReady = listOf(
    deltaKeystorePath, deltaKeystorePassword, deltaKeyAlias, deltaKeyPassword
).all { !it.isNullOrBlank() }

chaquopy {
    defaultConfig {
        // Python 3.11 retains 32-bit ARM support for older Android phones.
        version = "3.11"
    }
    sourceSets {
        getByName("main") {
            // Package only Delta backend modules, identity manifest and Android bootstrap.
            srcDir(rootProject.file("../"))
            include(
                "core/**/*.py",
                "config/delta.identity.json",
                "delta_android_bootstrap.py",
                "scripts/**/*.py",
                "schemas/**/*.json",
            )
        }
    }
}

android {
    namespace = "com.ah.delta"
    compileSdk = 35

    defaultConfig {
        externalNativeBuild { cmake { arguments += "-DCMAKE_BUILD_TYPE=Release" } }
        applicationId = "com.ah.delta"
        minSdk = 26
        targetSdk = 35
        versionCode = 2
        versionName = "0.2.1"
        ndk {
            abiFilters += listOf("armeabi-v7a")
        }
    }

    signingConfigs {
        if (deltaReleaseSigningReady) {
            create("release") {
                storeFile = file(requireNotNull(deltaKeystorePath))
                storePassword = requireNotNull(deltaKeystorePassword)
                keyAlias = requireNotNull(deltaKeyAlias)
                keyPassword = requireNotNull(deltaKeyPassword)
            }
        }
    }

    buildTypes {
        getByName("release") {
            isMinifyEnabled = false
            if (deltaReleaseSigningReady) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
    }

    buildFeatures {
        compose = true
    }

    externalNativeBuild {
        cmake {
            path = file("src/main/cpp/CMakeLists.txt")
            version = "3.22.1"
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    // Pure-Java Argon2id v1.3 implementation for encrypted portable backups on Android.
    implementation("org.bouncycastle:bcprov-jdk18on:1.80")
    implementation("androidx.documentfile:documentfile:1.0.1")
    implementation(platform("androidx.compose:compose-bom:2024.12.01"))
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    debugImplementation("androidx.compose.ui:ui-tooling")
}
