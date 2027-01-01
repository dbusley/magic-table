---
id: "117-a-done-button-you-cannot-miss"
title: "A Done button you cannot miss"
version: 1
status: draft
depends_on:
  - "093-lands-at-a-glance"
  - "105-nothing-vanishes"
  - "116-order-for-scry-and-targets-of-modes"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "specs/README.md"
---

# Spec 117: A Done button you cannot miss

## 1. Purpose

The owner said after playing on 2027-01-01 that the Done buttons are too small and out of the way. That is so:

- `Done` looks like every other button: small, dark, with thin letters. Nothing says that it is the one that goes on.
- For blocks and attacks it stands at the far right of the strip, about 800 pixels from one's own creatures.
- For a cost, a card name and large cards it stands at the top of the window, each time at another place.

After this spec the button that finishes a choice is large, gold and always at one place, right beside the question.

## 2. Non-goals

- The buttons that pass, such as `Pass`, `End turn` and `Next`. They keep their place and size.
- Questions where a click is the answer already, such as `Yes` and `No`.
- Other words on the buttons, and what is sent.
- A key for `Done`.

## 3. Interfaces

None outside `viewer.html`.

## 4. Behavior

**Which button.** The one that sends what was picked: `Done`, and for surveil and scry the one that says what will happen, such as `Keep 1, put 1 into the graveyard`. Below it is called the main button.

**How it looks**

- It is at least 160 pixels wide and 48 high, with bold letters of 17 pixels. A long text takes two lines and is never cut.
- It is gold while it can be pressed, and dark with a thin edge while it cannot. While it cannot, a line below it says why, such as `Pick 1 more`.
- The buttons beside it, `No block`, `No attack`, `None`, `Go back`, `Attack with all` and `Start over`, stay dark, so that there is one gold button. They are at least 40 pixels high.

**Where it stands**

- In the strip in the middle of the table, directly below the question, at the left where the question begins. The buttons beside it follow at its right. It is the same place for every question: attackers, blockers, costs, cards of a large window, piles, triggers and card names.
- It never stands in the window with the choices any more. The window opens above the strip and never covers it. What the window says about the picks, such as `5 of 6`, stays there.
- It does not move while a question is open, whatever is picked.
- If the window with the choices is hidden, the button stays in sight.
- At up to 860 pixels of width it takes the whole width of the strip, with the other buttons below it. If the page is scrolled so that the strip is out of sight, the button stays at the lower edge of the screen until the choice is sent. It covers no card that can be picked: the page can be scrolled far enough.

**What stays**

- The second click of a double click does nothing (spec 073).
- `Attack with all`, the main button and `No attack` come before the creatures for the keyboard.
- With one blocker to choose, a click on a button still sends at once, and the main button is there only when a card was clicked. Its place stays free until then.
- In a low window the board gives up room before the strip cuts a button.

## 5. Acceptance criteria

- **AC-1** For attackers, blockers, a cost with a total, large cards, surveil, triggers and a card name, the main button has the same left and upper edge, at 1440x813, 1280x720 and 1024x700, before and after each pick.
  Check: tests/test_layout.py::Layout.test_one_place_for_done
- **AC-2** At these sizes and at 390x844 it is at least 160 by 48 pixels, its text is whole, also the longest one of scry, and nothing covers it. The buttons beside it are at least 40 high.
  Check: tests/test_layout.py::Layout.test_done_is_large
- **AC-3** It is the only gold button among those that act, is gold only while it can be pressed, and says why when it cannot.
  Check: tests/test_viewer.py::Seat.test_done_says_why_not
- **AC-4** At 390x844 it stays in sight while the page is scrolled from top to bottom with a question open, every card that can be picked can be clicked, and it is gone after the answer.
  Check: tests/test_layout.py::Layout.test_done_on_a_phone
- **AC-5** The ids that are sent, the double click, the order for the keyboard and `Go back` are as before, for each kind of question.
  Check: tests/test_viewer.py::Seat.test_done_sends_the_same
- **AC-6** At 1440x813 and 1280x720 no creature on the board loses its picture or its size because of this spec.
  Check: tests/test_layout.py::Layout.test_done_takes_no_board
- **AC-7** It is easy to find.
  Check: manual: block, pay a cost from the graveyard and scry 2, without looking for the button

## 6. Context files

- `viewer.html`: `build` with `acts` and `bar`, `#paying`, `#moves`, `#pass`, `#count`, and the styles of `#ask`.
- `specs/073-no-lost-attack-and-no-lost-creature.md`, `Attacking and blocking`, and `specs/101-commander-and-the-board-in-view.md`, `Small words`: `Done` stands in place of `No block` and `No attack`. Both stay true.

## 7. Open questions

1. **Below the question, or near one's own cards?** The strip lies between both sides, so below the question it is close to one's creatures and never covers the board. Nearer to the hand it would cover cards or take room from them. Suggestion: below the question.
