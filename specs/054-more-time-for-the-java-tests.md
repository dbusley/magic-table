---
id: "054-more-time-for-the-java-tests"
title: "More time for the Java tests"
version: 1
status: implemented
depends_on:
  - "016-java-tests"
  - "024-finished-games-in-java"
produces: []
touches:
  - "build.gradle.kts"
  - "app/build.gradle.kts"
  - "tests/test_gradle.py"
  - "specs/016-java-tests.md"
  - "specs/024-finished-games-in-java.md"
---

# Spec 054: More time for the Java tests

## 1. Purpose

Gradle stops each of the two Java `test` tasks after 60 seconds. GitHub's computers are sometimes too slow for that, so `make verify` fails there although no test does. This spec raises both limits to 180 seconds. It serves "measuring every step" in `INTENT.md`: a red cross should mean that something is wrong.

## 2. Non-goals

- Changing any `@Timeout` in a test, or adding one.
- Making the tests faster, dropping or splitting any, or running more of them at a time.
- Trying a failed run again.
- A different limit on GitHub than on the owner's computer.
- Changing `LIMIT` in the `Makefile`, or the 10 minutes in `.github/workflows/verify.yml`.

## 3. Interfaces

In `tasks.test` of `build.gradle.kts` and of `app/build.gradle.kts`, this line replaces the one with 60:

    timeout = Duration.ofSeconds(180)

Two specs say what is true after this one. Each goes one version up, and nothing else in them changes.

| Spec | Where | Today | After |
| --- | --- | --- | --- |
| 016 | the table under "`build.gradle.kts`", row `test` | `stopped after 60 seconds` | `stopped after 180 seconds` |
| 016 | "The time limit" | `the whole `test` task after 60 seconds` | `the whole `test` task after 180 seconds` |
| 024 | the table of tasks, row `test` | `stopped after 60 seconds` | `stopped after 180 seconds` |

## 4. Behavior

- Each task has its own 180 seconds. A task that goes over still fails, and `make verify` with it. Gradle says `Timeout has been exceeded`, as today.
- A test that hangs is still stopped by its own `@Timeout`, 20 seconds for most classes, which names the test. The limit of the task is for what that does not catch. Such a hang now takes up to two minutes longer to show.
- `make verify` still says so when it takes more than 30 seconds, and a builder still reports that to the owner.

**What was seen on GitHub on 2026-12-28.** In the six newest failed runs, seven jobs ended with `Timeout has been exceeded`. It was the main project's `test` each time, and no log names a failed test. The limit cut those runs short, so they do not show how long the tests needed. In the 16 jobs of the eight newest runs that passed, both tasks together took 75 to 116 seconds. The limit of `app/` was not reached, and is raised so that both stay the same.

**The job's 10 minutes are still enough.** Everything but the Java tests took at most 155 seconds in the jobs that timed out. With 180 seconds for each task, that makes less than 9 minutes.

## 5. Acceptance criteria

- **AC-1** `tasks.test` in each of the two build files sets `timeout` once, to 180 seconds, and neither file sets a `timeout` anywhere else.
  Check: tests/test_gradle.py::JavaTests.test_time_limit
- **AC-2** No test's own limit changed.
  Check: manual: run "git diff origin/main -- src/test app/src/test" on the branch and see that it prints nothing.
- **AC-3** Specs 016 and 024 say 180 seconds in the three places of section 3, and each is one version up.
  Check: manual: read the diff of specs/, and run "grep -n '60 seconds' specs/016-java-tests.md specs/024-finished-games-in-java.md". It prints nothing.
- **AC-4** On GitHub, both jobs pass.
  Check: manual: open the pull request for this spec and see that both jobs are green.

## 6. Context files

- `build.gradle.kts` and `app/build.gradle.kts`: `tasks.test` in each.
- `tests/test_gradle.py`: `blocks` finds the `tasks.test` block. The new class `JavaTests` has the one new test, which fails before the change.
- Specs 016 and 024, at the places in section 3.

Expect two changed lines of code.

## 7. Open questions

None
