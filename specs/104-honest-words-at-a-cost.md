---
id: "104-honest-words-at-a-cost"
title: "Honest words and buttons where a person pays"
version: 1
status: draft
depends_on:
  - "096-pay-costs-yourself"
  - "101-commander-and-the-board-in-view"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Person.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java"
  - "runtime.zip"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "docs/ARCHITECTURE.md"
  - "README.md"
  - "specs/README.md"
---

# Spec 104: Honest words and buttons where a person pays

## 1. Purpose

Since spec 096 a person picks what pays a cost. Three rounds of play through the real page on 2026-12-31 showed that this works, but that some words there are wrong. `Go back` stands where nothing can be taken back, and `None` casts a spell for nothing. This serves "two players, one real game" in `INTENT.md`: a player must be able to trust a button.

## 2. Non-goals

- What is offered, and errors that end a game: spec 103. Build that one first, because both change `ClaudeController.java`.
- Taking back a spell at its target, mode or X: spec 099.
- Choosing which lands pay. Automatic payment stays as it is.
- Costs that Forge still pays by itself, such as convoke, improvise and delve.
- Anything that a model, a Claude agent or Forge's AI is asked.

## 3. Interfaces

`SeatView.Question` gets one more field, `String none`, the last one. It says what the answer `none` does at a question whose title starts with `COST for `:

| `none` | Meaning |
| --- | --- |
| `back` | The spell or ability is taken back. Nothing has happened. |
| `unpaid` | The cost is not paid, and the effect goes on without it. |
| `lost` | The card is not cast, and the chance to cast it is gone. |
| `no` | `none` is not an answer. The cost must be paid. |
| `""` | Every other question. |

The short constructor of `Question` stays and sets `""`. No new options or protocol lines.

## 4. Behavior

### The button at a cost

| `none` | Button | Under the mouse |
| --- | --- | --- |
| `back` | `Go back` | `Nothing has been paid yet.` |
| `unpaid` | `Do not pay` | `The effect goes on without it.` |
| `lost` | `Do not cast it` | `You cannot cast it later this way.` |
| `no` | no button | |

- The app takes `none` at a cost only where the field allows it. If the field is missing, because `runtime/` is older than the page, all is as before this spec.
- **A cost that Forge calls mandatory is not a question of yes or no.** Egon, God of Death asks at once which two cards are exiled, with no button to refuse. If it cannot be paid, nothing is asked and the card's text goes on.
- **Discarding as a cost** of a spell or ability, as for Cathartic Reunion and Trade Routes, is asked like the other costs, with `Go back`. Discarding as an effect is asked as today.

### Words

- **Any number of targets.** Where a spell may have no target at all, the button says `No target`, with `It is cast all the same, and does nothing to anyone.` at the mouse. `None` is not used there.
- **X that is paid with life** says so: `Choose X for Fire Covenant. You pay X life.`
- **Two or more counters** are one question with their number: `Remove 2 +1/+1 counters for Ensign Harry Kim.` If there are exactly as many as are needed, nothing is asked.
- **Cards to exile for escape** have a count, `4 of 5`, as evidence has its total. With one too many, `Done` is off and the count says `6 of 5, take one back`.
- **After going back,** the sentence about the stack is the same as before the try: `Your ability of Vampiric Rites is on the stack.`, not `Your Vampiric Rites is on the stack.`
- **A card whose needed cost cannot be paid** gives its reason at a click, as the README promises: `You cannot pay: sacrifice a creature.`

### The list of cards in a graveyard

- While cards are picked, no entry changes its place.
- At 390x844 at least three entries are in sight together with the total and the buttons.
- With the keyboard, also backwards with Shift and Tab, the entry with the focus is never under the bar.

### What died

If another creature came in and died between two pictures, "Since your last choice" names the one that the log names.

**Hidden information.** The new field goes only to the seat that is asked. While a person picks and after going back, the other seat's view, the pictures and the log are the same as if nothing had been clicked.

## 5. Acceptance criteria

- **AC-1** The field is `back` for a spell and for an ability from the hand or battlefield, `unpaid` for Vampire Gourmand, `lost` for a card that an effect lets you cast now, and `no` for a cost that must be paid. Each answer does what it says.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::whatNoneDoesAtACost
- **AC-2** The app refuses `none` where the field is `no`, takes it at the other three, and treats a question without the field as before.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java::noneOnlyWhereItIsAllowed
- **AC-3** The page shows the button and the words of the table for each value, and none for `no`.
  Check: tests/test_viewer.py::Page.test_button_at_a_cost
- **AC-4** Egon, God of Death asks for two cards without a yes or no, and with one card in the graveyard asks nothing.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aMandatoryCostIsNotOptional
- **AC-5** Cathartic Reunion and Trade Routes can be taken back at the discard: hand, lands and stack are as before. Discarding as an effect has no such button.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aDiscardCanBeTakenBack
- **AC-6** Two counters are one question with the number, and exactly enough counters are no question.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::countersAreCounted
- **AC-7** The words for no target, X as life, the count for escape, the stack after going back, and the reason for a cost that cannot be paid.
  Check: tests/test_viewer.py::Page.test_words_at_a_cost
- **AC-8** With 28 cards in the graveyard no entry moves while five are picked, at 1440x813 and 390x844. Three entries are in sight at 390x844, and the focus is never hidden.
  Check: tests/test_layout.py::Layout.test_graveyard_list_stays_still
- **AC-9** The creature that is named as lost is the one in the log, also if another came and died first.
  Check: tests/test_viewer.py::Page.test_names_what_died
- **AC-10** The other seat's view and the pictures are the same byte for byte, whether a cost was started and taken back or not.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aCostTakenBackIsNotSeen
- **AC-11** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-12** One game through the real page, app and table: each of the four kinds of `none` is clicked once.
  Check: manual: play with cards such as Village Rites, Vampire Gourmand, Egon and Cathartic Reunion, and click each button.

## 6. Context files

- `ClaudeController.java`: `ask` makes the title of a cost and sets `takesBack`. `playChosenSpellAbility` takes back. `playSpellAbilityNoStack`, `payCombatCost` and `payCostToPreventEffect` go on unpaid. `playSaFromPlayEffect` loses the chance. `payCostToPreventEffect` passes a fixed `false` where the cost knows if it is mandatory. `counters` never compares what there is with what is needed.
- `viewer.html`: `costWords`, `onStack`, `kindOnTop` and the button `Go back` in the strip.
- `Person.java`: `answer`.

About 200 lines of code are expected.

## 7. Open questions

1. **Should `No target` ask once more before it casts the spell for nothing?** The word is honest then, but a slip still costs a card. Suggestion: no second question, because `Take it back` will stand beside it once spec 099 is built.
2. **Should the coach's wrong reading of a face-down card's number be repaired here?** `coach.py` looks for digits only, and Forge writes `H3`. Suggestion: no. It belongs to what the coach reads, so it goes to spec 091 if you agree to that change there, or waits.
