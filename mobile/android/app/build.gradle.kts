plugins {
    id("com.android.application")
}

android {
    namespace = "io.archsonde.mobile"
    compileSdk = 37
    defaultConfig {
        applicationId = "io.archsonde.mobile"
        minSdk = 23
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0-alpha"
    }
}

dependencies {
    implementation("com.flyfishxu:kadb:2.1.5")
}
