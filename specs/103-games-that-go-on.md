---
id: "103-games-that-go-on"
title: "No card ends the game, and what is offered can be played"
version: 2
status: approved
depends_on:
  - "096-pay-costs-yourself"
  - "101-commander-and-the-board-in-view"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/DuelTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java"
  - "runtime.zip"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 103: No card ends the game, and what is offered can be played

## 1. Purpose

On 2026-12-31, 1,800 random games with decks from all of Forge's cards were played to the end, with two people who answer at random. No game hung, and no seat was shown a hidden card. But 54 games ended with an error, and 202 cards were offered at least once and then refused by the engine. With usual decks both are rare. A friend who brings a deck from Arena can meet the first one often: 47 of the 54 came from cards that conjure. This serves "two players, one real game" in `INTENT.md`.

## 2. Non-goals

- Words, buttons and layout of the page, but for the one sentence under "A mode may be chosen twice". A spec of its own has them.
- Choosing better lands for a payment, or a person choosing them.
- Anything that a model, a Claude agent or Forge's AI is asked. Their prompts stay as they are. That a game does not end with an error holds for them too.
- Repairing Forge's cards.

## 3. Interfaces

No new public names or options. One title is new, `MODE for NAME: I of N`, see "A mode may be chosen twice". A refusal still reaches a seat as the line `!! engine could not play NAME`.

## 4. Behavior

### Errors that end a game

| Today | From now on |
| --- | --- |
| A card that conjures, such as Toralf's Disciple or Follow the Tracks, ends the game, because Forge looks for the folder of its card pictures and the table never named one. | The table names an empty folder of its own when it loads the cards. Nothing is fetched or written there. The conjured card comes. |
| `Pay ... for ...?` with X energy, as for Wrath of the Skies or Rampaging Aetherhood, ends the game, because Forge cannot write that cost as text. | The question comes with the number of energy, such as `Pay 3 energy for Wrath of the Skies: ?`. If a cost cannot be written at all, the question says `Pay the cost for NAME: ?`. |
| Forge pays by itself with a source that can make no color at this moment, such as a Treasure Token or Phial of Galadriel, and the game ends. | The payment fails as one that cannot be paid: what was tapped or sacrificed for it is as before, the spell is where it was, and the seat is told that the engine could not play it. |
| A Butcher Orgg that blocks ends the game. | Its damage is dealt as for a creature without its text, and the game goes on. |

An error at another place ends the game as today. It is not hidden.

### What is offered can be played

For a person, a line is offered only if all of this holds:

- **Modes.** A spell or ability with modes is offered if so many of its modes as it needs have their targets. At the question for the modes, only those are there, as today. Active Volcano is not offered without a blue permanent or an Island.
- **Modes that cost.** With spree and the like, the cheapest choice that is allowed must be payable. Final Showdown is not offered with one Plains.
- **Mana for mana.** A card that needs mana to make mana, such as Prophetic Prism, Unknown Shores or Shimmering Grotto, is offered for tapping only if that mana is there. The rule exists already for some of these cards, and now holds for all.
- **Two costs in one.** If a card's cost has mana in two parts, such as `{0}, {5}{G}`, both are counted. Core Prowler with that cost is not offered with no land untapped.

### A mode may be chosen twice

**Added in version 2, on the owner's yes of 2027-01-01.** With Mystic Confluence and other cards of which a mode may be chosen more than once, a person could choose each mode only once. With fewer possible modes than the card needs, the question had no answer, and the game stood still until the person conceded.

- A person is asked for one mode after the other, each time with all modes that are possible. The title is `MODE for Mystic Confluence: 2 of 3`, and the page says `Choose a mode for Mystic Confluence, 2 of 3.`
- Each mode chosen twice asks for its target twice, and does what it does twice.
- If fewer modes than the most are enough, `none` ends the choosing once the least number is reached.
- Such a card is offered if at least one of its modes is possible.
- A card whose modes may be chosen only once is asked as today.
- A model, a Claude agent and Forge's AI are asked as today, if as many different modes are possible as the card needs. Only where today's question has no answer are they asked for one after the other.

### What is refused all the same

There will be cards that none of the rules above covers. If the engine refuses something that a person picked, and the person did not go back by themselves:

- the same line is not offered again until the turn, the phase, the number of cards on the battlefield, in the hand or in the graveyard, or the mana that can be made has changed
- nothing is lost: cards, life, counters and mana are as before
- the page says why as it does today

So nobody can click the same dead line over and over.

**Hidden information.** What is offered or not offered is seen by that seat alone. The other seat and the pictures show nothing of a refusal.

## 5. Acceptance criteria

- **AC-1** Toralf's Disciple and Follow the Tracks conjure their cards in a game of the real table, started as the app starts it. This test fails before the change.
  Check: src/test/java/com/dnabusleyllc/magictable/DuelTest.java::cardsThatConjure
- **AC-2** Wrath of the Skies and Rampaging Aetherhood ask with a number, and `yes` and `no` both go on. This test fails before the change.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::energyWithX
- **AC-3** A source without a color that fits ends no game: the spell, the lands, the Treasure and the pool are as before. For a person, a model's seat and Forge's AI.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::noColorEndsNoGame
- **AC-4** A Butcher Orgg that blocks deals its damage, and the game goes on.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aBlockerThatDividesDamage
- **AC-5** Modes: Active Volcano, Deface and Decoy Ploy with and without targets, a spell that needs two modes with only one possible, and a mode without targets beside one with.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::modesNeedTargets
- **AC-6** Final Showdown with one, two and five lands.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::modesThatCost
- **AC-7** Prophetic Prism, Unknown Shores, Shimmering Grotto, Standing Stones and Salvaged Manaworker with and without another source, and with mana floating.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::manaForMana
- **AC-8** A cost with mana in two parts is offered only if both can be paid.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::twoPartsOfMana
- **AC-9** What the engine refuses is not offered again until something of the list has changed, and then it is. Going back by oneself is no refusal.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aRefusalIsNotOfferedAgain
- **AC-10** A model, a Claude agent and Forge's AI are offered and asked what they were before.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::othersAreOfferedAsBefore
- **AC-11** The other seat's view and the pictures are the same byte for byte, whether something was refused or not.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aRefusalIsNotSeen
- **AC-12** Twelve whole games of two people with random decks from all cards end without an error, in all three formats. The seeds are fixed, and at least three of them failed before the change.
  Check: src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java::randomDecksEndTheirGames
- **AC-13** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts

- **AC-14** Mystic Confluence is cast with three different modes, with one of them three times, and with only one possible mode, and each does what it says as often as it was chosen. This test fails before the change.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aModeChosenTwice
- **AC-15** The page names the card and says which choice it is, and a click sends one mode once.
  Check: tests/test_viewer.py::Seat.test_one_mode_after_the_other

## 6. Context files

- `ClaudeController.java`: `chooseSpellAbilityToPlay` decides what is offered, and `targetsExist` looks at the spell itself but not at its modes. The check for mana that costs mana is there, for a card whose mana comes from a part of it. `payCostToPreventEffect` writes the cost into its question. `casts` and `back` are from spec 096.
- `Duel.java`: `cards` loads Forge's card data.
- `RandomGamesTest.java`: whole games in their own processes. AC-12 must not take more than about 30 seconds.

- `chooseModeForAbility` gets `rep`, which says that a mode may be chosen again, and ignores it today.
- `viewer.html`: `TITLES` and `about`, which read the title of a question.

About 210 lines of code are expected.

## 7. Open questions

None
