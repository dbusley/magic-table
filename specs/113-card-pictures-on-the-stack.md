---
id: "113-card-pictures-on-the-stack"
title: "Card pictures on the stack"
version: 1
status: draft
depends_on:
  - "056-card-pictures"
  - "095-see-what-you-choose"
  - "105-nothing-vanishes"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "specs/README.md"
---

# Spec 113: Card pictures on the stack

## 1. Purpose

A spell on the stack is a small label such as `Opt by Ada`. An ability has a picture of 26 by 36 pixels since spec 095, a spell has none. But the top of the stack is what a player has to answer, and many players know a card by its picture. The owner asked for it on 2027-01-01, while playing.

After this spec the top of the stack shows its card, large enough to know it at a glance, and what lies below has a small picture. This serves "follow what is happening and why" in `INTENT.md`.

## 2. Non-goals

- A window of its own for the stack, or a picture over the board.
- A higher strip. The board, the hand and the three buttons keep their size.
- What the entries say: names, targets, modes, the note about ward and the count `2 more` stay as they are.
- New data from the table or the app.

## 3. Interfaces

None new. Everything is in `viewer.html`. Each `.st` with a name takes part in `withPictures`.

## 4. Behavior

- **The top entry** has the picture of its card at the left, whole, and the text beside it. At 1240 pixels of width and more it is about 72 by 100 pixels, which is the height of the strip. In narrower windows it is as high as the room for the stack allows, and never below 26 by 36.
- **The entries below** have a picture of 26 by 36, spells like abilities.
- **Spells and abilities stay apart** as spec 095 has it: a spell in its gold frame, an ability with the mark at its left. An ability shows the card that it comes from.
- The picture is never cut, faded, turned or colored, and nothing lies on it. Gold frames, marks and the tag `Coach` stand beside it or around the entry.
- Pointing at an entry shows the large card with its text, as today. So does reaching it with the keyboard.
- A spell or ability that can be chosen as a target is clicked as today, also on its picture.
- A spell that is face down has no picture and no name, for either player.
- **Nothing jumps.** The room for the picture is there from the moment the entry appears. If the picture comes a moment later, no text and no button moves.
- **With pictures off, or none for this card,** the stack looks as today, without an empty space.
- The same for who watches, for a friend, and in a replay. There the strip is lower while no question is open, and the picture is small.

**When room is short.** What is most important keeps its room in this order: the name and targets of the top entry, its modes or what it does, the picture at its large size, and the entries below. So with long modes the picture of the top entry gets smaller first, down to 26 by 36.

## 5. Acceptance criteria

- **AC-1** A spell and an ability at the top, and two entries below them, have their pictures in the right sizes. A face-down spell has none, in the live game, for a friend and in a replay.
  Check: tests/test_viewer.py::Page.test_pictures_on_the_stack
- **AC-2** With pictures off, and for a card without one, the entries are as before this spec.
  Check: tests/test_viewer.py::Page.test_a_stack_without_pictures
- **AC-3** At 1440x813, 1280x720, 1024x700 and 390x844 the strip, the board, the hand and the three buttons have the same size and place as without pictures, with one entry and with four, with two modes, and with the note about ward.
  Check: tests/test_layout.py::Layout.test_stack_pictures_take_no_room
- **AC-4** When a picture arrives late, nothing in the strip moves.
  Check: tests/test_layout.py::Layout.test_a_late_picture_moves_nothing
- **AC-5** The picture is whole and nothing lies on it, also on an entry that can be chosen and one with the tag `Coach`.
  Check: tests/test_layout.py::Layout.test_nothing_lies_on_a_stack_picture
- **AC-6** A click on the picture of an entry that can be chosen chooses it, and pointing at it shows the card.
  Check: tests/test_viewer.py::Seat.test_a_stack_picture_is_clicked
- **AC-7** It helps.
  Check: manual: a game with pictures on and a few counterspells

## 6. Context files

- `viewer.html`: where `f.stack` is drawn, `stacks`, `withPictures`, `pictures` and `picture`, and the styles of `#mid`, `.list`, `.st` and `.st.ab`.
- `specs/056-card-pictures.md`: a picture is shown whole, and nothing lies on it.
- `specs/095-see-what-you-choose.md`, sections on the stack, and `tests/test_layout.py::test_the_top_of_the_stack_is_seen`.

## 7. Open questions

1. **How large?** 72 by 100 pixels is what fits into the strip. Art and name can be made out, the rules text cannot. Larger would need a higher strip, which takes room from the board, or a window over the board. Suggestion: what fits into the strip, and pointing at it shows the large card.
