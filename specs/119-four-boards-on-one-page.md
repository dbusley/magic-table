---
id: "119-four-boards-on-one-page"
title: "Commander for four: the page"
version: 1
status: draft
depends_on:
  - "111-both-commanders-in-sight"
  - "117-a-done-button-you-cannot-miss"
  - "118-four-at-the-table"
  - "121-hide-the-log"
produces:
  - "cleo.svg"
  - "dan.svg"
touches:
  - "viewer.html"
  - "app/build.gradle.kts"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 119: Commander for four: the page

## 1. Purpose

The page for the games of spec 118. The owner saw a sketch on 2027-01-01 and agreed with its direction: one's own board large, the three opponents small across the top, and the strip with the question in between.

## 2. Non-goals

- The menu and the links. That is spec 120.
- Any change to the page of a game with two players.
- Arrows between attackers and defenders, a chat, and names that players choose.
- The chance to win. It knows one opponent, so it is not shown with more.

## 3. Interfaces

In `viewer.html`, between `// pure:start` and `// pure:end`:

    // The opponents of the reader in turn order, for the small boards. Who only watches has the first seat as their own
    function around(players, me)

`/cleo.svg` and `/dan.svg` are served like the two faces there are, on both ports, and are in the download. Each holds the same four looks as `ada.svg` (spec 100): as at the start, `#worried`, `#beaten` and `#skeleton`.

## 4. Behavior

### The three small boards

- They stand side by side across the top, in turn order: on the left the one who plays after you.
- Each has the life, the name, the number of cards in hand and library, the graveyard and the exile to open, the commander, the creatures and other permanents, and the lands as tiles.
- The commander stands first, with a gold edge, its cost while it is in the command zone, and the commander damage between the two of you: `you dealt 8 of 21`, `hit you for 4 of 21`. Damage between two others is at the mouse.
- Cards on a small board have their name, and power and toughness. Pictures are for the large board. Pointing at a card shows it large, as everywhere.
- If a board has more than fits, equal cards stand once with a number, then the board scrolls. It never pushes another one.
- The player whose turn it is has the purple frame.
- A player who is out stays at their place, grey, with `Out on turn 45`.

### The two new faces

- Cleo is a black mage and Dan a green mage, on the owner's word. They are drawn in the style of Ada and Ben, and can be told apart from them and from each other at 30 pixels, also without color: by hair and outline.
- Their looks follow the life and the commander damage by the rules of spec 100. With up to three commanders that hit one player, the worst one counts.
- The drawings of all four looks were made on 2027-01-01 and shown to the owner. Whoever starts the builder hands them over.

### One of them large

- A click on a player's name makes that board take the whole width at the top, with the other two as one line each below it. A second click, or Escape, goes back.
- It does not change by itself, but in two cases: while you choose blockers the attacking player is large if only one attacks you, and while you choose a target nothing changes, so that no card moves under the mouse.

### Attacking and blocking

- You click a creature, then a player's board, name or planeswalker. The creature then says `attacks Ben`, and Ben's frame turns red. The next creature you click attacks the same player until you click another one.
- `Attack with all` asks whom, if more than one opponent is in.
- An attacker on a small board says whom it attacks: `attacks you`, `attacks Dan`.

### Words

- The log, `Since your last action` and the gold line name the players: `Dan attacked Cleo with 2 Drake Tokens`. `You` and `your` are for the reader, as today.
- If three opponents act one after the other, `Since your last action` has a line with the name above what each did.
- At the end: `Ada wins on turn 62. Dan went out on turn 62, Ben on 55, Cleo on 45.`
- When you are out: `You are out. You can go on watching.` The board stays, and no hand is shown to you.

### Small windows

- From 861 pixels on the boards stand as above. At 1440x813 with six cards on each small board and eight on your own, nothing scrolls.
- At up to 860 pixels one opponent shows at a time, with the three names as buttons above, each with the life and a mark if that player attacks you or has the turn. Your own board is below.

### Hidden information

The page shows what the view and the picture have, and nothing more. A page of somebody who watches has all four hands hidden while people play.

## 5. Acceptance criteria

- **AC-1** `around` gives the right order from each seat, with one who is out, with three players, and for who watches.
  Check: tests/test_viewer.py::Page.test_around_the_table
- **AC-2** All that section 4 lists for a small board is there, and damage between the reader and each commander is right in both directions.
  Check: tests/test_viewer.py::Page.test_small_boards
- **AC-3** At 1440x813, 1280x720 and 1024x700 no board covers another one or the strip, with few cards and with 30 permanents each. At 1440x813 nothing scrolls with the number of cards in section 4.
  Check: tests/test_layout.py::Layout.test_four_boards
- **AC-4** At 390x844 each opponent can be reached, an attack on you is marked, and every card can be read.
  Check: tests/test_layout.py::Layout.test_four_boards_on_a_phone
- **AC-5** An attack on two players and a planeswalker is clicked together, changed and sent. What is sent is right.
  Check: tests/test_viewer.py::Seat.test_attack_several_players
- **AC-6** Blocking works against an attacker on a small board and on a large one, and only attackers of yours can be picked.
  Check: tests/test_viewer.py::Seat.test_block_on_a_small_board
- **AC-7** The lines of the log, the result and the words for who is out are right from each seat.
  Check: tests/test_viewer.py::Page.test_words_for_four
- **AC-8** A game with two players has the same page, and old replays too.
  Check: tests/test_viewer.py::Page.test_two_players_look_the_same
- **AC-9** Names with HTML in them stay text, and the two new faces are served on both ports with the same headers as the others.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::WebTest.fourFaces
- **AC-10** The two new files have four different looks each, no script, no event attribute and no address of another server.
  Check: tests/test_viewer.py::Page.test_new_faces_are_only_drawings
- **AC-11** One can follow the game.
  Check: manual: a game against three of Forge's AIs at 1440x813, once spec 120 is built

## 6. Context files

- `viewer.html`: `board`, `side`, `aimedAt`, `TURN`, `USED_LINE`, and every place with `Ada|Ben`. Spec 111: `leaders`, which stays empty with more than two players, because the commanders stand on the boards.
- The sketch that the owner saw stands in section 4 in words. It was made for 1440x813.

About 400 lines of code. If it grows past 450, stop: then attacking and blocking become a spec of their own.

## 7. Open questions

1. **Card pictures on the small boards?** A small card is about 86 by 54 pixels. At that size a name can be read and a picture only guessed. Suggestion: names on the small boards, pictures on the large one and at the mouse.
