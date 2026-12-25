// Compiles our two classes against the engine in runtime/. Players never need this.

import java.io.ByteArrayOutputStream
import javax.inject.Inject

plugins {
    java
    idea
}

repositories { mavenCentral() }

dependencies {
    implementation("com.google.guava:guava:32.0.1-jre") { isTransitive = false }
    implementation("com.google.guava:failureaccess:1.0.1") { isTransitive = false }
    implementation("org.apache.commons:commons-lang3:3.18.0") { isTransitive = false }
    implementation("org.apache.commons:commons-text:1.11.0") { isTransitive = false }
    implementation("org.apache.commons:commons-math3:3.6.1") { isTransitive = false }
    // Forge's classes. Our own old copies are in there too, and the sources win over them.
    compileOnly(files("runtime/app"))
}

java { toolchain { languageVersion = JavaLanguageVersion.of(21) } }

sourceSets.main { java.setSrcDirs(listOf("src")) }

idea { module { excludeDirs.addAll(files("runtime", "games")) } }

// runtime.py does the unpacking, so its checks and its stamp apply here too.
val unpackRuntime = tasks.register<Exec>("unpackRuntime") {
    commandLine("python3", "-c", "import runtime; runtime.ready()")
    workingDir = layout.projectDirectory.asFile
}

tasks.compileJava {
    dependsOn(unpackRuntime)
    options.release = 21
    options.encoding = "UTF-8"
    options.isWarnings = false
}

tasks.register<Copy>("installClasses") {
    description = "Copies our compiled classes over runtime/app."
    from(tasks.compileJava.flatMap { it.destinationDirectory })
    into("runtime/app")
    doNotTrackState("runtime/app belongs to runtime.py")
}

tasks.register<Sync>("libs") {
    description = "Puts the jars in build/lib, named without versions."
    from(configurations.runtimeClasspath)
    into(layout.buildDirectory.dir("lib"))
    rename("(.+?)-\\d.*\\.jar", "$1.jar")
}

abstract class FetchForge : DefaultTask() {
    @get:Inject abstract val exec: ExecOperations

    @get:Internal abstract val script: RegularFileProperty

    @get:Internal abstract val target: DirectoryProperty

    @TaskAction
    fun fetch() {
        val commit =
            Regex("(?m)^COMMIT = '([0-9a-f]{40})'")
                .find(script.get().asFile.readText())
                ?.groupValues
                ?.get(1) ?: throw GradleException("No COMMIT in tools/build_runtime.py.")
        val url = "https://github.com/Card-Forge/forge"
        val folder = target.get().asFile
        // Named outright, or git would search upwards and find our own repository.
        val repo = "--git-dir=${folder.resolve(".git")}"
        if (git(quiet = true, repo, "cat-file", "-e", "$commit^{commit}") == 0) return
        git(quiet = false, "init", "-q", folder.path)
        val refspec = "+$commit:refs/heads/pinned"
        if (git(quiet = false, repo, "fetch", "--depth", "1", "--no-tags", url, refspec) != 0) {
            throw GradleException("Could not fetch Forge $commit from $url.")
        }
    }

    private fun git(quiet: Boolean, vararg args: String): Int =
        try {
            exec
                .exec {
                    commandLine("git", *args)
                    // Never wait for a password. An empty helper also keeps git from asking one.
                    environment("GIT_TERMINAL_PROMPT", "0")
                    environment("GIT_ASKPASS", "")
                    isIgnoreExitValue = true
                    if (quiet) errorOutput = ByteArrayOutputStream()
                }
                .exitValue
        } catch (e: Exception) {
            throw GradleException("git was not found. Install it, or use FORGE=/path/to/forge.", e)
        }
}

tasks.register<FetchForge>("fetchForge") {
    description = "Fetches Forge's source at the pinned commit into build/forge."
    script = layout.projectDirectory.file("tools/build_runtime.py")
    target = layout.buildDirectory.dir("forge")
}
