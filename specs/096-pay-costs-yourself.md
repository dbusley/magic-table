---
id: "096-pay-costs-yourself"
title: "Choose yourself what you sacrifice, exile or tap to pay a cost"
version: 1
status: draft
depends_on:
  - "087-do-not-waste-a-card"
  - "094-respond-at-any-time"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/Board.java"
  - "runtime.zip"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "docs/ARCHITECTURE.md"
  - "README.md"
  - "specs/README.md"
---

# Spec 096: Choose yourself what you sacrifice, exile or tap to pay a cost

## 1. Purpose

Forge's AI decides which cards a person gives up to pay a cost. In a game with a friend on 2026-12-30 that went wrong twice:

- Fountainport asked for a token. Of three Fish the table sacrificed one that could attack, and kept the one with summoning sickness.
- Deadly Cover-Up was cast with evidence. For a total mana value of 6 the table exiled 11 cards from the graveyard, six of them lands, which count 0.

Many hundreds of cards have such a cost. This is part 2b of the plan in spec 038, without convoke, improvise and delve. It serves "full rules" in `INTENT.md`.

## 2. Non-goals

- What models, Claude agents and Forge's AI pay with. Their games stay comparable.
- Convoke, improvise and delve. Forge asks about them also when it only tries out whether a spell can be paid, see spec 038.
- How often a cost that can be paid many times is paid, such as multikicker.
- Which lands pay the mana. Spec 087 has that.
- Taking back a cost that has been paid.

## 3. Interfaces

**One new question of the table,** only for a person:

    COST for SOURCE: WHAT

It has the kind `choose`, and its choices are cards, as in a question for targets. `WHAT` is one of these, with the number and what the cost allows, in Forge's words for it:

| Cost | `WHAT`, for example | How many |
| --- | --- | --- |
| Sacrifice | `sacrifice 1 token` | exactly |
| Exile from the hand, the graveyard or the battlefield | `exile 2 cards from your graveyard` | exactly |
| Tap or untap other permanents | `tap 2 untapped creatures you control` | exactly |
| Return to the hand, put into the library | `return 1 land you control to your hand` | exactly |
| Reveal, behold | `behold 1 Jace` | exactly |
| Counters | `remove 1 +1/+1 counter` | one permanent for each counter |
| Collect evidence | `collect evidence 6` | from 1 to all |
| Crew and the like | `tap creatures with total power 3` | from 1 to all |

For the last two, each choice has in `text` what the card counts, `3` or `0`, and the question has a new field `total`, the number that must be reached. It is 0 for all others.

**A cost that cannot be paid.** The question of what to do now has a new list `closed` with entries of `card` (its id) and `text`, such as `Collect evidence 6: your graveyard has only 4.` They are no choices and have no answer. Only an optional cost that is not mana is in it.

## 4. Behavior

### When it is asked

1. The table asks after X, the modes and the targets, and before anything is paid. All costs of one spell or ability are asked first, then all are paid.
2. If there are exactly as many cards as are needed, they are taken without a question. For evidence and crew the question always comes, unless only all cards together reach the total.
3. A card that is needed for another part of the same cost is not offered twice. Fountainport cannot be sacrificed for its own `{T}` if it has to be tapped and stay.
4. `none` takes the whole spell or ability back: nothing is tapped, exiled or sacrificed, and the question before comes again. That is not counted as a spell that the engine refused, so it is offered again.
5. An answer with too few cards, too many, or a total that is too small is refused and asked again.
6. A cost that comes while something resolves, such as `you may sacrifice a creature. If you do ...`, is asked the same way. There `none` means not to pay, if that is allowed. If it is not, `none` is no answer.
7. X in a cost that is not mana, such as `Pay X life` on Fire Covenant, is asked like X in mana, from 0 to what can be paid.

### On the page

- The strip asks in plain words: `Sacrifice a token for Fountainport.`, `Exile cards from your graveyard for Deadly Cover-Up.`
- **What lies on the board or in the hand is clicked there.** It has the gold edge, a click picks it, and `Done` pays. One card is not paid at once either, because it cannot be taken back.
- What tells equal cards apart is on their tile and in the list: `new`, tapped, damage, counters. **Cards that differ in one of these are never one tile while this question is open.**
- Cards in the graveyard, in exile or in the library are in the window for choices. When spec 095 is built, up to 12 of them are large cards there without more work.
- **Evidence and crew count along:** `5 of 6` above the cards, and each card says what it counts. Lands stand last, because they count 0. `Done` works from the needed total on.
- `Go back` is the answer `none`. Below it stands `Nothing has been paid yet.`
- A click on a card with an entry in `closed` opens its list, and the entry stands there in gray with its reason. An optional cost in mana, such as kicker, does not open it, so that a cheap spell stays one click.
- When a question is about cards of the other player only, the page writes `from Ben's graveyard` where Forge says `from your graveyard`. The same goes for hand and library.
- `What Forge decides for you` loses the line about what you sacrifice, exile, tap, return or reveal, and keeps convoke, improvise and delve.

