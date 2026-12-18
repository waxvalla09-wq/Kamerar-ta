import java.net.URI

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.kamerarota.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.kamerarota.app"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "1.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            // Kişisel kullanım: release APK'yı da debug anahtarıyla imzala ki doğrudan kurulabilsin.
            signingConfig = signingConfigs.getByName("debug")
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

// Harita (Leaflet) ve HLS oynatıcı (hls.js) kütüphanelerini derleme sırasında assets içine indirir.
// İndirilemezse uygulama bunları çalışırken CDN'den yükler.
val webLibs = mapOf(
    "leaflet.js" to "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js",
    "leaflet.css" to "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",
    "hls.min.js" to "https://cdn.jsdelivr.net/npm/hls.js@1/dist/hls.min.js"
)
val webLibDir = file("src/main/assets/www/lib")

val downloadWebLibs by tasks.registering {
    doLast {
        webLibDir.mkdirs()
        webLibs.forEach { (name, url) ->
            val f = File(webLibDir, name)
            if (!f.exists() || f.length() == 0L) {
                try {
                    URI(url).toURL().openStream().use { input ->
                        f.outputStream().use { input.copyTo(it) }
                    }
                    println("Indirildi: $name")
                } catch (e: Exception) {
                    f.delete()
                    println("UYARI: $name indirilemedi (${e.message}). Uygulama CDN'den yukleyecek.")
                }
            }
        }
    }
}

tasks.matching { it.name == "preBuild" }.configureEach {
    dependsOn(downloadWebLibs)
}
