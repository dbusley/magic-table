---
id: "016-java-tests"
title: "Test the combat math in Java"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "003-gradle-build"
  - "010-pull-request-checks"
  - "015-approve-and-drop"
produces:
  - "tools/java_tests.py"
  - "tests/test_java_tests.py"
  - "src/test/java/com/dnabusleyllc/magictable/Board.java"
  - "src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/EngineTest.java"
touches:
  - "Makefile"
  - "build.gradle.kts"
  - "tools/speccheck.py"
  - ".github/workflows/verify.yml"
  - "README.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
  - "specs/000-baseline.md"
  - "specs/003-gradle-build.md"
  - "specs/010-pull-request-checks.md"
---

# Spec 016: Test the combat math in Java

## 1. Purpose

The table works out combat for the pilots (`facts`), and no automated test checks it: debt 2 in `docs/ARCHITECTURE.md`. This spec adds Java tests that set up a board and compare `facts` with an answer worked out by hand. `make verify` runs them, on GitHub too, and specs can name them as checks. It is step B of `docs/java-move.md` and uses what ADR 0005 allows. It serves `INTENT.md`: the engine does the arithmetic, so the arithmetic has to be right.

**What it waits for.** Spec 015 has to be implemented first. Both change `Makefile`, `tools/speccheck.py`, `CLAUDE.md`, `docs/ARCHITECTURE.md` and `specs/README.md`, and `make approve` and `make drop` run the gate that this spec changes. It does not wait for spec 014. That one changes `play.py`, which is not touched here. Both edit `README.md`, `CLAUDE.md`, `docs/ARCHITECTURE.md` and `specs/000-baseline.md`, in different places, so whichever is merged second may have a small text conflict.

## 2. Non-goals

- Spring, a second Gradle project, or anything else from step C on.
- Changes to `ClaudeController.java`, `Duel.java`, the patch or `runtime.zip`. If a board shows that `facts` is wrong, follow rule 8 of `AGENT_PROTOCOL.md`.
- Finding out whether `runtime.zip` is older than the source (debt 1). Our two classes are tested from the source. Forge's classes, with our changes to them, come from `runtime.zip`.
- Tests that play a whole game or call a model.
- Downloading a JDK.
- Changing how `make java`, `make runtime` or a game finds Java.
- Windows.

## 3. Interfaces

### `Makefile`

    # The gate should not take longer than this, in seconds.
    LIMIT := 30
    START := $(shell date +%s)

    verify: compile shell spec test java-test

    java-test:
    	@$(PY) tools/java_tests.py

`java-test` joins `.PHONY`, and `tools/java_tests.py` joins `SOURCES`. The recipe of `verify` prints one of these as its last line:

    verify: all good, 14 s
    verify: all good, but it took 41 s. The limit is 30 s, except for the first run in a folder.

### `tools/java_tests.py`

    WANTED = '21'

    def version(home: str) -> str:
        """JAVA_VERSION from home/release, such as '18.0.1.1'. '' if there is none."""

    def places(env: dict) -> list:
        """(where, home) for every place to look, in order. It does not say whether a JDK is there."""

    def find(found: list) -> str:
        """The first home in a list from places() that is a JDK 21, or ''."""

    def missing(found: list) -> str:
        """The message for when there is no JDK 21, for the same list."""

    def main() -> int:
        """Run the Java tests. The exit code."""

`main` runs this in the repository's folder, with `JAVA_HOME` set to the JDK it found:

    ./gradlew -q --console=plain test

### `build.gradle.kts`

| Task | What it does |
| --- | --- |
| `unpackEngine` (new) | Unpacks `runtime.zip` into `build/engine` with `runtime.unpack`, so the archive's checks and stamp apply. It makes `build/` first if needed. `compileJava` depends on it instead of on `unpackRuntime`. |
| `unpackRuntime` | As today, but only `installClasses` depends on it. |
| `test` | JUnit Platform, at most 1 GB of heap, stopped after 60 seconds. `runtime.zip` is declared as an input. `res` and `empty` are system properties that point into `build/engine`, as `Duel` expects them. |

