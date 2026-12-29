// The Spring Boot app of ADR 0005. It shows games, and plays sets of games with Forge's AI, local
// models and a person. Forge is never on its classpath, and it never talks to a model itself:
// a game runs in a process of its own, and so does each pilot of a model (ADR 0007).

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

// The one class of the table that the app compiles too. It needs nothing of Forge.
tasks.compileJava {
    source(rootProject.file("src/main/java/com/dnabusleyllc/magictable/OpenLog.java"))
}

tasks.named<JavaExec>("run") {
    workingDir = rootDir
    // The app says itself why it stopped. Gradle should not add its own error.
    isIgnoreExitValue = true
}

tasks.test {
    useJUnitPlatform()
    // For the classes that ask for it. The others run one test at a time.
    systemProperty("junit.jupiter.execution.parallel.enabled", "true")
    maxHeapSize = "512m"
    // Many tests wait for another program. A JVM for each class keeps the gate short.
    maxParallelForks = 8
    // Gradle deals the classes to the JVMs in turn, helpers too. Without this, two slow ones can share.
    include("**/*Test.class")
    timeout = Duration.ofSeconds(180)
    // The tests serve these and compare with app.py, viewer.py and play.py.
    listOf(
            "app.py",
            "viewer.py",
            "viewer.html",
            "ada.svg",
            "ben.svg",
            "play.py",
            "bench.py",
            "runtime.py",
            "pilot.py",
            "coach.py",
        )
        .forEach {
            inputs.file(rootProject.file(it))
        }
    testLogging.quiet {
        events(TestLogEvent.FAILED)
        exceptionFormat = TestExceptionFormat.FULL
    }
}
