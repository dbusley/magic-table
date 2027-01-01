---
id: "108-see-what-came-and-went"
title: "See what the other player put down, and what it does"
version: 1
status: draft
depends_on:
  - "093-lands-at-a-glance"
  - "101-commander-and-the-board-in-view"
  - "104-honest-words-at-a-cost"
  - "105-nothing-vanishes"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "runtime.zip"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "docs/ARCHITECTURE.md"
  - "README.md"
  - "specs/README.md"
---

# Spec 108: See what the other player put down, and what it does

## 1. Purpose

On 2027-01-01 two computers played a friend match through the real page, one of them like a new friend. It held: nothing hidden was shown and no game broke. But a card that the other player puts down stands there without cost, type and text until your own next question, the line about what happened can say the wrong thing, and the second half of a card has no name. This serves "two players, one real game" in `INTENT.md`: who cannot read a card cannot play against it.

## 2. Non-goals

- What other specs already bring: the words for clicks that come too early (099), `Done` in the place of `No attack`, tokens and returns from exile in the list (101), costs (104), and countered spells and modes (105).
- The hand that covers a second row of lands. Specs 093 and 101 change that layout: look again after them.
- Why life was lost, other than by the last damage of a game.
- Anything that a model, the coach, a Claude agent or Forge's AI reads or is asked.

## 3. Interfaces

**`SeatView.Info`**, the text of a card, gets one more field, the last one:

    Half other
    record Half(String name, String cost, String type, String text) {}

It is the second half of a card that has two which can both be cast or played from a hand: an adventure, a split card, a room, or a card with two faces of that kind. For every other card it is `null` and is left out of the JSON. A card that only turns into its other face later has none.

**`SeatView.Choice`** gets one more field, `String half`, the last one: the name of the half that this choice casts or plays, if that is not the card's own name. Otherwise `""`.

**The `cards` of a picture (`Duel.java`) and of the app's answers** have the same as `other`, with the fields `n`, `cost`, `type` and `text`.

No new options or protocol lines.

## 4. Behavior

### The text of a card is there at once

- A face-up card on the battlefield, on the stack, in a graveyard, in exile or in the command zone has its cost, type, text and color on the page with the first picture that shows it, for both players and a friend. It does not wait for a question.
- It is the text that the player's next question would bring, letter for letter. For a token it is the token's own.
- A name that a player sees nowhere brings no text, and a face-down card never does. Whether the other player holds a second card of that name makes no difference to any answer.
- If the table cannot find a text, the card stands there as today, and the next question brings it.

### Both halves of a card

- The choice says the name of the half that it casts: `Cast Boulder Rush, {R}`, not `Cast Rimrock Knight, {R}`. "What happened", the stack and the gold line use that name too.
- Pointing at the card, "Read the cards" and the window for a card show both halves, each with its name, cost, type and text. A card with one half looks as before.
- If `runtime/` is older than the page, all is as before this spec.

### Since your last action

- **No attack.** The sentence is there only if you had a creature on the battlefield when you went on. It says whose turn it means: `On your turn there was no attack: none of your creatures could.`
- **The gold line has the most important things.** It is as long as today. If not all has room, it takes an attack on you first, then what you lost, a change of life, what came onto the battlefield, and then the rest. What it takes stands in the order in which it happened.
- **What went back.** For a card that was face up on the battlefield: `Your Optimistic Scavenger went back to your hand.`, and `Ben's Deceit left the battlefield.` if it lies in no zone that you can see. For a commander only the second sentence is used, for both players. Spec 101 says the rest.
- **A copy** says so once: `Ben's Superior Spider-Man is a copy of Deceit.`
- At 390x844 the opened list is closed while you choose blocks, so that it covers no attacker. It can be opened again.

### Attacks

- If an attacker can attack more than the player, its card says whom it attacks, as soon as that is picked: `attacks The Theorist, Jace Beleren`.
- `End turn` in the second main phase no longer says that you are asked about attacking.

### Words

- The line about ward never lies over another text, with one and with three entries on the stack.
- A question to discard two cards, or one of a type, says `Choose 2 cards, or 1 creature card.` `Done` is off until one of both is so, and the count says what is missing: `1 chosen: 1 more, or a creature card instead.`
- A -1/-1 counter is `-1/-1` on a card, as a +1/+1 counter is `+1/+1`.

### The end of a game, and a new one

- The life is the real one: `Your life went to -5 on Ben's turn 10.`
- The last damage names all that hit at the same time, with the sum: `The last damage: 14, from Superior Spider-Man, Deceit and 2 Illusion Tokens.` With one source it is as today.
- If a new game begins on an open page and its format is another one, the page says so until your first answer: `A new game: Constructed.`

