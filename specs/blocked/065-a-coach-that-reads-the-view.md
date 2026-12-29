# Spec 065 is blocked: the code is larger than the spec allows

## The sentence

Section 4: "Expect about 270 lines of code, nearly all in `coach.py`. If it grows past 300, stop and
follow rule 8."

## What happened

A first version of `coach.py`, before any test, is 396 lines. Counted without blank lines and
comment lines. Without docstrings too it is 379. `ruff` was not at hand, so it is not formatted
yet, and the number may change a little.

| Part of `coach.py` | Lines |
| --- | --- |
| Imports, the instructions and the fixed texts | 19 |
| `text`: the view as the table prints it | 130 |
| `seat`, `messages`, `alone` and `advise` | 148 |
| `measured` | 40 |
| `load`, `ask` and the end when stdin closes | 59 |

The other changes of the spec are not counted and not made. They are a few lines.

`text` is what the estimate most likely missed. It is `SeatText.java` again, which is about as long,
and no Python file had it.

## The ways to read it, and ways on

1. The limit is for the size the owner is willing to review. Raise it for this spec, to about 420.
2. Split the spec: `text` and its test first (about 150 lines in one file), then the rest (about
   250 lines).
3. Keep 300 lines. That takes about 100 lines out of a file with no spare part that was found.
   It would mean dense code, or dropping something the spec asks for.

The first is the simplest. Spec 043 met the same case and the owner raised its limit.

## What is needed to go on

The owner's choice, and for the first two a new version of the spec.

## What the spec does not say, found on the way

The owner may want to settle these in the same change.

- **The board at a `choose` or `order` question.** `SeatText.java` writes no board there, because a
  pilot remembers the last one. The coach has no memory. Without a board it cannot see what a target
  is for, and it finds no X but 0. The draft writes the board for these too, once the turn is 1 or
  more. Everything else is as `SeatText.java` writes it.
- **Power and toughness of a card in hand.** `view.cards` has cost, type, text and colors. So the
  rules text that the coach reads says no size for a creature that is not on the battlefield. A
  pilot reads it. The draft does as the spec says.

## What is changed

- `coach.py`: the draft. It has **no tests**. Checked only this: on the views of random games,
  1032 of them, `text` gave the lines of the transcript, apart from the board named above, and 1026
  of them made a menu without an error. No model and no stand-in was asked, and `load` and `ask`
  were never run.
- Nothing else. `tests/coach_views.json`, `tests/test_coach.py`, `Makefile`,
  `app/build.gradle.kts`, `tests/test_gradle.py` and the two documents are as on `main`.