Our sources compile against `build/engine/app` instead of `runtime/app`. In quiet mode, a failed test still prints its name, and what it expected and got (`testLogging.quiet`).

New libraries, for tests only:

    testImplementation(files("build/engine/app"))
    testImplementation(platform("org.junit:junit-bom:6.1.3"))
    testImplementation("org.junit.jupiter:junit-jupiter")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")

The `junit-bom` line sets every JUnit version. 6.1.3 is the newest stable one on 2026-12-25. JUnit is not shipped, so `THIRD-PARTY.md`, `JARS` and the `libs` task stay as they are.

### `tools/speccheck.py`

A `Check:` line can also name a Java test, as `PATH::METHOD`:

    Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::doubleStrikeCountsTwice

`PATH` starts with `src/test/java/` or `app/src/test/java/` and ends in `.java`. The second form is for step C. `has_test` keeps its signature.

### `.github/workflows/verify.yml`

After `setup-node`, the steps become:

    - uses: actions/setup-java@v6
      with:
        distribution: temurin
        java-version: '21'
    - run: node --version
    - run: ./gradlew testClasses
    - run: make verify
    - run: test ! -e runtime

### Test classes

All in the package `com.dnabusleyllc.magictable`, so they can reach `facts()`.

- `Board` is a helper without tests. It loads the card data once per run, with the same calls and arguments as `Duel.main`. It makes a two-player game, puts named cards on the battlefield or in a hand, sets life totals, the phase and the attackers, and returns what `facts` prints.
- `CombatMathTest` holds the boards.
- `EngineTest` checks which classes are tested.

## 4. Behavior

### Finding a JDK 21

`places` looks here, in this order:

1. `JAVA_HOME`.
2. `java` on the PATH, with links followed. The home is two folders up.
3. Homebrew: `/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home`, then the same under `/usr/local`.
4. macOS: `/Library/Java/JavaVirtualMachines/*/Contents/Home`, then the same under the home folder.
5. Linux: `/usr/lib/jvm/*`.

Matches of one pattern are sorted by name. Two paths that lead to the same folder, after following links, count as one Java.

- A JDK 21 has a `release` file whose `JAVA_VERSION` is `21` or starts with `21.`, and it has `bin/javac`. The first one wins. No Java is started to find out.
- **Only 21 counts, not a newer version.** The build asks Gradle for exactly 21, and 21 is the oldest version players may have.
- `/usr/libexec/java_home` is not used. On a Mac with an unlisted Homebrew JDK 21, `java_home -v 21` returned Java 18 and exit code 0.
- `JAVA`, which picks the Java for games, is not used.
- If `JAVA_HOME` is set but is not the JDK that was found, one line says so, and the run goes on: `java: JAVA_HOME is not a JDK 21, so the tests use /path/to/home`

If there is no JDK 21, the exit code is 1, Gradle is not started and `make verify` fails. This is what a computer with only Java 18 prints:

    java: make verify needs a JDK 21. Found only:
      18.0.1.1 in /Library/Java/JavaVirtualMachines/openjdk-18.0.1.1/Contents/Home (JAVA_HOME)
    Install a JDK 21, set JAVA_HOME to it and run make verify again.
    On a Mac with Homebrew:
      brew install openjdk@21
      export JAVA_HOME="$(brew --prefix openjdk@21)/libexec/openjdk.jdk/Contents/Home"
    On Ubuntu:
      sudo apt install openjdk-21-jdk

- Each Java that was found gets one line, with the first place it was found in: `JAVA_HOME`, `PATH` or `installed`. A Java 21 without `javac` is listed as `21.0.5 without javac`.
- If none was found, the first line is `java: make verify needs a JDK 21, and no Java was found.`
- The tests are never skipped for want of a JDK.

### Running the tests

