---
id: "087-do-not-waste-a-card"
title: "One click does not waste a card"
version: 1
status: draft
depends_on:
  - "030-seat-view"
  - "076-play-from-the-middle"
  - "082-share-divided-damage"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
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

# Spec 087: One click does not waste a card

## 1. Purpose

In two test games on 2026-12-30 both players lost their best card to one click. With two lands, a click on Deceit cast it for evoke without a question, Forge paid one blue and one black mana, and neither of its two effects happened, because each needs two mana of one color. In the saved games Deceit was evoked 548 times, and 125 times nothing came of it in that turn. The same games showed three more ways to lose something by accident: X from 0 to 10 whatever can be paid, lands that are hard to tap by hand, and a card that slides under the mouse just before a click. It serves "The engine does rules and arithmetic" in `INTENT.md`.

## 2. Non-goals

- A better choice of lands in general. Which lands pay is still Forge's decision, unless a card counts the colors or the person taps the lands.
- Taking back a spell or a tapped land.
- Forge's own AI. It pays as before.
- Cards that ask for a color in another way, such as converge or "for each color of mana spent".
- X above 10 for models and Claude agents. Their menu for X stays as it is.

## 3. Interfaces

**A new question of the table** for a card that counts colors, when it can be paid in more than one useful way:

    PAY for Deceit: which effect?

It is of the kind `choose`, one is picked, and each choice has the kind `text`. A choice is the text of the effect, or of the effects, that this way of paying turns on, as printed on the card:

    ? PAY for Deceit: which effect?  [choose 1]
        #0 {B}{B}: When this creature enters, if {B}{B} was spent to cast it, target opponent reveals their hand. ...
        #1 {U}{U}: When this creature enters, if {U}{U} was spent to cast it, return up to one other target nonland permanent to its owner's hand.

**X.** For a person the choices are `0` to the highest X that can be paid, and `min` is 0, so that `none` is an answer.

No answer that is sent to the server gets a new form.

## 4. Behavior

### Paying for a card that counts colors

This is for cards with a condition on the mana that was spent, which Forge writes as `Count$Adamant_N.COLOR` or `Count$Adamant.COLOR` (three of that color). There are 19.

1. Before the spell is paid, the table finds the conditions of the card and every set of them that can be paid for together, for the cost that was picked. For Deceit with six lands that can be both, for its evoke cost only one of them.
2. A set that is part of a larger one that can be paid is left out.
3. No set can be paid: Forge pays as today, and the page has said so before, see below.
4. One set is left: it is paid that way, without a question.
5. More than one is left: the question `PAY for ...`. It is asked after X and before the targets. A person can answer `none`, and then the card is not cast and nothing is tapped.
6. To pay a set means that the colors it needs are written into the cost, so that `{U/B}{U/B}` becomes `{B}{B}`, and `{4}{U/B}{U/B}` becomes `{2}{U}{U}{B}{B}`. That is one of the ways to pay the printed cost, never more and never less. Mana that floats counts as mana that can be spent.

This holds for a person, for a model and for a Claude agent. Without it, a model with this deck loses its card in the same way. Results of decks with such a card, `dimir` and `reanimator`, cannot be compared with older ones. `specs/README.md` says so.

### A click on a card with only an unusual cost

- When a card in your hand can be cast, but only for another cost than the one printed at its top right, such as evoke, a click opens the list of the card, as it does when there are several ways. The list has the one line `Cast Deceit with Evoke, {U/B}{U/B}`. A click there casts it.
- Below that line stands what the cost means, if the rules text of the card has a sentence about it in brackets, such as `If you do, it's sacrificed when it enters.`
- If none of the card's conditions on mana can be paid, the list also says `Not enough mana of one color: the effect will not happen.` The table tells the page with the word `idle` in the choice's `text`, after the name of the cost: `Evoke, idle`.
- A card in the graveyard, in exile or in the command zone is as before, because there every way is an unusual one.

### X

- A person gets only numbers that can be paid, with everything that Forge would count: lands, floating mana, Treasures and cheaper costs. So it can be more than 10.
- Below the numbers stands `Do not cast it`, which is the answer `none`. Then nothing is tapped and the question before comes again.
- If 0 is all that can be paid, the question still comes.

### Tapping lands yourself

- `Tap lands yourself` stays on until you cast something, pass, or press it again. Today it closes after each land.
- While it is on, a click on one of your lands, or on another permanent with a mana ability, taps it. If it can make more than one color, a small list asks which. It did not work in the test, although the lands had the gold outline: the builder has to find out why first, and write a test that fails.
- The list of buttons stays for the keyboard. It is in the order of the names and then of the colors, and a land that is tapped goes away without the others changing their order.
- The strip shows `Floating: {U}{B}` with what is in your mana pool, and `It is gone when this step ends.`

