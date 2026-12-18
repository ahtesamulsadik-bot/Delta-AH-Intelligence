plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

val deltaKeystorePath = System.getenv("DELTA_ANDROID_KEYSTORE_PATH")
val deltaKeystorePassword = System.getenv("DELTA_ANDROID_KEYSTORE_PASSWORD")
val deltaKeyAlias = System.getenv("DELTA_ANDROID_KEY_ALIAS")
val deltaKeyPassword = System.getenv("DELTA_ANDROID_KEY_PASSWORD")
val deltaReleaseSigningReady = listOf(
    deltaKeystorePath, deltaKeystorePassword, deltaKeyAlias, deltaKeyPassword
).all { !it.isNullOrBlank() }

android {
    namespace = "com.ah.delta"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.ah.delta"
        minSdk = 26
        targetSdk = 35
        versionCode = 2
        versionName = "0.2.0"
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

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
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
