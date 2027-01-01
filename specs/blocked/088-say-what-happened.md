# 088 is blocked on one file that it does not list

## The sentence that is the problem

Section 4: "The line for a fizzled spell also reaches the seat of a model and of a Claude agent, because they get the lines that `OpenLog` lets through."

A seat does not get every line that `OpenLog` lets through. `ClaudeController.printLog` drops every `Resolve Stack` line before it asks `OpenLog`. So changing `OpenLog.open` alone changes nothing that a seat, a person's page or a model is told.

## What is needed

One change in `src/main/java/com/dnabusleyllc/magictable/ClaudeController.java`, in `printLog`: take `Resolve Stack|` out of the pattern, so that `OpenLog` decides. With it, `make java` also changes `src/forge-changes.patch`. Neither file is in `touches`.

Tried and undone: with that one change, the root Java tests pass, `aFizzledSpellIsTold` included. Without it, that test fails.

## Ways to read it

1. Add both files to `touches` and make the change. This is what the spec's behaviour needs.
2. Leave the fizzled spell out of this spec (the row, AC-3 and that part of AC-6).

## What is already changed on the branch

- `viewer.html`: every other row of section 4, and the words for the fizzled line.
- `OpenLog.java`: the new form.
- Tests for AC-1 to AC-9 and AC-11 (`tests/test_viewer.py`, `PersonTest`, `FriendTest`, `SeatViewTest`).

## What is not done yet

AC-10 (`tests/test_layout.py`), `docs/ARCHITECTURE.md`, `specs/README.md`, `make java`, `runtime.zip`, `make verify`.
