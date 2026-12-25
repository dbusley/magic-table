---
id: "004-hand-leak"
title: "Show only the cards a discard spell reveals"
version: 1
status: implemented
depends_on:
  - "000-baseline"
produces: []
touches:
  - "src/forge/ai/ClaudeController.java"
  - "src/forge-changes.patch"
  - "docs/ARCHITECTURE.md"
---

# Spec 004: Show only the cards a discard spell reveals

## 1. Purpose

A seat that chooses the opponent's discard is shown their whole hand, even when the card reveals only part of it. Blackmail reveals three cards, and the pilot sees all seven. This breaks the first principle in `INTENT.md`: hidden information stays hidden.

## 2. Non-goals

- Other places where a choice comes with a reveal. See the backlog.
- Changing which cards can be chosen, or how the menu shows them.
- Changes to `play.py`.
- Committing a new `runtime.zip`. Spec 002 does that.

## 3. Interfaces

In `ClaudeController.chooseCardsToDiscardFrom`, the line `  THEIR HAND REVEALED: ...` is replaced by:

      REVEALED (their Hand, 3 of 7): Shock, Mountain, Lava Spike

It starts with two spaces. The first number is how many cards were revealed. The second is the size of that player's hand, which is public. The names are those in the `DelayedReveal` argument, in its order, separated by `, `.

No signature changes.

## 4. Behavior

- The cards come only from `dr.getCards()`. The hand is read only for its size.
- The line is printed when the hand is another player's and `dr` is not null. Otherwise nothing is printed.
- `dr` is null when the engine has no reveal to pass on. The menu still names the cards that can be chosen.
- A card that reveals the whole hand, such as Duress, still shows all of it, lands and creatures included.
- Do not call `reveal(dr)` here. It ends in the `reveal` that takes a list of `CardView`, which `ClaudeController` does not override, so nothing would be printed.
- The word `REVEALED` stays, because `play.py` looks for it to remember the line.
- Debt 7 and the sentence that points to it are removed from `docs/ARCHITECTURE.md`. The other debts keep their numbers.

## 5. Acceptance criteria

- **AC-1** `ClaudeController` reads the cards in a hand only for its own player. For anyone else it takes only the size.
  Check: tests/test_safety.py::Hidden.test_controller_reads_only_its_own_hand
- **AC-2** `play.py` keeps the new line as an event.
  Check: tests/test_play.py::Replies.test_partial_reveal_is_remembered
- **AC-3** The patch holds the same controller as the source.
  Check: tests/test_safety.py::Sources.test_patch_holds_the_same_controller
- **AC-4** Blackmail shows three cards.
  Check: manual: run `make java`. Make a deck of 24 Swamp and 36 Blackmail outside the repository, and play it with `--ada me --ben ai` against `decks/red.txt`. Cast Blackmail while Ben holds more than three cards. See `3 of N`, three names, and no others.
- **AC-5** Duress shows the whole hand.
  Check: manual: the same with 36 Duress. See `N of N`, and after the game compare the names with Ben's hand in the replay.

AC-1 and AC-2 read the source and the Python side. Only the manual checks run the Java.

## 6. Context files

- `src/forge/ai/ClaudeController.java`: `chooseCardsToDiscardFrom` and `reveal`.
- `play.py`: `Seat.parse`, which reads the line.

## 7. Open questions

None