- They run last, after the Python tests. A failed test makes `make verify` fail.
- Gradle runs the tests only if something they depend on has changed since they last passed: our Java, the tests, the build file or `runtime.zip`. Otherwise the last pass counts.
- The first run on a computer needs a network, for Gradle, the jars and JUnit. After that, none is needed until a version changes. Without a network, Gradle's own message is shown and `make verify` fails.
- Gradle leaves its background process running, as `make java` does today. It ends by itself after three idle hours.

### `runtime/` is never written

`make verify` never reads or writes `runtime/`, whether a game is running or not. The tests have their own copy of the engine in `build/engine`, about 165 MB. It is unpacked again only when `runtime.zip` changes. So `make verify` is safe during a game, but it uses processor time and up to 1 GB of memory for the tests. A benchmark should still have the computer to itself.

`make java` still writes to `runtime/`, so the rule not to run it during a game stays. A build in IntelliJ now unpacks `build/engine` and leaves `runtime/` alone.

`make approve` and `make drop` run `make verify` in a new temporary folder, and `/review-spec` does so in an export. Each unpacks its own `build/engine`, which adds a few seconds. All of them, and `make finish`, now need a JDK 21.

### The time limit

**`make verify` takes at most 30 seconds**, from start to finish, in a folder where it has passed before, when no benchmark is running. The first run in a folder also unpacks, compiles and perhaps downloads, and has no limit.

| Part | Time, measured on 2026-12-25 |
| --- | --- |
| The gate today | 11 s according to the owner, 20 to 23 s in three runs while other work was going on |
| Java tests, nothing changed | 0.5 s |
| Java tests, run again with a cold Gradle | 3 s for one trivial test, plus about 3 s to load the card data |
| Java tests, first run in a folder, with nothing to download | 8 s |

The Java times come from a throwaway trial with these settings, not from finished code.

- Over the limit, `make verify` still passes and says so in its last line. A busy computer must not turn a good change into a failure.
- **A builder whose change pushes the gate over the limit reports it to the owner** and does not raise `LIMIT`.
- A test that hangs is stopped: each test after 20 seconds with JUnit's `@Timeout`, which names the test, and the whole `test` task after 60 seconds.
- On GitHub, the job's limit stays at 10 minutes.

### Java tests in `make spec`

A named Java test exists if the file has a method `void METHOD()` with `@Test` on it. Other annotations, `public` and a `throws` clause are allowed. Comments and text in quotes are ignored. If `@Disabled` is anywhere in the rest of the file, no test in it counts. As today, this matters once a spec is `implemented`.

### On GitHub

`./gradlew testClasses` unpacks `build/engine` from the `runtime.zip` in the checkout, fetches Gradle and most of the jars, and compiles, so a failure there is easy to tell from a failed test. `make verify` still fetches JUnit's launcher and engine. The last step fails the job if anything has made a `runtime/` folder. Both Python versions run everything.

### Other files

- `CLAUDE.md`: the line for `make verify` says that it needs a JDK 21, and a network the first time, and that it never touches `runtime/`.
- `README.md`: the same under "Changing the code", and the IntelliJ steps name `build/engine`. Players still need no JDK 21, Gradle or JUnit.
- `docs/ARCHITECTURE.md`: a row for `tools/java_tests.py`, the new Gradle tasks and the Java tests. Debt 2 keeps only what is still not tested.
- `docs/java-move.md`, "The harness": the tests of the combat math use `build/engine`, not `runtime/`.
- `specs/README.md`: how a check names a Java test, and that GitHub also uses Java 21. Backlog item 3 is done.
- `specs/000-baseline.md`: AC-14 gets one `Check:` line for each test in `CombatMathTest`. Its manual check stays, without the sentence about the backlog. Its version goes up by one from what `main` has then.
- `specs/003-gradle-build.md`, version 3: the words "Java tests" leave the non-goals, and the rest of that line stays. The non-goals name `build/engine/app` instead of `runtime/app`. `make verify` may use Gradle and Java, and the texts of rule 6 and principle 6 point to ADR 0005. The table of tasks is brought up to date. AC-1 speaks of the five shipped jars, and names JUnit as the only library for tests. AC-2 compares `JARS` with the five shipped jars only. AC-4 says that `make verify` starts Gradle only through `tools/java_tests.py`; its second half, about the files players run, stays. AC-7 says that `make compile shell spec test` passes without Java.
- `specs/010-pull-request-checks.md`, version 3: the non-goal about Java now covers only `make smoke` and real games. The workflow, AC-1 and AC-2 match the new steps and the four actions.
- The tests behind those criteria, in `tests/test_gradle.py` and `tests/test_reviews.py`, change to match. Nothing else in them gets weaker.

