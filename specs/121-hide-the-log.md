---
id: "121-hide-the-log"
title: "Hide the log, and give its room to the board"
version: 1
status: draft
depends_on:
  - "111-both-commanders-in-sight"
  - "117-a-done-button-you-cannot-miss"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "specs/README.md"
---

# Spec 121: Hide the log, and give its room to the board

## 1. Purpose

The column at the right takes 340 of 1440 pixels. The owner wants to hide and show it, to get that width back, above all for Commander with four players (spec 119). It helps in every game.

## 2. Non-goals

- A column whose width can be dragged.
- Windows of up to 860 pixels. There the log stands below the board and takes no width.

## 3. Interfaces

None outside `viewer.html`.

## 4. Behavior

- At the top of the column is a button `Hide the log`. Then the column is gone, and the board, the strip and the hand take the whole width. A slim button `Show the log` stands at the right edge of the header. It is at the same place whether the log is there or not.
- The key `L` does the same while no text field has the focus.
- What is chosen stays for this browser, also after a reload and in the next game. If the browser refuses to keep it, it holds until the page is closed.
- **Nothing important is lost.** While the log is hidden, the line in the strip, `Since your last action: ...`, is there as today, and a click on it opens the whole list over the board at the right until the next click or Escape. It covers no button of the strip.
- The two large commanders of spec 111 go with the column. Their line in the bar says where each one is, and pointing at it shows the card.
- `What Forge decides for you`, the coach's advice and messages of errors do not stand in the column, or move to the strip while it is hidden, so that none is missed.
- Hiding and showing keeps the question, all picks, and how far the log was scrolled.

## 5. Acceptance criteria

- **AC-1** The button and the key hide and show the column, both ways, with a question open and half answered. Picks and scrolling stay.
  Check: tests/test_viewer.py::Page.test_hide_the_log
- **AC-2** It is kept over a reload, and works when the browser keeps nothing.
  Check: tests/test_viewer.py::Page.test_the_log_stays_hidden
- **AC-3** At 1440x813, 1280x720 and 1024x700 the board is as wide as the window without the column, nothing is cut or covered, and the button does not move.
  Check: tests/test_layout.py::Layout.test_the_board_takes_the_room
- **AC-4** With the log hidden the list of the last action opens and closes, the advice of the coach and every kind of error are in sight.
  Check: tests/test_viewer.py::Seat.test_nothing_is_missed_without_the_log
- **AC-5** At 390x844 the page is as before.
  Check: tests/test_layout.py::Layout.test_the_log_on_a_phone
- **AC-6** `L` in the box for a card name writes an L.
  Check: tests/test_viewer.py::Seat.test_l_is_a_letter

## 6. Context files

- `viewer.html`: the style of `body` and `aside`, `newest`, `#since`, and where the sound setting is kept.

About 90 lines of code.

## 7. Open questions

1. **Hidden or shown at the start of the first game for four?** Three boards side by side need the width more than two do. Suggestion: shown, as in every game, until you hide it once. A page that hides things by itself leaves new players without the log.