### Who sees what

The question goes only to the player who pays. Cards in a hand that could pay stand in no picture and in no text of the other player. What was paid is as public as Forge makes it, as today.

### When things go wrong

If the table cannot work out what a cost needs, because Forge throws an error, Forge pays as today and the game goes on. If Forge refuses what was chosen, nothing more is paid, the page says `The game could not pay this.`, and the question before comes again. Concede and Stop work while the question is open.

## 5. Acceptance criteria

- **AC-1** Fountainport with three Fish, one of them new, asks which token. The one that was picked is sacrificed, and the others stay. This test fails today, because nothing is asked.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::whichTokenToSacrifice
- **AC-2** Deadly Cover-Up with evidence exiles exactly the picked cards. A total of 5 is refused and asked again, 6 and 7 are enough, and lands count 0. The evidence counts as collected.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::evidenceIsPicked
- **AC-3** Each row of the table in section 3 is asked for a real card, with the right number, and what was picked pays.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::everyKindOfCostIsAsked
- **AC-4** `none` leaves the board, the hand, the graveyard, life, counters and mana as they were, also with two costs of which the first was answered, and the same thing is offered again.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::noneTakesTheCostBack
- **AC-5** With just enough cards nothing is asked. One card is not taken for two parts of a cost.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::noQuestionWithoutAChoice
- **AC-6** A cost while something resolves is asked, with `none` where it is allowed, and refused where it is not.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::costsWhileSomethingResolves
- **AC-7** Fire Covenant asks for X life, up to what can be paid, and deals what was chosen, shared as spec 082 says.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::xThatIsNotMana
- **AC-8** A model, a Claude agent and Forge's AI are asked nothing new and pay with the same cards as before.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::othersPayAsBefore
- **AC-9** The other seat's view and the pictures are the same before, during and after the question, except for what has then been paid. Cards of the hand that could have paid are in none of them.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::theCostQuestionStaysHidden
- **AC-10** An error while a cost is worked out ends no game, and Forge pays as before.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::costsGoOnAfterAnError
- **AC-11** The words, the picks on the board, `Done`, `Go back`, the running total and the order with lands last are right, and the right ids are sent. Equal cards that differ in `new` or tapped are apart.
  Check: tests/test_viewer.py::Seat.test_paying_a_cost
- **AC-12** An entry in `closed` opens the list and stands there with its reason and without an answer. Without one, a click casts at once, also with a kicker that cannot be paid.
  Check: tests/test_viewer.py::Seat.test_a_cost_that_cannot_be_paid
- **AC-13** A question about the other player's cards names that player, and one about your own says `your`.
  Check: tests/test_viewer.py::Seat.test_whose_graveyard
- **AC-14** With 25 cards in the graveyard the window scrolls, and the total and `Done` stay in sight at 1440x813, 1280x720, 900x700 and 390x844, with permanent scroll bars and with none.
  Check: tests/test_layout.py::Layout.test_the_total_stays_in_sight
- **AC-15** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-16** It feels right.
  Check: manual: sacrifice a token to Fountainport with several on the board, cast Deadly Cover-Up with evidence, and go back once from each

## 6. Context files

- `ClaudeController.java`: `playChosenSpellAbility`, `playWithRollback`, `paying`, `chooseCounterCard`, and where `new AiCostDecision` is made.
- `src/forge-changes.patch`: the change in `AiCostDecision.java` that asks a pilot for one counter. The new question goes the same way.
- Forge: `AiCostDecision` with its `visit` for each kind of cost, `PaymentDecision`, `CostPayment.payComputerCosts` and `ComputerUtilCost.canPayCost`.
- `specs/038-a-persons-seat.md`, "Found in Forge's code, for 2b and 2c".
- `viewer.html`: `clicks`, `choices`, `build`, `lands`, `TITLES` and `FORGE`.

If spec 089 is built first, the page is in `page/`.

**Tried on 2026-12-30** on a test board with the real engine: Deadly Cover-Up is offered with and without `Collect evidence 6`. With it, the table exiled two cards of its own choice and asked nothing.

About 330 lines of code are expected, 190 of them in Java.

## 7. Open questions

1. **Does one card have to be confirmed with `Done` too?** A sacrifice cannot be taken back, and a wrong click would cost a creature. But it is one click more each time. Suggestion: yes, always `Done`.
2. **Do models choose too?** It would be fairer, but it changes their prompts, and results could no longer be compared with older ones. Suggestion: not now. A later spec can do it and measure it.
3. **Does a cost that you cannot pay open the list?** It tells you that evidence is missing before you waste the card, but costs a click. Suggestion: yes for costs like evidence or a sacrifice, no for mana such as kicker.