## 5. Acceptance criteria

Tests of `tools/java_tests.py` use made-up folders with a `release` file. They need no Java. They replace `places`, or the file search inside it, so they never find a real JDK.

**The combat math.** "You" is the seat that asks for `facts`. Each side has 20 life unless a criterion says otherwise. In AC-1 to AC-6 and AC-9 it is your first main phase, your creatures can attack and nothing is declared: `facts` describes the attack you could make and the blocks they could make. In AC-7 and AC-8 it is the opponent's turn and the attackers are declared.

- **AC-1** You attack with Hill Giant 3/3 and Grizzly Bears 2/2 into Grizzly Bears. `facts` says 5 if nothing blocks and at least 2, that blocking Hill Giant kills only the blocker, that blocking your Grizzly Bears kills both, and that they can hit back for 2.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::oneBlockerStopsTheBiggestAttacker
- **AC-2** You attack with Wind Drake 2/2, which flies, into Hill Giant. At 2 life `facts` prints `LETHAL` with the Drake's id. At 3 life it does not.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::flyerWinsPastGroundBlocker
- **AC-3** Fencing Ace 1/1 with double strike deals 2 to an empty board.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::doubleStrikeCountsTwice
- **AC-4** Youthful Knight 2/1 with first strike, blocked by Grizzly Bears: only Grizzly Bears dies.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::firstStrikeKillsFirst
- **AC-5** Typhoid Rats 1/1 with deathtouch, blocked by Craw Wurm 6/4: both die.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::deathtouchKillsAnything
- **AC-6** Craw Wurm, blocked by Darksteel Myr 0/1, which is indestructible: nothing dies.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::indestructibleSurvives
- **AC-7** Hill Giant attacks you, and you have Grizzly Bears. Without a block you go to 17, and blocking loses Grizzly Bears and saves 3. At 3 life, `facts` says that blocking nothing kills you.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::damageWithoutABlock
- **AC-8** Boggart Brute 3/2 with menace attacks you. With one creature, `facts` offers no block. With Grizzly Bears and Hill Giant, it offers both.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::menaceNeedsTwoBlockers
- **AC-9** You have Goblin Piker 2/1, a Mountain, and Lightning Bolt in hand, and they have no creatures. At 5 life `facts` prints `WINCAST` for Lightning Bolt. At 6 life it does not.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::burnPlusAttackWins
- **AC-10** The tested `ClaudeController` was loaded from `build/classes`, not from the old copy in `build/engine`.
  Check: src/test/java/com/dnabusleyllc/magictable/EngineTest.java::testsTheSourceNotTheArchive

**The gate**

- **AC-11** With a JDK 18 in `JAVA_HOME` and a JDK 21 in a later place, `find` returns the 21, and `main` prints the line about `JAVA_HOME`. With a JDK 21 in two places, the first wins. Java 25 and a Java 21 without `javac` are passed over.
  Check: tests/test_java_tests.py::Jdk.test_finds_21
- **AC-12** `places` gives the places of section 4 in that order, and follows links from `java` on the PATH.
  Check: tests/test_java_tests.py::Jdk.test_places
- **AC-13** With only a JDK 18, `main` prints the message in section 4 with that JDK's version and path, returns 1 and does not start Gradle. With no Java it prints the other first line.
  Check: tests/test_java_tests.py::Jdk.test_only_older
- **AC-14** `main` runs the command in section 3 with `JAVA_HOME` set to the JDK it found, and returns 1 when Gradle fails.
  Check: tests/test_java_tests.py::Jdk.test_runs_gradle
