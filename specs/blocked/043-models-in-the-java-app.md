# Spec 043 is blocked: the code is larger than the spec allows

**Settled on 2026-12-28.** The owner raised the limit to 600 lines, kept one spec, and took the text below for a load without an answer. Version 3 of the spec has both. The rest of this note is as it was written.

## The sentence

Section 4: "Expect about 240 lines of code in five files: about 125 in `Pilots`, 75 in `Table`,
35 in `Launcher`, and a few in `viewer.html` and `app/build.gradle.kts`. That is an estimate. If it
grows past 300, stop and follow rule 8."

## What happened

A first version of the code, before any new test, is already past 300. Counted without blank lines,
comments and imports, after google-java-format:

| File | Spec | Now |
| --- | --- | --- |
| `Pilots.java` | 125 | 305 |
| `Table.java`, `Launcher.java`, `viewer.html`, `build.gradle.kts` | about 115 | about 195 added or changed |

That is about 500 in all, or about 400 if lines with only brackets do not count. Fixing what tests
find will not make it smaller. Getting under 300 would mean leaving out behaviour.

## Ways to read it

1. The limit is for the size of one review. Then the spec has to be split.
2. The limit was a check on the estimate. Then the owner can raise it and keep one spec.

## What is needed to go on

One of these from the owner:

- **A higher limit**, about 600 lines, and the spec stays whole. This is the smaller step.
- **A split.** One cut: first `Pilots.java` with `PilotsTest.java` (about 305 lines, nothing a
  player sees), then `Table`, `Launcher`, the page, the stand-in and the other tests (about 200).

And an answer to this, which the spec does not give:

- When `pilot.py load` ends without a line, or cannot be started, what does `error` say? The code
  now has `Python could not load the model. The window that Magic Table runs in says why.`

## What is changed already

The code compiles. It is not finished and has had no review.

- `Pilots.java`: new, the whole class of section 3.
- `Table.java`: `Player` takes `local:`, `with`, `feed`, keys, pilots, the files of a game.
- `Launcher.java`: the second constructor, `models` and `nomodel`, the pilot check, loading, the
  time limit, the end of a set after a lost server.
- `viewer.html`: the `span` in `#nomodel`.
- `app/build.gradle.kts` and `tests/test_gradle.py`: `pilot.py` is an input of the tests.

Not done: `PilotsTest.java`, the stand-in `Duel.java`, every new check, the older tests,
`README.md`, the two docs, `specs/README.md`, specs 031 and 037.

`./gradlew :app:test` has 74 of 81 tests passing. The 7 that fail expect what this spec changes:
`/options` without `nomodel` (in a test folder there is no `pilot.py`), the old message for a
pilot, and that `local:tiny` is refused. `tests/test_viewer.py` and `tests/test_gradle.py` pass.
No model, real or stand-in, has played.
