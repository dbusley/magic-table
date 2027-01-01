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
    // On a slow day GitHub needs about 180 seconds for these.
    timeout = Duration.ofSeconds(300)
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

// The download for Windows (spec 069). jpackage packs only for the system that it runs on.
val appVersion = providers.gradleProperty("appVersion")
val number = """(25[0-5]|2[0-4]\d|1?\d?\d)"""
val versionForm = Regex("""$number\.$number\.$number""")
// Marks a newer installer as an update of the one before. It must never change.
val upgradeUuid = "4b0f7e2a-9d35-4c1b-8a6e-2f71c5d0b9a4"
val windows = layout.buildDirectory.dir("windows")
val input = layout.buildDirectory.dir("windows-input")
val jpackage =
    javaToolchains
        .launcherFor(java.toolchain)
        .map { it.metadata.installationPath.file("bin/jpackage.exe").asFile.path }

val checkWindows = tasks.register("checkWindows") {
    doLast {
        if (!System.getProperty("os.name").startsWith("Windows")) {
            throw GradleException("The Windows download can only be built on Windows.")
        }
        if (!versionForm.matches(appVersion.orNull ?: "")) {
            throw GradleException("Give the version as -PappVersion=1.0.0.")
        }
    }
}

// The GPL: whoever gets the program has to be able to get its source.
val sourceNote = tasks.register("sourceNote") {
    val note = layout.buildDirectory.file("source-note/SOURCE.txt")
    val commit = providers.exec { commandLine("git", "rev-parse", "HEAD") }.standardOutput.asText
    val notices =
        zipTree(rootProject.file("runtime.zip")).matching { include("THIRD-PARTY.md") }
    outputs.file(note)
    outputs.upToDateWhen { false }
    doLast {
        val forge =
            Regex("""https://github\.com/Card-Forge/forge/tree/[0-9a-f]{40}""")
                .find(notices.singleFile.readText())
        note.get().asFile.writeText(
            "Magic Table is under GPL-3.0. Its source:\n" +
                "https://github.com/dbusley/magic-table\n" +
                "commit ${commit.get().trim()}\n\n" +
                "It contains Forge:\n${forge!!.value}\n"
        )
    }
}

// Everything that goes into the download, and nothing else. runtime.zip goes in whole.
val windowsFiles = tasks.register<Sync>("windowsFiles") {
    dependsOn(checkWindows)
    into(input)
    from(tasks.jar)
    from(configurations.runtimeClasspath)
    from(rootDir) {
        include(
            "runtime.zip",
            "viewer.html",
            "ada.svg",
            "ben.svg",
            "decks/*.txt",
            "decks/brawl/*.txt",
            "decks/commander/*.txt",
            "LICENSE",
            "THIRD-PARTY.md",
            "licenses/*.txt",
        )
    }
    from(sourceNote)
}

// What both calls of jpackage have in common. Asked when a task runs, when the version is known.
fun jpackageLine(vararg more: String) =
    listOf(jpackage.get(), "--name", "Magic Table", "--vendor", "Magic Table") +
        listOf("--app-version", appVersion.get(), "--dest", windows.get().asFile.path) + more

// The folder of the program. jlink leaves the licence files of Java in runtime/legal.
val windowsApp = tasks.register<Exec>("windowsApp") {
    dependsOn(windowsFiles)
    val main = tasks.jar.flatMap { it.archiveFileName }
    doFirst {
        // jpackage refuses a folder that is there.
        delete(windows.get().dir("Magic Table"))
        commandLine(jpackageLine(
            "--type", "app-image",
            "--input", input.get().asFile.path,
            "--main-jar", main.get(),
            "--main-class", application.mainClass.get(),
            "--arguments", "--from=\$APPDIR",
            "--win-console",
            // jpackage's own list, without the option that would take java.exe out.
            "--jlink-options",
            "--strip-debug --no-man-pages --no-header-files",
        ))
    }
}

tasks.register<Exec>("windowsInstaller") {
    dependsOn(windowsApp)
    doFirst {
        commandLine(jpackageLine(
            "--type", "exe",
            "--app-image", windows.get().dir("Magic Table").asFile.path,
            "--win-per-user-install",
            "--win-menu",
            "--win-menu-group", "Magic Table",
            "--win-shortcut",
            "--win-upgrade-uuid", upgradeUuid,
        ))
    }
    doLast {
        val made = windows.get().file("Magic Table-${appVersion.get()}.exe").asFile
        val named = windows.get().file("Magic-Table-${appVersion.get()}-windows.exe").asFile
        named.delete()
        if (!made.renameTo(named)) {
            throw GradleException("jpackage made no " + made.name + ".")
        }
    }
}
