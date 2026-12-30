# Spec 066 is blocked: the code is larger than the spec allows

## The sentence

Section 4: "Expect about 290 lines of code in five files: 150 in `Coach`, 80 in `Table`, 35 in
`Launcher`, 15 in `Pilots` and 10 in `Web`. If it grows past 300, stop and follow rule 8."

## What happened

A first version of the code, before any new test, is past 300. It compiles. Counted as added lines
without blank lines, comments and imports, after google-java-format:

| File | Spec | Now |
| --- | --- | --- |
| `Coach.java` | 150 | 215 |
| `Table.java` | 80 | 186 |
| `Launcher.java` | 35 | 34 |
| `Pilots.java` | 15 | 16 |
| `Web.java` | 10 | 5 |

That is about 456 in all, or about 372 if lines with only brackets do not count. `Table.java` is
more than twice the estimate. About half of it is the saved game: the entry of a decision, what
"followed" means, and the fields of the summary and the replay.

## Ways to read it

1. The limit is for the size of one review. Then the spec has to be split.
2. The limit was a check on the estimate. Then the owner can raise it and keep one spec.

## What is needed to go on

One of these from the owner:

- **A higher limit**, about 550 lines, and the spec stays whole. This is the smaller step.
- **A split.** One cut: first the coach during a game (`Coach`, `Pilots`, `Launcher`, `Web` and the
  part of `Table` that asks and shows it, about 350 lines, still over 300), then the saved game
  (about 110 lines). To get the first part under 300 it has to be cut once more.

Two more things the spec does not say. The code does what is written here:

- **What the table saves of the advice.** `answered()` returns nothing and `shown` has no seconds,
  so `Table` cannot learn what section 3 saves. The code adds one package method to `Coach`,
  `ObjectNode known()`, which is not in "Classes".
- **A `load` that ends without a line, or cannot be started.** The table of failures says for
  `coach.py` that "It is asked again at the next question", and for a model that cannot be loaded
  "until it is turned on again". The code takes the second for every failed `load`.

## What is already changed

On the branch, in a commit of its own, not pushed: `Coach.java` (new), `Table.java`,
`Launcher.java`, `Pilots.java` and `Web.java`. None of it is tested: no test was written or run, and
`make verify` was not run. `CoachTest.java`, the tests in the other files, `docs/ARCHITECTURE.md`
and `specs/README.md` are not started.

Old tests will need a change when the work goes on: `GET /options` has the new last field `coach`,
and some tests list its fields.
