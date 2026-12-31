---
id: "083-numbers-of-face-down-cards"
title: "A face-down card's number does not give it away"
version: 3
status: implemented
depends_on:
  - "030-seat-view"
  - "075-see-what-a-card-really-is"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/CommanderTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/DuelTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/Board.java"
  - "runtime.zip"
  - "coach.py"
  - "tests/test_coach.py"
  - "THIRD-PARTY.md"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 083: A face-down card's number does not give it away

## 1. Purpose

Forge numbers the cards of each deck in the order of their names, and a card keeps its number for the whole game. We show that number. So a face-down creature with number 29, between a Mountain with 28 and a Nova Hellkite with 30, is almost named. If the card was seen before, such as a commander in the command zone, it is named exactly. About 300 cards in Forge can put cards face down. No deck in the repository has one, but friends may bring their own. This keeps the first rule of `INTENT.md` and `CLAUDE.md`: a seat is told public information and its own hand, nothing more.

Version 2, on the owner's word of 2026-12-31, adds Forge's own texts, the coach's text and the licence's list of changes. Version 3, on the owner's word of the same day, adds what the page says you lost.

## 2. Non-goals

- The order in which Forge numbers the cards. The number of a card that lies face up still says a little about the deck list. The owner decided to leave that.
- Numbers in games that are already saved.
- A person following one face-down card with their eyes. That is allowed at a real table too.
- Showing a pilot the name of its own face-down card in the text. It is in the view (`under`) already.

## 3. Interfaces

**`SeatView`** gets one method, and everything that shows a card's number uses it:

    /** The number a seat is told for this card. Face down it is another one, that says nothing. */
    static int number(Card c)

- Face up: `c.getId()`, as today.
- Face down: `1000000 + c.getHiddenId()`.

Forge gives a card a new hidden number each time it is turned face down, counted from 1 in the order in which that happens. Its own log already uses it: `Face-down card (H3)` is our number 1000003. The large part keeps the two kinds of numbers apart, and a number stays a whole number, so that commands, tools, the page and saved games need no new format.

## 4. Behavior

**The new number is used in every place that prints or sends a card's number:** the text of the seat (`desc`, `facts`, `mana`, the menus and the command `tap ... id7`), all of `SeatView` (cards, choices, attackers, blockers, what an Aura is on, the source of something on the stack, revealed cards), and the pictures that `Duel` makes for the live page and the replay (`i`, `b` and the numbers in `attached`).

- It is the same for both seats and for whoever watches. The player whose card it is sees the same number, and still sees in the view what the card is.
- A card has its ordinary number again when it is turned face up.
- It does not matter where the card is: on the battlefield, on the stack or in exile. A card in exile that you may not look at has no number in the view, as today.
- Commands with a number work with the number that was shown. The ordinary number of a face-down card is not accepted, and gets the same answer as a number that does not exist. Otherwise a pilot could try numbers.
- Places that only compare cards inside the table, and show nothing, stay as they are.

**Forge's own texts**, such as the log, a description on the stack or a question, get the hidden number (`H3`) from Forge when they are made, also for a face-down card that was given a name. Such a text never changes later, or the change would say what became of the card. The three small changes this needs are in `src/forge-changes.patch`, and `THIRD-PARTY.md` lists the changed files.

**The coach** (`coach.py`) writes a revealed face-down card as the table does: `Face-down card (H3)` for the number 1000003.

**A commander.** Damage from a commander counts while it is face down too, and a player loses at 21. So the player who is hit must be able to count it.

- The list of damage by commanders names it as soon as it has dealt damage, as today.
- Nothing else names it: not its number, and not the list of commanders, which goes on saying what it says today.

**On the page** a card that is turned face down or face up is a new card for the movement of spec 077. Nothing has to change for that. What you or they lost (spec 073) is told as before this spec, also for a creature that was face down at your last answer, was turned face up and then died, and for one of several face-down cards.

## 5. Acceptance criteria

- **AC-1** Two games that differ only in which card of the opponent lies face down give the same text and the same view, byte for byte, for priority, attack, block and target questions. This test fails before the change.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::aFaceDownCardsNumberSaysNothing
- **AC-2** The same two games give the same pictures in `Duel`, also while the card attacks, blocks and wears an Aura.
  Check: src/test/java/com/dnabusleyllc/magictable/DuelTest.java::picturesOfAFaceDownCard
- **AC-3** A creature cast face down has the same new number on the stack and on the battlefield, for both players, and it matches the `H` number in the log. Turned face up it has its ordinary number.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::theNumberChangesWhenItIsTurned
- **AC-4** A creature that was seen face up and is then turned face down has a number it did not have before. Turned down a second time it has another one.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::aNewNumberEachTime
- **AC-5** `tap` for mana with the shown number of a face-down creature works. With its ordinary number it is refused with the message for an unknown number.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::theOrdinaryNumberIsUnknown
- **AC-6** A commander turned face down has no number that was seen in the command zone. After it deals damage, the list names it with the right amount.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::aFaceDownCommander
- **AC-7** No other place in the three classes prints `getId()` of a card. The test reads the source and lists the places that are allowed to use it.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::oneWayToNumberACard
- **AC-8** A game without face-down cards gives the same text as before, and the saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts

- **AC-9** Two games that differ only in the hidden card give the same text, view and picture while a spell that takes control of it is on the stack, and also when that card goes back to the hand and another card may come down face down. A face-down card with a given name shows no ordinary number.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::forgesStackTextHidesTheNumber
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::anOldTextSaysNothingAboutTheNextFaceDownCard
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::aNamedFaceDownCardHasNoOrdinaryNumberInForgesText
- **AC-10** The coach's line about a revealed face-down card is the table's line.
  Check: tests/test_coach.py::Question.test_a_revealed_face_down_card
- **AC-11** The page names a creature that was face down at the last answer, was turned face up and died, and says `a face-down card` for one that died face down while another was turned up and lives. It never says which card is face down.
  Check: tests/test_viewer.py::Seat.test_a_loss_after_it_was_turned_up

## 6. Context files

- `SeatView.java`: `shown`, `revealed` (uses the hidden number already), `commanderDamage`, and the places with `getId`.
- `ClaudeController.java`: `desc`, `facts`, the mana menu and the command `tap`.
- `Duel.java`: `js`.
- Forge's `Card.java`: `setState` and `turnFaceDown`. The hidden number is only given when the view is updated. `Board.faceDown` in the tests uses `turnFaceDownNoUpdate` and leaves it at 0, so it has to use `turnFaceDown(true)`.
- `specs/030-seat-view.md`, "What an id gives away".

**Tried on 2026-12-30** on a test board: Battering Craghorn cast for its morph cost was `id7` in the hand, on the stack and on the battlefield. Forge's own name for it was `Face-down card (H3)` in both places.

About 50 lines of code are expected.

## 7. Open questions

None