- **AC-15** `make verify` runs the Java tests last. With the Python steps replaced by a stand-in, its last line gives the seconds, and names the limit when `START` is long ago. The exit code is 0 both times.
  Check: tests/test_java_tests.py::Gate.test_last_line
- **AC-16** In `build.gradle.kts`, `compileJava` depends on `unpackEngine`, and only `installClasses` depends on `unpackRuntime`. Only `installClasses` and `unpackRuntime` use the `runtime/` folder, apart from what the `idea` block excludes. `unpackEngine` names only the module `runtime` and `runtime.zip`.
  Check: tests/test_gradle.py::Build.test_tests_leave_runtime_alone
- **AC-17** The five shipped jars and the JUnit lines are exactly the ones in section 3 and spec 003, and `libs` does not take JUnit.
  Check: tests/test_gradle.py::Build.test_jars_are_pinned_and_listed
- **AC-18** For an implemented spec, `make spec` accepts a Java test that exists, under either path. It fails for a missing file, a missing method, a method without `@Test`, one that is only in a comment or in quotes, and one in a file with `@Disabled`.
  Check: tests/test_speccheck.py::Checker.test_java_checks
- **AC-19** The workflow has the steps of section 3 in that order, uses only the four actions, and still has no secrets and only `contents: read`.
  Check: tests/test_reviews.py::Workflow.test_when_and_what
  Check: tests/test_reviews.py::Workflow.test_read_only
- **AC-20** On GitHub, both jobs pass.
  Check: manual: open the pull request for this spec and read the log of both jobs. The Java tests ran, and the last step passed.
- **AC-21** `make verify` leaves a running game alone.
  Check: manual: start a game, run "touch mark", then make verify, then "find runtime -newer mark". It prints nothing, and the game ends with a winner. Delete mark.
- **AC-22** The gate keeps to its limit, and works without a network after the first run.
  Check: manual: run make verify three times on the owner's computer with no benchmark running, add an empty test to CombatMathTest.java before the third, and see at most 30 s in the last line of runs 2 and 3. Remove the empty test. Then turn the network off and see it pass.

## 6. Context files

- `docs/adr/0005-move-the-python-side-to-java.md` and `docs/java-move.md`: step B, and the section "The harness".
- `ClaudeController.java`: `facts`, `sureAttack`, `burn`, `clash` and `Lobby`. `facts` reads the spells it may cast from `offered`, which only `chooseSpellAbilityToPlay` fills. For AC-9, call that method with `facts` and `pass` waiting in the seat's queue. Set `batchTurn` to the current turn first, or the queue is dropped and the test waits forever.
- `Duel.java`: `main` has the calls that load the card data.
- `runtime.py`: `unpack` takes any archive and target. The target's parent folder must exist.
- `tests/test_gradle.py`, `tests/test_reviews.py`: tests that hold the old rules.
- `tools/finish.py`: runs `make verify`, and already treats `build` and `.gradle` as folders that can be made again.

The boards were tried on 2026-12-25 with throwaway code against the current source, and `facts` gave these answers. The Gradle settings were tried on macOS, not on Linux or GitHub.

The code changes are in five files: `Makefile`, `build.gradle.kts`, `verify.yml`, `tools/java_tests.py` and `tools/speccheck.py`.

## 7. Open questions

1. **Should `make verify` fail when it takes longer than 30 seconds?** Suggestion: no, only say so, as written. The same gate took 11 seconds in one place and 21 in another on the same day, so a hard limit would sometimes fail good work.
2. **`facts` ignores menace when you attack. When is that fixed?** With Boggart Brute 3/2 against a single Grizzly Bears, it says "at least 0" and that Grizzly Bears can block. One creature cannot block it, so the right answer is at least 3. A sure win can be missed this way. The fix changes the Java, so `runtime.zip` has to be rebuilt. Suggestion: leave it out of this spec, add it to the backlog, and fix it before step M rebuilds the archive.
