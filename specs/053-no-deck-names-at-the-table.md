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

The page writes the deck's name next to each player, such as "Ben, Control lantern", from the first turn. That tells a player what the opponent plays before the first land. The background already waits until the cards show a color (spec 017), so the name should not say it first. It serves principle 1 of `INTENT.md`, "hidden information stays hidden".

## 2. Non-goals

- Any change to what the servers send or save. `decks` stays in `/game` and in the replay. Until friends can play (backlog item 20), only the person who picked both decks opens this page.
- The New game menu, where the decks are picked.
- The labels of finished games, and what the Terminal prints.
- The colors of the backgrounds.
- A setting to show the names.

## 3. Interfaces

None are new. In `viewer.html`, the element with the class `who` holds only the player's name.

## 4. Behavior

Next to a player's life the page shows `Ada`, where it showed `Ada, Red` before. The rest of the line stays as it is: the pilot, the cards in hand and the library.

It is the same for a live game, a finished game and a replay, for both players, and with `viewer.py`, `app.py` and the Java app, which all serve this page.

- `docs/viewer.png` is taken again from a finished game with a real model.
- `specs/README.md`: backlog item 20 gets this: "The opponent's deck name must not reach a friend's browser before the game is over: not in `/game`, and not in the label of a game that is still on. The page itself no longer shows it (spec 053)."

Expect one changed line of code.

## 5. Acceptance criteria

- **AC-1** The page does not read the names of the decks of a game: `G.decks` is nowhere in `viewer.html`, and the element `who` is made from the player's name alone.
  Check: tests/test_viewer.py::Source.test_no_deck_name_at_the_table
- **AC-2** It looks right.
  Check: manual: run `python3 viewer.py` and open a finished game. Next to each life total there is only the name. The game can still be found in the list by its decks. The New game menu of `python3 app.py` still offers the decks.

## 6. Context files

- `viewer.html`: `side`, which writes the line. The page is minified by hand, so match it.
- `tests/test_viewer.py`: the class `Source`, for tests that read the page's text.
- `specs/017-playing-field.md`, section 4.4: when a color shows.

## 7. Open questions

1. **Does the list of finished games keep the deck names?** The name of a game in that list is made of its decks, and without them you could not find a game again. The game is over, so nothing is given away. Suggestion: keep them.
