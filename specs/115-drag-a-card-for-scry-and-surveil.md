---
id: "115-drag-a-card-for-scry-and-surveil"
title: "Scry and surveil: put a card where it goes"
version: 1
status: draft
depends_on:
  - "095-see-what-you-choose"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "specs/README.md"
---

# Spec 115: Scry and surveil: put a card where it goes

## 1. Purpose

Since spec 095 scry and surveil show two piles, `Keep on top` and `Graveyard` or `Bottom of the library`. All cards begin on top, and a click on one sends it to the other pile. The owner said after playing with it on 2027-01-01 that it looks better, and that this click is still a little weird: a click on a card feels like choosing it, not like sending it away. Spec 095 wanted to remove just that, and did it only halfway.

After this spec one drags a card to where it goes, or clicks the empty place there. It serves "start a game from the browser" in `INTENT.md` for people who know cards, not our page.

## 2. Non-goals

- The order of the cards that stay on top. They stay in the order in which they lie, as today.
- Dragging anywhere else, such as from the hand to the board.
- Dragging with a finger. There the page scrolls by the same movement. Two taps do it.
- Other questions in the large window, and what is sent to the table.

## 3. Interfaces

None new outside `viewer.html`. The answer that is sent is the same as today: the cards of the right pile.

## 4. Behavior

**The empty place.** A pile without cards shows an empty box with a dashed edge, as large as a card, with `Put a card here`. A pile with cards has the same box at its end if there is room for it beside the cards. If there is none, the free area of the pile does the same as the box.

**With the mouse or a pen**

- A card is dragged to the other pile. It follows the mouse, its old place stays free, and the pile below it is lit. Dropped there, it stays there. Dropped anywhere else, or with Escape, it goes back.
- A movement of less than 6 pixels is a click and no drag.

**With clicks, taps and the keyboard**

- A click on a card picks it up: it gets the gold edge, and the box in the other pile says `Put Opt here`. A second click on it, or Escape, puts it down again. Nothing has moved until then.
- A click on the box, or on the free area of that pile, moves the card that was picked up.
- If there is only one card in question, it need not be picked up: a click on the box moves it.
- If nothing is picked up and there are several cards, a click on the box moves nothing and says `Click a card first, or drag it here.`
- Cards and boxes can be reached with Tab and used with Enter and the space bar. After a move the focus is on the card in its new place.

**What stays**

- All cards begin in `Keep on top`, and the button at the top says what will happen, such as `Keep 1, put 1 into the graveyard`. Nothing is sent before it is pressed.
- `The first one is drawn first`, the numbers of both piles, and the order on top.
- What the coach suggests is taken over as today.
- Pointing at a card shows it large. Not while a card is dragged.
- For a screen reader each card says where it is, and the box says which card it would take.

**When something goes wrong.** If the question ends while a card is dragged, because the game is stopped or the table goes on, the card is gone with the window and nothing is sent. If the browser breaks off the drag, the card goes back.

## 5. Acceptance criteria

- **AC-1** A card is dragged from one pile to the other and back. What is sent are exactly the cards of the right pile. Dropped outside, or with Escape, nothing has changed.
  Check: tests/test_viewer.py::Seat.test_drag_between_piles
- **AC-2** A click on a card moves nothing and picks it up. Then a click on the box, and on the free area, moves it. A second click puts it down.
  Check: tests/test_viewer.py::Seat.test_pick_up_and_put_down
- **AC-3** With one card a click on the box alone moves it. With several and none picked up it moves nothing and says why.
  Check: tests/test_viewer.py::Seat.test_the_empty_place
- **AC-4** All of it with the keyboard alone, with the focus where it belongs, and what a screen reader is told.
  Check: tests/test_viewer.py::Seat.test_piles_with_the_keyboard
- **AC-5** What the coach suggested is taken over, and the words on the button are right after every move.
  Check: tests/test_viewer.py::Seat.test_two_piles
- **AC-6** With 1, 2, 3 and 5 cards at 1440x813, 1024x700 and 390x844 the box is as large as a card where it stands, both piles are in the window, and no card changes its size when another one is moved.
  Check: tests/test_layout.py::Layout.test_room_for_an_empty_place
- **AC-7** A question that ends during a drag leaves nothing behind, and the next question works.
  Check: tests/test_viewer.py::Seat.test_a_drag_that_is_cut_off
- **AC-8** It feels right.
  Check: manual: surveil 1, surveil 2 and scry 2 in a game, with dragging and with clicks

## 6. Context files

- `viewer.html`: `piles`, `piled2`, `keeping`, `face`, `build`, and the styles `.piles` and `.pile2`.
- `specs/095-see-what-you-choose.md`, `Surveil and scry`. This spec changes its sentence `A click moves a card to the other pile and back.`

## 7. Open questions

1. **Should a click on a card still move it?** It is the fastest way, but it is the one that felt weird. Suggestion: no. A click picks the card up, and with a single card one click on the empty box is enough, so nothing gets slower there.
