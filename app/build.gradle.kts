// The Spring Boot app of ADR 0005. It shows the finished games. Forge is never on its classpath.

import java.time.Duration
import org.gradle.api.tasks.testing.logging.TestExceptionFormat
import org.gradle.api.tasks.testing.logging.TestLogEvent

plugins { application }

repositories { mavenCentral() }

dependencies {
    implementation(platform("org.springframework.boot:spring-boot-dependencies:4.2.1"))
    implementation("org.springframework.boot:spring-boot-starter-webmvc")
    testImplementation(platform("org.junit:junit-bom:6.1.3"))
    testImplementation("org.junit.jupiter:junit-jupiter")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}

java { toolchain { languageVersion = JavaLanguageVersion.of(21) } }

application { mainClass = "com.dnabusleyllc.magictable.app.ViewerApp" }

tasks.withType<JavaCompile>().configureEach {
    options.release = 21
    options.encoding = "UTF-8"
}

tasks.named<JavaExec>("run") {
    workingDir = rootDir
    // The app says itself why it stopped. Gradle should not add its own error.
    isIgnoreExitValue = true
}

tasks.test {
    useJUnitPlatform()
    maxHeapSize = "512m"
    timeout = Duration.ofSeconds(60)
    // The tests serve these and compare with viewer.py.
    listOf("viewer.py", "viewer.html", "ada.svg", "ben.svg").forEach {
        inputs.file(rootProject.file(it))
    }
    testLogging.quiet {
        events(TestLogEvent.FAILED)
        exceptionFormat = TestExceptionFormat.FULL
    }
}
