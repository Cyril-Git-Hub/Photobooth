plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.cyril.photobooth.cameraprobe"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.cyril.photobooth.cameraprobe"
        minSdk = 26
        targetSdk = 35
        versionCode = 2
        versionName = "0.2.0-dev"
    }

    signingConfigs.getByName("debug") {
        // Keep updates compatible when a build uses an isolated ANDROID_USER_HOME.
        val ownerHome = System.getenv("USERPROFILE") ?: System.getProperty("user.home")
        storeFile = file(providers.gradleProperty("photobooth.debugKeystore").orNull
            ?: "$ownerHome/.android/debug.keystore")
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
    implementation("com.google.zxing:core:3.5.3")
    testImplementation("junit:junit:4.13.2")
    val cameraX = "1.6.2"
    implementation("androidx.core:core-ktx:1.17.0")
    implementation("androidx.activity:activity-ktx:1.12.0")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.9.4")
    implementation("androidx.camera:camera-core:$cameraX")
    implementation("androidx.camera:camera-camera2:$cameraX")
    implementation("androidx.camera:camera-lifecycle:$cameraX")
    implementation("androidx.camera:camera-view:$cameraX")
    implementation("androidx.camera:camera-video:$cameraX")
}
