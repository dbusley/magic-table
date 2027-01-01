---
id: "105-nothing-vanishes"
title: "Nothing vanishes without a word, and a new game starts with you"
version: 1
status: draft
depends_on:
  - "088-say-what-happened"
  - "092-easier-for-a-new-player"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/main/java/com/dnabusleyllc/magictable/DeckCheck.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/DeckCheckTest.java"
  - "runtime.zip"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "docs/ARCHITECTURE.md"
  - "README.md"
  - "specs/README.md"
---

# Spec 105: Nothing vanishes without a word, and a new game starts with you

## 1. Purpose

On 2026-12-31 an agent played eight games through the real page. Nothing crashed, but a spell that ward countered was gone without a word, and a block was missing from the list of what happened. It also found some wrong words, and that a new friend does not see where to take a seat. This serves "two players, one real game" in `INTENT.md`.

## 2. Non-goals

- Triggers without a target in the log. They stay out, as before.
- Words and buttons at a cost: spec 104. Taking back a spell: spec 099.
- Anything that a model, a Claude agent or the coach reads.

## 3. Interfaces

- A picture of the replay and of the live feed may have `countered`: a list of `{"n": NAME, "by": PLAYER, "ability": true}`, for what was countered since the picture before. `ability` is left out for a spell. `n` is empty for a face-down card.
- A person's seat view has the same as an entry of `said` with the kind `countered`. Its text is `PLAYER NAME` for a spell, and `PLAYER ability of NAME` for an ability.

No new options.

## 4. Behavior

### A spell or ability that is countered

- "What happened", "Since your last action" and the gold line say `Your Doom Blade was countered.`, `Ben's Shock was countered.` or `Your ability of Deceit was countered.`, whatever countered it. It stands after what countered it, and is told once.
- A spell that did nothing because its target was gone keeps the sentence of spec 088. Nothing is said to be both.
- For a face-down card: `Ben's face-down card was countered.`
- A replay from before this spec says what it said before.

### Ward

- The question is `Pay {2} for Tomakul Honor Guard? If not, your Doom Blade is countered.` Its buttons are `Pay {2}` and `Do not pay`.
- While it is open, the note that says to keep mana ready is gone.

### Blocks

- For a person, "Since your last action" has every block, also if another attacker was not blocked. Only the part of Forge's entry that says who was not blocked is left out.

### Small words

- Forge's question about cards that another player has says whose they are, for every question and not only at a cost: `Select a card from Ben's graveyard`.
- Names are not put into the plural: `You lost Grizzly Bears (2).` Tokens likewise: `You lost Soldier Token (2).`

### The deck builder

- Each card with too many copies has an entry of its own, with the line of its first copy: `Line 4: 5 copies of Hired Claw, and 4 are allowed`. It can be clicked like the other problems. Copies in the sideboard count. Basic lands, and cards that allow more, are judged by Forge's own rule.
- What else Forge finds wrong with the whole deck stands as before.

### The chance graph

- If the window gets narrower or is turned while `Chance` is open, the graph covers no button.

### A new game

- In the app's menu Ada starts as `Me` and Ben as Forge's AI. What the menu remembers (spec 088) goes first. The menu of `app.py`, where nobody can be `Me`, stays as it is.

**Hidden information.** That a spell was countered, and its name, are public. A face-down card stays without its name for both players. Nothing else is added to a view or a picture.

## 5. Acceptance criteria

- **AC-1** Ward that is not paid, a counterspell, and a countered ability each give one entry with the right name and player, in the view and in the picture. A spell that fizzled gives none, and a face-down card has no name. This test fails before the change.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::whatIsCounteredIsTold
- **AC-2** The page tells it once in each of the three places, in the right order, for you and for the other player, for a friend, and not in an old replay.
  Check: tests/test_viewer.py::Seat.test_what_was_countered
- **AC-3** The question for ward says what happens without paying, and the note is gone.
  Check: tests/test_viewer.py::Seat.test_paying_for_ward
- **AC-4** Two attackers, one of them blocked: the person's view has the block. What a model's seat gets is the same as before.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::everyBlockIsTold
- **AC-5** Whose graveyard, hand or library a question is about, and names without a plural.
  Check: tests/test_viewer.py::Seat.test_whose_cards_and_how_many
- **AC-6** Two cards with five copies are two entries with their lines, also with copies in the sideboard. Twenty Forests and a card that allows any number are none.
  Check: src/test/java/com/dnabusleyllc/magictable/DeckCheckTest.java::eachCardWithTooManyCopies
- **AC-7** With `Chance` open, a window that goes from 1440x813 to 390x844 and back leaves every button free.
  Check: tests/test_layout.py::Layout.test_chance_covers_no_button
- **AC-8** The menu starts with `Me` and Forge's AI, remembers another choice after a reload, and offers no `Me` where there is none.
  Check: tests/test_viewer.py::Seat.test_a_new_game_starts_with_me
- **AC-9** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-10** It reads well in a game.
  Check: manual: an agent plays a game through the real page with Doom Blade against creatures with ward, once paying and once not, and with a counterspell

## 6. Context files

- `ClaudeController.java`: `printLog` drops a whole entry for one `didn't block` in it. The question for ward comes from `payCostToPreventEffect`. Forge's log says only `Send countered spell to Graveyard`, without a name, and nothing at all for an ability.
- `Duel.java`: the pictures. `DeckCheck.java`: `check`, which asks Forge for one problem of the whole deck.
- `viewer.html`: `actions`, `since`, `tellSince`, `wardNote`, `costWords`, and the menu.

About 170 lines of code are expected.

## 7. Open questions

1. **Should Ada start as `Me`, also for somebody who mostly watches two AIs?** They would have to change it once. Suggestion: yes, because the menu remembers the last choice after that.
2. **Should blocks be added to what models read too?** They miss the same blocks today. It would change their prompts and the results so far could not be compared. Suggestion: no, not in this spec.
