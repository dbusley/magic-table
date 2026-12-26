---
id: "003-gradle-build"
title: "Build the Java side with Gradle"
version: 4
status: implemented
depends_on:
  - "000-baseline"
produces:
  - "settings.gradle.kts"
  - "build.gradle.kts"
  - "gradlew"
  - "gradlew.bat"
  - "gradle/wrapper/gradle-wrapper.jar"
  - "gradle/wrapper/gradle-wrapper.properties"
  - ".idea/gradle.xml"
  - "docs/adr/0004-build-java-with-gradle.md"
  - "tests/test_gradle.py"
touches:
  - "Makefile"
  - "tools/build_runtime.py"
  - "src/forge-changes.patch"
  - "stubs/org/apache/commons/lang3/Strings.java"
  - "magic-table.iml"
  - ".idea/modules.xml"
  - ".gitignore"
  - ".gitattributes"
  - "THIRD-PARTY.md"
  - "licenses/commons-lang3-NOTICE.txt"
  - "AGENT_PROTOCOL.md"
  - "INTENT.md"
  - "CLAUDE.md"
  - "README.md"
  - "docs/ARCHITECTURE.md"
---

# Spec 003: Build the Java side with Gradle

## 1. Purpose

`make java` calls `javac` by hand, and the four jars are Ubuntu builds that can only be found inside `runtime.zip`. Gradle gets the jars from Maven Central, compiles our two classes, fetches the Forge source when the archive is rebuilt, and lets IntelliJ open the project without a hand-written module file. This is for people who change the Java. Players see no difference.

## 2. Non-goals

- Building Forge with Gradle, or getting Forge from a Maven repository. It is not on Maven Central, and we patch it. We compile against the classes in `build/engine/app`. `fetchForge` only downloads the source that `tools/build_runtime.py` compiles.
- Replacing `runtime.zip`, `runtime.py` or `tools/build_runtime.py`.
- Moving the Java files, or committing a new `runtime.zip`. Spec 002 does both.
- Needing Gradle to play. `make verify` may use Gradle and Java (ADR 0005).
- A formatter plugin, or any other plugin than `java` and `idea` in the main project.
- Downloading a JDK.

## 3. Interfaces

### Gradle

Gradle 9.9.4, Kotlin DSL, a main project named `magic-table`. A second project, `app`, is described in spec 024. The wrapper is committed, with `distributionSha256Sum` set to `b2e9488498a2495d12f499d55c9a16fc48b1961ef051d384e13276e333de9f9b`.

| Task | What it does |
| --- | --- |
| `unpackEngine` | Unpacks `runtime.zip` into `build/engine` with `runtime.unpack`. `compileJava` depends on it. |
| `unpackRuntime` | Runs `python3 -c "import runtime; runtime.ready()"` in the project folder. Only `installClasses` depends on it. |
| `compileJava` | Compiles our Java with a Java 21 toolchain, `--release 21` and UTF-8, into `build/`. |
| `test` | Runs the Java tests with JUnit, against `build/engine` (spec 016). |
| `installClasses` | Copies the compiled classes over `runtime/app`. |
| `libs` | Puts exactly the jars below in `build/lib`, named without versions, such as `guava.jar`. |
| `fetchForge` | Fetches Forge's source at the pinned commit into `build/forge`. No other task depends on it. |

`fetchForge` runs git, and has no other way to download:

    git init -q build/forge
    git --git-dir=build/forge/.git fetch --depth 1 --no-tags https://github.com/Card-Forge/forge +COMMIT:refs/heads/pinned

`COMMIT` is read from the line `COMMIT = '...'` in `tools/build_runtime.py` when the task runs. That is the only place it is set. `THIRD-PARTY.md` also names it, because the licence asks where the source is, and a test keeps the two equal.

Until spec 002 moves the files, `build.gradle.kts` holds this line, and spec 002 deletes it. After that the standard `src/main/java` applies.

    sourceSets.main { java.setSrcDirs(listOf("src")) }

The `idea` plugin excludes `runtime` and `games`, as `magic-table.iml` does now.

### Jars

All from Maven Central, each with `isTransitive = false`, so nothing else comes along.

| Jar | Today | After | Why |
| --- | --- | --- | --- |
| `com.google.guava:guava` | 32.0.1-jre | 32.0.1-jre | No reason to change. |
| `com.google.guava:failureaccess` | inside Ubuntu's Guava | 1.0.1 | **New file.** Ubuntu packs this class into `guava.jar`. Maven Central does not, and without it Guava's `SettableFuture` fails to load. |
| `org.apache.commons:commons-lang3` | 3.14.0 | **3.18.0** | The version Forge asks for at our pinned commit. It has the real `Strings` and the `getIfNull` that Forge calls, so one stub and one change to Forge go away. It also fixes CVE-2025-48924, a stack overflow on very long class names. |
| `org.apache.commons:commons-text` | 1.11.0 | 1.11.0 | No reason to change. |
| `org.apache.commons:commons-math3` | 3.6.1 | 3.6.1 | No reason to change. Forge uses the same. |

