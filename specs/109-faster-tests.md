---
id: "109-faster-tests"
title: "Faster tests, on GitHub and on the Mac"
version: 1
status: draft
depends_on:
  - "010-pull-request-checks"
  - "016-java-tests"
  - "032-faster-checks"
  - "054-more-time-for-the-java-tests"
produces: []
touches:
  - ".github/workflows/verify.yml"
  - "Makefile"
  - "tests/test_reviews.py"
  - "tests/test_gradle.py"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "docs/ARCHITECTURE.md"
  - "specs/010-pull-request-checks.md"
  - "specs/README.md"
---

# Spec 109: Faster tests, on GitHub and on the Mac

## 1. Purpose

Every build, every review and every merge waits for the tests, and they grow with each spec. On 1 January 2027 `make verify` took between 292 and 521 seconds on GitHub, and a run there was stopped at a time limit although no test had failed. This spec lets GitHub do independent parts at the same time, and makes the slowest Java tests do their own independent parts at the same time. No test and no check is dropped. It serves "Few parts" in `INTENT.md`: nothing new to install, and playing needs none of it.

What was measured on 1 January 2027:

- **On GitHub** each of the two jobs runs everything, one after the other: the Python tests in 112 to 207 seconds, then the Java tests in about 165 to 275. The two jobs differ only in their version of Python.
- **On the owner's Mac** the app's 225 Java tests add up to 660 seconds, and they already run side by side. `LauncherTest.startsAFormat` alone takes 31 seconds, because it plays 17 stand-in games one after the other. Three classes with that test were done after 46 seconds, so the one test is two thirds of the wait.
- **Tried, and no gain:** starting the tests' Java programs with the quick compiler and the simplest memory cleaner. One start of the app needs half the work with it (0.6 instead of 1.1 seconds of computing), but the three classes took 45 seconds instead of 46. The tests wait, they do not compute.

## 2. Non-goals

- Dropping, skipping, merging or weakening a test, or choosing tests by what changed.
- Another order or another meaning of `make verify`. It stays the gate, with all its steps, on every computer.
- Changing a time limit. The app's Java tests keep 300 seconds, the table's own 180, and each GitHub job 15 minutes.
- Settings for Java in the tests. They were tried, see above.
- Changing the stand-in `Duel`, or the app itself.
- Repeating a test that failed, or caches beside the one of Gradle that is there.

## 3. Interfaces

**`Makefile`**: one new target, in `.PHONY` too. `verify` keeps its steps and their order.

    # All of make verify but the Java tests. GitHub runs those in a job of their own.
    verify-python: compile shell spec test

**`.github/workflows/verify.yml`**: two jobs in the place of one. `name`, `on` and `permissions` stay.

| Job | Runs on | Steps after `actions/checkout@v7` |
|---|---|---|
| `python` | Python 3.9 and 3.13, as today with `fail-fast: false` | `actions/setup-python@v7`, `actions/setup-node@v7`, `node --version`, `make verify-python`, `test ! -e runtime` |
| `java` | Python 3.9 and Java 21 | `actions/setup-python@v7`, `actions/setup-java@v6` as today, `./gradlew testClasses`, `make java-test`, `test ! -e runtime` |

Both jobs have `runs-on: ubuntu-24.04`, `timeout-minutes: 15` and `persist-credentials: false`. Neither waits for the other, so there is no `needs`. A pull request then shows three checks: `python (3.9)`, `python (3.13)` and `java`.

**The Java tests** get no new public name. No test gets another name, because specs name them in their `Check:` lines.

## 4. Behavior

**GitHub.** A pull request or a push to `main` starts all three jobs at once. If one fails, the others still run to their end. The run is green only if all three are. With the times above, the longest should take 4 to 6 minutes, where it was 6 to 10.

**What is no longer run twice.** The Java tests run once, with Python 3.9. Some of their classes start Python programs, such as `SameAsPythonTest` and `CoachTest`, and these are no longer run with 3.13 on GitHub. The Python tests go on testing those programs with both versions, and everybody with a newer Python runs them together in `make verify`.

**The slow Java tests.** These three do their parts at the same time, at most four at once. Each part has a folder and a launcher or table of its own, so that none reads the files of another:

| Test | Parts |
|---|---|
| `LauncherTest.startsAFormat` | the five sets of decks, each with its three seats in turn, and the set of two games |
| `TableTest.playsAnOwnDeck` | the game from the page, and the three from the command line |
| `TableTest.saysHowAGameEnded` | each of its games |

- Every `assert` of today stays, with the same values.
- If a part fails, the test fails with the message of that part, and the message says which part it was. The other parts are ended, and no program of theirs is left.
- A port that is taken is tried again for that part, as `with(...)` does today.
- These parts do not replace what runs on `System.out`: a test that takes the output for itself keeps its lock.

**Only if it helps.** The builder measures `./gradlew :app:test --rerun` three times before and three times after, on the same computer with nothing else running. If the middle one of the three is not at least 15% shorter, the change to the Java tests is taken out again, and the pull request says so with the numbers. The jobs on GitHub stay in any case.

## 5. Acceptance criteria

- **AC-1** The workflow has the two jobs of section 3 with exactly these steps, limits and versions, no `needs`, `if`, `continue-on-error`, `include` or `exclude`, and only the four actions of today.
  Check: tests/test_reviews.py::Workflow.test_when_and_what
- **AC-2** The workflow can still only read, and uses no secret.
  Check: tests/test_reviews.py::Workflow.test_read_only
- **AC-3** `make verify` is `compile shell spec test java-test`, and `verify-python` is the same without `java-test`. Together the two jobs run every step of `make verify`: a step that is added to `verify` and to neither job makes this test fail.
  Check: tests/test_reviews.py::Workflow.test_jobs_run_all_of_verify
- **AC-4** The three tests still check all they did. Each fails when one of its parts has a wrong value, and the message names that part.
  Check: manual: for each part change one expected value, see that the test fails and names the part, and change it back. Count the asserts before and after.
- **AC-5** After one of the three tests has failed, none of its programs is left.
  Check: manual: make one part fail, then see in the list of processes that no stand-in of the test runs after ten seconds.
- **AC-6** The times are in the pull request: the app's Java tests before and after, three times each, and the three jobs of its own run on GitHub beside the last five runs on `main`.
  Check: manual: read the pull request.
- **AC-7** `docs/ARCHITECTURE.md` says what the three jobs run, and spec 010 has the new workflow, one version up.
  Check: manual: read the diff of both files.

## 6. Context files

- `.github/workflows/verify.yml`, `Makefile` and `tests/test_reviews.py`: what runs today, and what holds it.
- `tests/test_download.py`, near line 190: it compares the actions of the other workflow with those of this one.
- `LauncherTest.with(...)` and `TableTest.refusedGameSaysWhy`: a folder for each try, and parts that already run side by side.
- `app/build.gradle.kts`: eight Java programs for the test classes, and classes that run their tests side by side.

## 7. Open questions

1. **Which Python for the one Java job?** Today the Java tests run with both versions. Once is enough to test Java, but some classes start Python programs. Suggestion: 3.9, the oldest that we promise. It is where something new in a program would fail first.
2. **Should the change to the three slow tests stay only if it saves at least 15%?** It makes them a little harder to read. My measurement says that one test holds up the rest, but not how much is saved. Suggestion: yes, and otherwise leave them as they are.
