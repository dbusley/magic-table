---
id: "071-results-and-room-on-the-page"
title: "The page says what a turn did to you, and gives the board more room"
version: 1
status: draft
depends_on:
  - "046-click-cards-and-follow-the-game"
  - "056-card-pictures"
  - "058-keep-first-and-concede-in-the-panel"
  - "062-play-with-a-commander-in-the-browser"
  - "064-invite-a-friend-the-page"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "specs/064-invite-a-friend-the-page.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 071: The page says what a turn did to you, and gives the board more room

## 1. Purpose

In the first game with a friend's seat, Ada lost 7 life and the page said only that Ben's turn `went by without a question`. Cards were cut off from the third turn on, at 1440 by 900, while most of the width was empty. The text of a card stayed on the screen after a click and covered the buttons. This spec changes these three. It serves "follow what is happening and why" in `INTENT.md`.

Both players of that game reported the first two and saw the third.

## 2. Non-goals

- Any change outside `viewer.html`. The table and the app already tell the page all it needs.
- The questions that leave out what a card does. That is spec 070.
- Damage as such. A line says what became of life and of permanents, not who dealt what. The full log has that.
- Another look of the finished game, of the replay controls or of the New game window.
- Lines between a creature and its Auras.
- A layout for phones. Below 861 pixels only the rules that name no width apply.

## 3. Interfaces

No new request, field or option. Two new functions between `pure:start` and `pure:end`:

    // What one line of the log says about life or a permanent, in words, or ''
    function result(line)
    // A sentence for each player whose life is not what it was at the last answer, yours first
    function lives(before, after)

| Line of the log | `result` |
| --- | --- |
| `Life: Life: Ben 20 > 16` | `Ben went from 20 to 16 life` |
| `Zone Change: Spider Token (122) was put into Graveyard from Battlefield.` | `Spider Token went to the graveyard` |
| `Zone Change: Chandra, Torch of Defiance (5) was put into Exile from Battlefield.` | `Chandra, Torch of Defiance went to exile` |
| any other line, also a `Zone Change` from another place than the battlefield | empty |

`before` and `after` are views. `lives` gives `Your life went from 20 to 13.` and `Ben's life went from 16 to 32.`, or nothing for a player whose life is the same.

## 4. Behavior

### Results

- **What happened** shows a result below the move that came before it, in the order of the log. It has no button of its own to go back in the game, and begins with `= `, so that it does not look like a move.
- **Since your last choice** has the same lines.
- **The line above the question** (`#went`) begins with `lives`, before `went by without a question`. It is there also when no turn went by, so a player who was hit in their own turn reads it too. Without a view before this one, as after a reload, it has nothing about life.
- **Life that goes up and down** between two questions is one sentence in `#went`, from the first number to the last. The lists have each step.
- **More than one permanent.** Each has its own line, also with equal names.
- **Nothing hidden.** The lines come from the log that the seat is told, so a card that went away face down has no name there. `result` then says `A face-down card went to the graveyard`.
- **The steps of the opponent's turn** (spec 046) stay as they are. A result makes no step of its own.
- **A lost piece of the log** shows as before, as `Some moves here may be missing`.

### Room for the board

From 861 pixels of width on:

1. **The invite row** goes when the friend's game has left the opening hands. In its place there is a button `Friend's link` in the header, which shows the row again and hides it. A new game starts with the row. This changes one sentence in section 4 of spec 064, which gets version 2.
2. **The opponent's hidden cards** no longer have a row of their own. The bar says how many there are. When cards of that hand are shown, as in a replay or when something was revealed, the row is there as today.
3. **One row in place of two or three.** If the rows of a half do not fit its height, lands, other permanents and creatures share rows that wrap, in that order. Creatures stay nearest to the middle. If they fit, nothing changes.

After this a half scrolls only if its cards do not fit even so.

### The text of a card

- A click, a key that answers, and every new drawing of the board hide the text (`#tip`).
- It comes back only when the mouse moves again onto a card. The mouse resting where it was does not bring it back.
- A reason that was pinned by a click (`data-why`) stays, as today.
- The text never covers the button under the mouse. It already keeps a distance from it, and that stays.

### The exile pile

Hovering over `exile 1` in a player's bar shows the cards in exile, the newest first, under the heading `Exile, newest first`. Today the graveyard and exile are one text, which shows only the graveyard. They become two, each with its own list.

