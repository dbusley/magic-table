---
id: "053-no-deck-names-at-the-table"
title: "No deck names at the table"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "017-playing-field"
produces: []
touches:
  - "viewer.html"
  - "docs/viewer.png"
  - "specs/README.md"
---

# Spec 053: No deck names at the table

## 1. Purpose

The page shows the names of both decks from the first turn, in two places: next to each player, such as "Ben, control lantern", and in the title at the top, such as "red vs control lantern". That tells a player what the opponent plays before the first land. The background already waits until the cards show a color (spec 017), so the name should not say it first. It serves principle 1 of `INTENT.md`, "hidden information stays hidden".

## 2. Non-goals

- Any change to what the servers send or save. `decks` stays in `/game` and in the replay. Until friends can play (backlog item 20), only the person who picked both decks opens this page.
- The New game menu, where the decks are picked.
- What the Terminal prints, and the list of finished games. That list has no deck names today.
- The colors of the backgrounds.
- A setting to show the names.

## 3. Interfaces

In `viewer.html`:

    // The title at the top for an answer of /game. The decks are named only when the game is over.
    function heading(game)

`poll` puts its result into `#title`. The element with the class `who` holds only the player's name.

## 4. Behavior

**Next to a player's life** the page shows `Ada`, where it showed `Ada, red` before. The rest of the line stays as it is: the pilot, the cards in hand and the library. It is the same in a live game and in a replay, for both players.

**The title at the top** is `Magic table` while a game is on, so while `live` in the answer of `/game` is true. When the game is over it is the label, as today. A replay of a finished game shows it from the start.

Both hold with `viewer.py`, `app.py` and the Java app, which all serve this page.

- `docs/viewer.png` is taken again from a finished game with a real model.
- `specs/README.md`: backlog item 20 gets this: "The opponent's deck name must not reach a friend's browser before the game is over: not in `/game`, and not in the label of a game that is still on. The page itself no longer shows it (spec 053)."

Expect about three lines of code.

## 5. Acceptance criteria

- **AC-1** The page does not read the names of the decks of a game: `G.decks` is nowhere in `viewer.html`, and the element `who` is made from the player's name alone.
  Check: tests/test_viewer.py::Source.test_no_deck_name_at_the_table
- **AC-2** `heading` gives `Magic table` for a game with `live` true, whatever its label is, and the label for one with `live` false. Without a label it is `Magic table`.
  Check: tests/test_viewer.py::Page.test_title_hides_the_decks_until_the_end
- **AC-3** It looks right.
  Check: manual: run `python3 viewer.py` and open a finished game. Next to each life total there is only the name, and the title names the decks. Then start a game with `python3 app.py`. The menu still offers the decks, and the title names them only when the game is over.

## 6. Context files

- `viewer.html`: `side`, which writes the line, and `poll`, which sets `#title`. The page is minified by hand, so match it.
- `tests/test_viewer.py`: `Source`, for tests that read the page's text, and `Page`, for tests that run its functions.
- `specs/017-playing-field.md`, section 4.4: when a color shows.

## 7. Open questions

1. **Does the title name the decks once the game is over?** Without it, nothing on the page would say which decks a finished game was played with, not even the list of games. The game is over, so nothing is given away. Suggestion: yes, only then.
