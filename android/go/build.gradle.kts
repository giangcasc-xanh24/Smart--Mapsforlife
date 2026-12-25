import java.io.File

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// "Xanh24 Go!": app cho mọi người, mở xanh24.com như một ứng dụng. Số phiên bản riêng (VERSION_GO), chung số build CI và khoá ký với các app khác.
val baseVersion = File(rootDir, "VERSION_GO").readText().trim()
val runNumber = (System.getenv("GITHUB_RUN_NUMBER") ?: "0").toInt()
val serverUrl = System.getenv("X24_SERVER_URL") ?: "https://www.xanh24.com"

android {
    namespace = "com.xanh24.go.app"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.xanh24.go.app"
        minSdk = 24
        targetSdk = 34 // Android 16 chỉ cho tự cập nhật không hỏi khi app nhắm từ 34 trở lên; mức này tăng theo từng đời Android
        versionCode = 1000 + runNumber
        versionName = if (runNumber > 0) "$baseVersion.$runNumber" else baseVersion
        buildConfigField("String", "SERVER_URL", "\"$serverUrl\"")
        ndk { abiFilters += listOf("armeabi-v7a", "arm64-v8a") }
    }

    signingConfigs {
        fun env(name: String): String? = System.getenv(name)?.takeIf { it.isNotEmpty() }
        val ks = env("X24_KEYSTORE_FILE")
        if (ks != null && File(ks).exists()) {
            create("release") {
                storeFile = File(ks)
                storePassword = env("X24_KEYSTORE_PASSWORD")
                keyAlias = env("X24_KEY_ALIAS") ?: "xanh24-go-kiosk"
                keyPassword = env("X24_KEY_PASSWORD") ?: env("X24_KEYSTORE_PASSWORD")
                enableV1Signing = true
                enableV2Signing = true
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = signingConfigs.findByName("release")
        }
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
        }
    }

    sourceSets["main"].java.srcDir("../chung/kotlin") // phần dùng chung giữa các app
    buildFeatures { buildConfig = true }
    packaging { jniLibs { useLegacyPackaging = true } } // nén thư viện nghe trong APK cho nhẹ lúc tải

    lint {
        abortOnError = false
        checkReleaseBuilds = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("androidx.webkit:webkit:1.12.1") // kênh tin nhắn chỉ mở cho xanh24.com
    implementation("com.alphacephei:vosk-android:0.3.75@aar") // nghe "Mai ơi" ngay trên máy; mô hình tải sau, lúc người dùng bật
    implementation("net.java.dev.jna:jna:5.18.1@aar")
    testImplementation("junit:junit:4.13.2")
}