The files differ from the Ubuntu builds even where the version is the same.

### Stubs

| Stub | Real library | Decision |
| --- | --- | --- |
| `org.apache.commons.lang3.Strings` | commons-lang3 3.18.0 | Replace. Delete the stub. |
| `org.jgrapht` (3 classes) | `org.jgrapht:jgrapht-core` 1.5.2 | Could be replaced. Keep the stub: the library brings more jars, for one cycle search in `GameAction`. |
| `org.tinylog` (2 classes) | `org.tinylog:tinylog-api` and `tinylog-impl` 2.7.0 | Could be replaced. Keep the stub: the real one would start writing logs. |
| `io.sentry` (2 classes) | `io.sentry:sentry` | Never. It exists to send reports over the network. |
| `forge.util.RSSReader` | Forge's own class | Never. It goes online. |

### Make and Python

    make java        # ./gradlew installClasses, then tools/sync_patch.py
    make runtime     # ./gradlew libs fetchForge, then tools/build_runtime.py build/forge
    make runtime FORGE=/path/to/forge    # ./gradlew libs, then tools/build_runtime.py /path/to/forge

`tools/build_runtime.py --lib` now defaults to `build/lib`. `JARS` gains `failureaccess.jar`. If a jar is missing it stops before exporting Forge, with `No FILE in FOLDER. Run ./gradlew libs first.`

### Rule 6 of AGENT_PROTOCOL.md

ADR 0005 changed this rule. Its text is there, under "Changes to the rules".

### Principle 6 of INTENT.md

ADR 0005 changed this principle too. Its text is in the same place.

### ADR 0004

`docs/adr/0004-build-java-with-gradle.md`, from the template. Context: the hand-run `javac` and the Ubuntu jars. Decision: Gradle compiles our Java and fetches the jars. Forge's classes still come from `runtime.zip`, and its source is fetched only to rebuild that archive. Consequences: the first build needs a network and a JDK 21, the first rebuild of the archive downloads about 260 MB, a wrapper jar is in the repository, and players are not affected. ADR 0003 stays in force.

## 4. Behavior

- `unpackRuntime` goes through `runtime.py`, never Gradle's own unzip, so the archive checks and the stamp still apply. If it fails, the build stops with its message.
- `runtime.ready()` replaces the whole `runtime/` folder when `runtime.zip` has changed. Do not build during a game or a benchmark.
- `build/engine/app` also holds the old copies of our classes. Our sources win over them.
- Only `installClasses` writes to `runtime/app`. A build in IntelliJ does not change what a game runs.
- Without a JDK 21, Gradle stops and says so. It did not find Homebrew's `openjdk@21` by itself in a trial, but worked with `JAVA_HOME` pointing at it. `README.md` says to set `JAVA_HOME`. No path from anyone's computer goes into a committed file.
- `fetchForge` does nothing, and needs no network, when `build/forge` already has the commit. It looks with `--git-dir=build/forge/.git`, because without that git would search upwards and find our own repository.
- No separate checksum is needed: git checks what it downloads against the commit hash.
- If `COMMIT` changes, the next `fetchForge` fetches the new commit into the same folder. An interrupted fetch is simply run again.
- Without git, `fetchForge` stops with `git was not found. Install it, or use FORGE=/path/to/forge.` If the fetch fails, it shows git's own message and stops with `Could not fetch Forge COMMIT from URL.` Git never waits for a password. In both cases `make runtime` stops and `runtime.zip` is unchanged.
- If the `COMMIT` line is missing, it stops with `No COMMIT in tools/build_runtime.py.`
- `make java`, `make verify`, an IntelliJ import or build, and playing never download Forge.
- With `FORGE`, nothing is fetched, and the checkout must have the commit, as today.
- `./gradlew clean` deletes `build/forge`, so the next `make runtime` downloads it again.
- Everything that tells people to clone Forge now says `make runtime`, with `FORGE` as the alternative: `THIRD-PARTY.md`, `CLAUDE.md`, `docs/ARCHITECTURE.md`, and the texts in `Makefile` and `tools/build_runtime.py`. ADR 0003 is a record and stays as it is.
- `tools/build_runtime.py` still calls the `javac` on PATH, which must be 21 or newer.
- In the patch, the change to `getIfNull` in `ComputerUtilCost.java` is removed. The other change to that file stays.
- `magic-table.iml` and `.idea/modules.xml` are deleted. `.idea/gradle.xml` links the project and uses the JDK named `21`, as `.idea/misc.xml` does.
- `.gitignore` gains `/.gradle/`, `/build/` and the files IntelliJ writes when it imports from Gradle. `.gitattributes` marks `*.jar` as binary and gives `gradlew.bat` Windows line endings.
- `THIRD-PARTY.md` lists the five jars with their Maven Central coordinates, and no longer lists the `Strings` stub. The files in `licenses/` match the new jars.
- `runtime.zip` keeps the old jars until spec 002 rebuilds it. Until then `THIRD-PARTY.md` is ahead of the archive, so `main` is not pushed in between.