### Nothing slides under the mouse

- After the board has changed, a click of the mouse on a card counts only if the same card was there before the change, or if the mouse has moved by at least 5 pixels since. Otherwise the click does nothing.
- The same goes for the buttons in the strip and in the window for the choices.
- Touch and keyboard are as before, and so is the rule that a new question takes no click for 0.4 seconds.
- `Done` in the window for ordering triggers stays at one place while you pick.

### When things go wrong

If the table cannot work out the ways to pay, because Forge throws an error, the spell is paid as today. If a way that was offered cannot be paid after all, nothing is tapped, the page says `The game could not cast it.`, and the question before comes again.

## 5. Acceptance criteria

- **AC-1** Deceit, evoked with Swamp and a land for blue or black, is paid with two black, and the opponent discards. With Island and such a land it is two blue. No question comes. This test fails before the change.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::evokeTurnsOnItsEffect
- **AC-2** With two lands that each make blue or black the question comes with two choices, and each turns on its effect. `none` from a person leaves the card in the hand and the lands untapped.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::whichEffectToPayFor
- **AC-3** Cast for six mana, both effects happen when the lands allow it, without a question.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::bothEffectsWhenPossible
- **AC-4** With one Island and one Swamp the evoke is still offered, marked `idle`, and works as before.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::evokeWithoutAnEffect
- **AC-5** For each of the 19 cards the conditions are found, and the cost that is paid has the same mana value as the printed one. A card without a condition is paid as before.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::everyCardThatCountsColors
- **AC-6** X for a person goes up to what can be paid, for 0, 2 and 12, with a Treasure and with floating mana. `none` casts nothing. A model gets 0 to 10 as before.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::xThatCanBePaid
- **AC-7** An error while the ways are worked out ends no game, and the spell is paid as before.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::payingGoesOnAfterAnError
- **AC-8** A click on a card in the hand that can be cast only for evoke opens the list and sends nothing. The line in it sends the answer once. The words about the cost and about `idle` stand there. A card with its ordinary cost is cast with one click, as before.
  Check: tests/test_viewer.py::Seat.test_only_an_unusual_cost
- **AC-9** The question for the way to pay and the one for X have their words and `Do not cast it`, and send the right answers.
  Check: tests/test_viewer.py::Seat.test_how_to_pay
- **AC-10** With `Tap lands yourself` on, a click on a land taps it, a land with two colors asks, the mode stays on over the next question, and the buttons keep their order. It ends with a spell and with a pass.
  Check: tests/test_viewer.py::Seat.test_tap_lands_on_the_board
- **AC-11** After a card has left the hand, a click at the same place does not cast the card that is there now. After the mouse has moved 5 pixels it does. A touch and Enter work at once.
  Check: tests/test_layout.py::Layout.test_nothing_slides_under_the_mouse
- **AC-12** `Done` in the window for triggers has the same place before and after each pick, at 1440x813 and at 900x700.
  Check: tests/test_layout.py::Layout.test_done_stays_at_its_place
- **AC-13** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-14** It feels right.
  Check: manual: play decks/dimir.txt as Me, evoke Deceit with two lands, cast it with six, cast Day of Black Sun, and tap lands for a spell yourself

## 6. Context files

- `ClaudeController.java`: `playChosenSpellAbility` (X, targets, `playWithRollback`), `alternative`, `priority`, and `playSaFromPlayEffect`.
- Forge: `SpellAbility.copyWithManaCostReplaced`, `ComputerUtilMana.canPayManaCost`, and `Count$Adamant` in `res/cardsfolder`.
- `viewer.html`: `clicks`, `mark` (`q.taps`), `openList`, `panel` and `read`.
- `play.py`: how a model's question is answered. The new question is an ordinary one with one choice, so nothing has to change there. The builder tries it with a stand-in.

About 260 lines of code are expected, 110 of them in Java.

## 7. Open questions

1. **Does the question for the way to pay come for models too?** If not, they need a rule, such as the first way that can be paid. Suggestion: yes, ask them. It is a real choice in the game, and only two of our decks have such a card.
2. **Does a card with one unusual cost need a second click?** It costs one click each time for cards such as those with evoke, and only while the ordinary cost cannot be paid. Suggestion: yes, because the wrong click cannot be taken back.
3. **Is a click ignored until the mouse has moved?** Someone who wants to play two cards from the same place without moving the mouse has to move it a little. Suggestion: yes. In the test one player saw this often.
