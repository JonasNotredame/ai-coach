import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}
val signingPath = System.getenv("AI_COACH_SIGNING_PROPERTIES")
val signing = signingPath?.let { path ->
    val file = file(path).canonicalFile
    require(!file.path.startsWith(rootProject.projectDir.resolve("../..").canonicalPath + "/")) {
        "Signing credentials must be outside the shared repository."
    }
    Properties().apply { file.inputStream().use { load(it) } }
}
android {
    namespace = "io.aicoach.health"
    compileSdk = 36
    defaultConfig {
        applicationId = "io.aicoach.health"
        minSdk = 28
        targetSdk = 36
        versionCode = 1
        versionName = "1.0"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    signingConfigs {
        if (signing != null) create("privateRelease") {
            storeFile = file(signing.getProperty("storeFile"))
            storeType = "PKCS12"
            storePassword = signing.getProperty("storePassword")
            keyAlias = signing.getProperty("keyAlias")
            keyPassword = signing.getProperty("keyPassword")
        }
    }
    buildTypes {
        release {
            isDebuggable = false
            if (signing != null) signingConfig = signingConfigs.getByName("privateRelease")
        }
    }
}
dependencies {
    implementation("androidx.activity:activity-ktx:1.10.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.9.0")
    implementation("androidx.health.connect:connect-client:1.1.0")
    implementation("androidx.work:work-runtime-ktx:2.10.1")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.1")
    testImplementation("junit:junit:4.13.2")
}