## 5. Acceptance criteria

- **AC-1** `build.gradle.kts` names exactly the five shipped jars above, at those versions, and `THIRD-PARTY.md` lists the same versions. The only library for tests is JUnit (spec 016).
  Check: tests/test_gradle.py::Build.test_jars_are_pinned_and_listed
- **AC-2** `JARS` in `tools/build_runtime.py` matches the five shipped jars in `build.gradle.kts`.
  Check: tests/test_gradle.py::Build.test_archive_takes_the_same_jars
- **AC-3** The wrapper pins Gradle 9.9.4 and its checksum.
  Check: tests/test_gradle.py::Build.test_wrapper_is_pinned
- **AC-4** `make verify` starts Gradle only through `tools/java_tests.py`, and `app.py`, `play.py`, `viewer.py`, `runtime.py`, `table.py` and `seat.py` never mention Gradle.
  Check: tests/test_gradle.py::Build.test_players_do_not_need_gradle
- **AC-5** The Sentry and RSSReader stubs exist, no Sentry library is a dependency, and the `Strings` stub is gone.
  Check: tests/test_gradle.py::Build.test_stubs
- **AC-6** With a jar missing, `tools/build_runtime.py` stops with the message above.
  Check: tests/test_gradle.py::Build.test_missing_jar_is_explained
- **AC-7** `make compile shell spec test` passes without Java.
  Check: manual: run `make compile shell spec test JAVA=/nonexistent` with `JAVA_HOME` unset and the network off, and see it pass.
- **AC-8** A fresh clone compiles.
  Check: manual: clone into a new folder, set `JAVA_HOME` to a JDK 21, run `make java`, and see it unpack, compile and leave the patch up to date.
- **AC-9** The archive builds with the new jars and a game runs on it.
  Check: manual: run `./gradlew libs fetchForge`, then `python3 tools/build_runtime.py build/forge --out FILE` with FILE outside the repository. In a scratch clone, replace `runtime.zip` with FILE, run `make smoke`, and see a winner, not void.
- **AC-10** IntelliJ opens the project from Gradle.
  Check: manual: clone into a new folder, open it in IntelliJ, and build once. See `ClaudeController` without errors, and `runtime` and `games` excluded. See that there is no `build/forge`.
- **AC-11** `COMMIT` is set only in `tools/build_runtime.py`. `build.gradle.kts` and the `Makefile` hold no commit hash, and `THIRD-PARTY.md` names the same commit.
  Check: tests/test_gradle.py::Forge.test_commit_is_set_once
- **AC-12** `make -n runtime` shows `libs`, `fetchForge` and then the build on `build/forge`. With `FORGE=/some/where` it shows no `fetchForge` and builds on that folder.
  Check: tests/test_gradle.py::Forge.test_make_runtime
- **AC-13** `make -n java` and `make -n verify` do not show `fetchForge`, and no task in `build.gradle.kts` depends on it.
  Check: tests/test_gradle.py::Forge.test_nothing_else_fetches
- **AC-14** `fetchForge` fetches one commit, and then does nothing.
  Check: manual: run `./gradlew fetchForge`. See that `git --git-dir=build/forge/.git rev-list --count pinned` prints 1 and `rev-parse pinned` prints `COMMIT`. Turn the network off, run it again, and see it succeed.
- **AC-15** Without a network or without git, `fetchForge` stops with the messages above.
  Check: manual: move `build/forge` away. Run it with the network off, then with a PATH that has no git, and read the messages.

## 6. Context files

- `tools/build_runtime.py`, `runtime.py` and `Makefile`: how the Java is built and unpacked today.
- `THIRD-PARTY.md` and `stubs/`: what ships, and what stands in for what.
- `docs/adr/0003-ship-the-engine-as-one-archive.md`: the decision this keeps.

## 7. Open questions

None
