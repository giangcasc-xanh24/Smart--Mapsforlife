import java.io.File

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// Phiên bản: VERSION (vd 0.1.0) + số lần build của CI (GITHUB_RUN_NUMBER) → luôn tăng, màn hình tự cập nhật được.
val baseVersion = File(rootDir, "VERSION").readText().trim()
// Xanh24 Go! SB có số phiên bản riêng (VERSION_SB), cùng số build CI nên vẫn luôn tăng
val sbVersion = File(rootDir, "VERSION_SB").readText().trim()
val runNumber = (System.getenv("GITHUB_RUN_NUMBER") ?: "0").toInt()
val serverUrl = System.getenv("X24_SERVER_URL") ?: "https://www.xanh24.com"

android {
    namespace = "com.xanh24.go.kiosk"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.xanh24.go.kiosk"
        minSdk = 24          // Android 7 trở lên: chạy được trên Android box cũ; tối ưu cho LCD Android 11
        targetSdk = 33
        versionCode = 1000 + runNumber
        versionName = if (runNumber > 0) "$baseVersion.$runNumber" else baseVersion
        buildConfigField("String", "SERVER_URL", "\"$serverUrl\"")
    }

    // Hai ứng dụng riêng, cùng mã nguồn và cùng khoá ký:
    //  - lcd: "Xanh24 Go! Kiosk" cho màn cảm ứng (bản đồ Maps for Life + quảng cáo chế độ chờ)
    //  - led: "Xanh24 Go! Kiosk LED" cho Android box của màn LED ngoài trời (chỉ phát quảng cáo, điều khiển bằng remote)
    flavorDimensions += "screen"
    productFlavors {
        create("lcd") {
            dimension = "screen"
            applicationId = "com.xanh24.go.kiosk"
            buildConfigField("String", "PROFILE", "\"lcd\"")
            buildConfigField("String", "APP_ID", "\"go-kiosk\"")
            resValue("string", "app_name", "Xanh24 Go! Kiosk")
        }
        create("led") {
            dimension = "screen"
            applicationId = "com.xanh24.go.kiosk.led"
            buildConfigField("String", "PROFILE", "\"led\"")
            buildConfigField("String", "APP_ID", "\"go-kiosk-led\"")
            resValue("string", "app_name", "Xanh24 Go! Kiosk LED")
        }
        //  - sb: "Xanh24 Go! SB" cho kiosk cảm ứng tại toà nhà văn phòng (Smart Building): trang /sb/kiosk/ trong WebView
        create("sb") {
            dimension = "screen"
            applicationId = "com.xanh24.go.sb"
            versionName = if (runNumber > 0) "$sbVersion.$runNumber" else sbVersion
            buildConfigField("String", "PROFILE", "\"sb\"")
            buildConfigField("String", "APP_ID", "\"go-sb\"")
            resValue("string", "app_name", "Xanh24 Go! SB")
        }
    }

    signingConfigs {
        // Khoá ký phát hành lấy từ GitHub Secrets (không bao giờ nằm trong repo). Xem android/README.md.
        // Secret chưa tạo vẫn được GitHub truyền vào dưới dạng chuỗi rỗng → coi như không có.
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
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = signingConfigs.findByName("release")
        }
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
        }
    }

    buildFeatures { buildConfig = true }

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
    // Cố ý không dùng thư viện ngoài ở giai đoạn 1: ít phụ thuộc, ít bề mặt tấn công, APK nhỏ.
}
