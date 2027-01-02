---
id: "114-ask-before-an-extra-cost"
title: "Ask before an extra cost, such as casualty"
version: 2
status: implemented
depends_on:
  - "038-a-persons-seat"
  - "096-pay-costs-yourself"
  - "105-nothing-vanishes"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "src/forge-changes.patch"
  - "runtime.zip"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Person.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 114: Ask before an extra cost, such as casualty

## 1. Purpose

Casualty says: as you cast this spell, you **may** sacrifice a creature. On 2027-01-01 the owner could not cast such a spell without the sacrifice. Forge asks the player's controller whether to pay, and the table has no answer of its own for a person. So the answer of Forge's AI is used: always yes, as often as it can be paid. Since spec 096 the person then picks the creature, or takes the whole spell back.

The same happens with every cost that Forge adds while a spell is cast. In Forge's card files these are 116 cards, two of them in the decks that come with the project (Manifold Mouse, Winternight Stories):

| Keyword | Cards | What happens without being asked |
| --- | --- | --- |
| Casualty | 16 | a creature must be sacrificed |
| Conspire | 11 | two creatures are tapped |
| Offspring | 21 | the mana is spent |
| Multikicker, Replicate, Squad | 56 | the mana is spent, as many times as there is mana |
| Harmonize | 12 | a creature may be tapped |

After this spec a person decides. It is a repair of "you make the choices of your seat" (spec 038), which named this cost as open.

## 2. Non-goals

- What models, Claude agents and Forge's AI pay. Their games, questions and saved prompts do not change.
- Kicker, buyback and the other costs that are lines of their own in the menu of a card. They stay as they are.
- Convoke, improvise and delve.
- Advice on whether to pay.

## 3. Interfaces

**One new question of the table,** only for a person, of the kind `choose`:

    EXTRA for SOURCE: WHAT

`SOURCE` is the spell. `WHAT` is the keyword as the card has it, such as `Casualty 1` or `Squad {2}`. The choices are texts:

- For a cost that is paid once or not: `no`, then the cost in Forge's words, such as `sacrifice a creature with power 1 or greater`.
- For a cost that can be paid many times: `0`, `1`, `2` and so on, up to what can be paid.

`none` takes the spell back, as at the other questions while a spell is cast.

**Added in version 2, on the owner's yes of 2027-01-01.** The app must let this `none` through. `Person.answer` refuses `none` where a question has a minimum, and until now made an exception only for the titles of spec 096, `COST for`. The exception holds for `EXTRA for` too. Without it `Go back` was refused with `That is not an answer to this question.`, as a game through the page showed.

**In `ClaudeController.java`** an override of Forge's `chooseNumberForKeywordCost`. Nothing public is added beyond it.

## 4. Behavior

### When it is asked

1. Once for each such keyword of the spell, and before any cost is paid, so before the question of spec 096 which creature is sacrificed.
2. Only if the cost can be paid together with the spell's other costs. If it cannot, the spell is cast without it and nothing is asked.
3. A number is never offered that cannot be paid.
4. When Forge only tries out whether a spell can be cast, nobody is asked. Whether a spell is offered must not depend on an extra cost.
5. **Casualty X** asks for the number by itself: from 0, which is not paying, up to the greatest power among your creatures.
6. **Harmonize** asks which creature to tap, or none. The mana that is left to pay stands beside each choice.
7. With two such keywords on one spell there are two questions.
8. After `none` nothing is paid, tapped or sacrificed, and the question before comes again.

### On the page

- Title: `Casualty 1 for Rob the Archives: do you want to pay it?` For a number: `Squad {2} for Ultramarines Honour Guard: how many times?`
- The buttons for yes and no are `Cast it without`, always first, and the cost with a capital letter, such as `Sacrifice a creature with power 1 or greater`. Under them stands the keyword's reminder text, if Forge has one, so a new player reads what they get for it.
- The buttons for a number are the numbers. Under each stands what it costs in all: `{4}`.
- `Go back` is the answer `none`. Below it stands `Nothing has been paid yet.`

### Hidden information

The question goes only to the player who casts. The other seat sees what was paid once it is paid, as today.

### When something goes wrong

If the question cannot be built for a keyword, the cost is not paid, the spell is cast without it, and the log of the seat notes it. An optional cost is never paid without a yes. A page that is older than `runtime/` shows the question as a plain list.

## 5. Acceptance criteria

- **AC-1** In the real engine a person with a creature casts a spell with casualty without paying: the creature stays, and the spell is not copied. With a yes the creature that was picked is sacrificed and there is a copy. This test fails before the change.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::casualtyIsAChoice
- **AC-2** The same for conspire and offspring: a no taps nothing and spends nothing more than the spell's cost.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::anExtraCostIsAChoice
- **AC-3** For multikicker, replicate and squad the numbers go from 0 to what can be paid, and the number that was picked is paid, no more and no less.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::howOftenIsAChoice
- **AC-4** Casualty X and harmonize, each with a no and with a yes.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::casualtyXAndHarmonize
- **AC-5** Nothing is asked if the cost cannot be paid, and nothing while Forge tries out whether the spell can be cast. The spell is offered all the same.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::noQuestionWithoutAChoice
- **AC-6** `none` takes the spell back. Nothing is paid, the other seat's view and the pictures are as before, and the spell is offered again.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::anExtraCostIsTakenBack
- **AC-7** A seat that is not a person's gets no new question, and pays what it paid before.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::onlyAPersonIsAskedForExtras
- **AC-8** The titles, the buttons in their order, the reminder text, the sums under the numbers and `Go back`. Names and texts with HTML in them stay text.
  Check: tests/test_viewer.py::Seat.test_extra_costs
- **AC-9** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-10** It can be played.
  Check: manual: cast a spell with casualty, one with offspring and one with multikicker through the page, each with and without paying, and take one back
- **AC-11** The app passes `none` on to the table for a question that starts with `EXTRA for`, with a yes or no and with a number. For other questions with a minimum it is still refused. (Added in version 2.)
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java::anExtraCostIsTakenBack

## 6. Context files

- Forge: `GameActionUtil.addExtraKeywordCost`, `PlayerController.addKeywordCost` and `chooseNumberForKeywordCost`, the answer in `PlayerControllerAi`, and where `ComputerUtil` calls it while a spell is cast and while it only looks.
- `ClaudeController.java`: `chooseOptionalCosts`, `askOptionalCosts`, `affordable`, `about`, `TakenBack` and the questions of spec 096.
- Specs 038 and 096, the sections on optional costs. Both leave this question to Forge's AI.
- `viewer.html`: the titles of questions and `Go back` of spec 096.

## 7. Open questions

None