**Hidden information.** Texts come only for names that this player sees on the page at that moment. `half` stands in the view of the player who is asked and nowhere else. Where another player's card went from the battlefield is told only as far as the board shows it.

## 5. Acceptance criteria

- **AC-1** Ben casts a creature in his turn and Ada gets no question. Her page has its cost, type, text and color with the picture that shows it first. The same for a land, a token, a spell on the stack, and for a friend. This test fails before the change.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::aCardHasItsTextAtOnce
- **AC-2** That text is the one that the next question brings. For a permanent with a changed text it is the printed one.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::theTextStaysTheSame
- **AC-3** The answers to Ada are the same, byte for byte, whether Ben holds a second card of a name that lies on the battlefield or another card. A face-down card and a card in a hidden zone bring no text.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::noTextOfAHiddenCard
- **AC-4** `other` and `half` for an adventure, a split card, a room and a card with two faces that can both be played. None for a card that transforms, and none for a card with one half.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::bothHalvesOfACard
- **AC-5** The choice for the second half casts that half.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::castsTheHalfThatItNames
- **AC-6** The page names the half in the choice, on the stack and in the list, and shows both halves at the mouse, in "Read the cards" and in the window. Without the fields all is as before.
  Check: tests/test_viewer.py::Seat.test_both_halves_of_a_card
- **AC-7** The sentence about no attack: not without a creature, with the words above with one, and never in place of an attack on you.
  Check: tests/test_viewer.py::Page.test_no_attack_on_your_turn
- **AC-8** With more than fits, the gold line takes the kinds in the order above and tells them in the order of time.
  Check: tests/test_viewer.py::Page.test_the_gold_line_has_what_matters
- **AC-9** What went back to your hand, what left the battlefield on the other side, a commander, and a copy, each told once. A card that went to a graveyard, or that was face down, is not told here.
  Check: tests/test_viewer.py::Page.test_what_went_back
- **AC-10** Whom an attacker attacks, `End turn` in the second main phase, the counter, and the question to discard with its button.
  Check: tests/test_viewer.py::Seat.test_words_of_the_friend_match
- **AC-11** The life and the last damage at the end, with one source, with several and with equal tokens, for the winner, the loser and who watches. An old replay says what its pictures allow.
  Check: tests/test_viewer.py::Page.test_the_last_damage_names_all
- **AC-12** A new game in another format says so, and one in the same format says nothing.
  Check: tests/test_viewer.py::Seat.test_a_new_game_in_another_format
- **AC-13** With one and with three entries on the stack the line about ward overlaps no text, at 1440x813, 1253x713, 1024x700 and 390x844. At 390x844 no attacker is covered while blocks are chosen.
  Check: tests/test_layout.py::Layout.test_ward_covers_nothing
- **AC-14** The saved prompts are unchanged, and the coach's text for the same view is the same with and without the new fields.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-15** One game through the real page against a second page: a card put down in the other turn can be read at once, and both halves of an adventure are cast once.
  Check: manual: an agent plays both pages, with Rimrock Knight and decks/control.txt

## 6. Context files

- `Table.java`: `ownCards`, `describe` and `publish`. Today the texts of the other side wait for a question, because the referee has one text for each name, from the first card that it finds, which may lie in a hidden hand, and on the battlefield it is the text as it is now.
- `Duel.java`: `js`, which makes that text. `SeatView.java`: `cards`, `printed`, `Choice`, `Info`.
- `ClaudeController.java`: `priority`, which makes the choices, and `chooseCardsToDiscardUnlessType`.
- `viewer.html`: `wentBy`, `tellSince`, `lastBlow`, `epilogue`, `counters`, `wardNote` and its two lines of CSS, and `moved` of spec 101.
- `coach.py` reads the view of a seat. It must not pass the new fields on.
- Games to try it with: a card that came in the last turn without a question after it, and Rimrock Knight in a hand with one Mountain.

About 230 lines of code are expected.

## 7. Open questions

1. **What is said when a card of the other player goes back to their hand?** In Magic it is public whether a card goes to a hand or into a library, but the page cannot see which, and a commander that does so must stay unnamed there (spec 101). Suggestion: `Ben's Deceit left the battlefield.`, and the exact words only for your own cards.
2. **Shall a changed card show its printed text or what it says now?** The next question brings the printed one today, and the page shows changes beside it. Suggestion: the printed one, as today, only sooner.
3. **May the gold line leave out small things for big ones?** Today it takes the last three, and so it left out an attack and a 5/5 flyer. Suggestion: yes, as written above. The whole list stays beside it.