### Other files

- `specs/064-invite-a-friend-the-page.md`: version 2, the one sentence, and the criterion that names it.
- `docs/ARCHITECTURE.md`: what `#went` and the two lists say.
- `specs/README.md`: a backlog item for what the friend's game showed and no spec has: the order of triggers, the flat ending, what `Waiting for Ben` means, `Keep` and `Mulligan` in place of `yes` and `no`, Auras on their creature, and the text of a card for a player without a mouse.

**Size.** About 95 lines in one code file: 30 for the results, 40 for the room, 10 for the text, 10 for the button and 5 for exile.

**Not tried.** Nothing of the page was built. How much height the three rules give was only counted from the page's style: about 48 pixels for the invite row, 46 for the hidden hand and 30 to 60 for the joined rows.

## 5. Acceptance criteria

- **AC-1** `result` gives each row of its table, for names with a comma, an apostrophe and a number in them.
  Check: tests/test_viewer.py::Page.test_results
- **AC-2** `lives` gives the sentences for you and for the opponent, yours first, for life that rose, fell and stayed, and nothing without a view before.
  Check: tests/test_viewer.py::Page.test_lives
- **AC-3** With the views of a turn in which the opponent hits you for 7 and kills a creature, `#went` begins with `Your life went from 20 to 13.`, and both lists have the two results below the attack.
  Check: tests/test_viewer.py::Seat.test_results_are_told
- **AC-4** The steps of an opponent's turn are the same with and without results in the log.
  Check: tests/test_viewer.py::Page.test_results_are_no_steps
- **AC-5** The invite row is there in the opening hands and gone after them. `Friend's link` shows and hides it, a new game shows it, and without a link there is neither. The link is still written only into the field.
  Check: tests/test_viewer.py::Seat.test_invite_folds
- **AC-6** While the opponent's hand is hidden it has no row, and the bar says its number. A shown hand has its row.
  Check: tests/test_viewer.py::Seat.test_hidden_hand_has_no_row
- **AC-7** `#tip` is hidden after a click on a card, after a click on a choice, after a key that answers and after a new drawing. It shows again after the next move of the mouse onto a card, and a pinned reason stays.
  Check: tests/test_viewer.py::Seat.test_card_text_goes
- **AC-8** Hovering over the exile text lists the cards in exile, and over the graveyard text those in the graveyard. Without a card in exile there is no exile text.
  Check: tests/test_viewer.py::Seat.test_exile_has_its_list
- **AC-9** The board has room.
  Check: manual: in the headless browser at 1440 by 813, 1280 by 720 and 2482 by 1175, show the friend's game of 2026-12-29 at Ada's attack on turn 3 and her first main phase on turn 5, as a live game. On turn 3 no card of either half is cut off at any size. On turn 5 none is at 1440 by 813 and above. The panel with the question does not move while choices are picked. Save the pictures outside the repository.
- **AC-10** It reads well in a game.
  Check: manual: play a game as `Me` against Forge's AI. After each opponent's turn that cost you life or a permanent, the page says so without opening the log.

## 6. Context files

- `viewer.html`: `actions`, `since`, `wentBy`, `tellSince`, `side`, `invite`, `hide`, `point` and the listener for `mousemove`. In the style: `.field`, `.small` and `#ask`.
- `specs/046-click-cards-and-follow-the-game.md`: steps, and "Since your last choice".
- `specs/049-open-log-lines.md`: which lines of the log a seat gets.
- `specs/064-invite-a-friend-the-page.md`: the link, and why it is written nowhere else.
- `specs/056-card-pictures.md`: what makes the halves `small`.

## 7. Open questions

1. **May the invite row fold away?** You wanted it to stay while the link works. After the opening hands the friend is there, and the row takes 48 pixels from the board for the whole game. If the friend loses the page, the button brings the link back. Suggestion: yes, fold it.
2. **Is one row for lands and creatures all right when room is short?** Players know lands in a row of their own. The other ways are smaller cards, or halves that scroll as today. Suggestion: yes, and only when the rows do not fit.
3. **Shall the exile pile open too?** Hovering over `exile 1` shows the graveyard, so a card that can be cast from exile cannot be read there. It is about 5 lines and was not among the points you picked. Suggestion: yes, as written here.
