---
id: "070-one-card-one-choice"
title: "One card is one choice, and a question says what the card does"
version: 3
status: implemented
depends_on:
  - "030-seat-view"
  - "038-a-persons-seat"
  - "062-play-with-a-commander-in-the-browser"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "runtime.zip"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/CommanderTest.java"
  - "tests/test_viewer.py"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 070: One card is one choice, and a question says what the card does

## 1. Purpose

In the first game with a friend's seat, one Nova Hellkite in exile was offered twice, as `(1 of 2)` and `(2 of 2)`, with the remark that the table does not tell them apart. A question asked for a target without saying what for, and another offered a trigger that could not be paid. After this spec none of the three happens to a person. It serves "follow what is happening and why" in `INTENT.md`.

Spec 071 has the page's side of that game. The two can be built in either order.

## 2. Non-goals

- Any change to `viewer.html` or to a Python program.
- Other texts for a model or a Claude agent. Only the repeated choice goes for them too.
- Telling two permissions apart in words. See "Two permissions".
- Fewer questions about the order of triggers.
- A way back after a target question has begun.

## 3. Interfaces

No new file, option or field. Two titles of a person's questions get more text after the colon. Their beginning stays, because the page, `play.py` and `coach.py` read it:

    TARGET for Optimistic Scavenger: Whenever ... put a +1/+1 counter on target creature.
    Use trigger? Spellbook Vendor: At the beginning of combat on your turn, you may pay {1}. ...

## 4. Behavior

### A spell is offered once

**Why it is there twice.** When a card may be cast from exile, from the graveyard or from the top of the library because something permits it, Forge finds the spell as it is and once more as the permitted one. Both have the same cost and the same permission. Spec 062 found this for the command zone and left the other zones alone.

**How common it is.** In 5,054 saved seat logs with 28,110 lists of actions, a spell was there twice 1,407 times, in 417 logs. Nova Hellkite was 1,233 of them. `play.py` drops equal lines before a model sees them, so only people and Claude agents were shown two.

**The rule.** `chooseSpellAbilityToPlay` leaves out a spell if one before it in the list has all of these the same:

- the card, by its id, and the face
- the cost
- the alternative cost and the set of optional costs
- the permission, that is the id of what `getMayPlay()` gives, or none
- whether it is cast face down (`isCastFaceDown()`)
- whether it is the prototype version (`hasParam("Prototype")`)

The description is not compared. When another card gives the permission, Forge writes `by Karador, Ghost Chieftain (7)` at the end of one description and twice at the end of the other, so equal spells would stay apart. Of Forge's 34,491 card files, twelve have a face with two spells of its own, and there the second always has a cost of its own (cleave).

**Face down and prototype are compared** because the rest can be equal. Proteus Machine costs {3} face up and {3} face down. When a card may be cast without paying, a prototype card is free in both sizes. The two lines of Proteus Machine still look the same, as before.

It holds in every zone and for every seat. It looks at spells only. The rule of spec 062 for abilities in the command zone stays as it is. Two cards of one name in your hand have two ids, so both stay.

**Two permissions stay two choices.** With Karador, Ghost Chieftain and Lurrus of the Dream-Den, a card in the graveyard may be cast because of either, and each allows it once a turn. Which one is used matters. Forge lists six spells there, and two are left. The page goes on to call them `(1 of 2)` and `(2 of 2)`.

### A question says what it is about

For a person's seat only:

- **A target for a trigger.** The title of `askTargets` ends with the ability's description. For most triggers that is empty. Then it ends with the trigger's own description, with the card's name in place of `CARDNAME`.
- **An optional trigger.** The title of `confirmTrigger` does the same.
- **Only the name again.** If the description is just the card's name, as with `Ethereal Armor: Ethereal Armor`, nothing stands after the colon. The page then says `Choose a target for Ethereal Armor.`
- **Hidden cards.** The text is the printed text of the trigger. If the card that asks is one that the seat may not see, the title stays as it is today.

The coach (spec 065) reads the same view, so it gets the longer title too. Its saved answers in `tests/` hold their own views and do not change.

### A trigger that cannot be paid

`confirmTrigger` asks about an optional trigger that has a cost, such as Spellbook Vendor's `you may pay {1}`. If a person cannot pay it, the table answers `no` by itself. It decides that with `ComputerUtilCost.canPayCost`, as for each spell it offers. In the friend's game both lands were tapped, the person said yes, and nothing happened.

A trigger without a cost is asked about as before. So is one of a model's seat.

### What was tried

On set up boards, with a throwaway test that is not in the repository:

| Board | Spells that Forge lists | After the rule |
| --- | --- | --- |
| Exile, one permission | 2, equal | 1 |
| Exile, at most one a turn | 2, equal | 1 |
| Exile, for free | 1 | 1 |
| Top of the library, Future Sight | 2, equal | 1 |
| Graveyard, Karador | 2, equal | 1 |
| Graveyard, Karador and Lurrus | 6, three for each | 2 |
| Graveyard, flashback | 1 | 1 |
| Hand, with warp | 2, with different costs | 2 |

The rule itself, the titles and the check of the cost were not tried.

### Other files

- `src/forge-changes.patch` and `runtime.zip` are rebuilt, for this spec alone.
- `docs/ARCHITECTURE.md`: the sentence about the command zone now speaks of every zone.
- `specs/README.md`: a backlog item for two permissions that the page cannot name.

**Size.** About 40 lines in one code file.

## 5. Acceptance criteria

- **AC-1** Each row of the table in "What was tried" gives its last column, by the table's text and by the view.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aSpellIsOfferedOnce
- **AC-2** The same boards give the same numbers for a seat that is not a person's.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aSpellIsOfferedOnceToEverySeat
- **AC-3** Nothing else goes: two equal cards in hand, Proteus Machine face up and face down, a prototype card in both sizes when it is free, both faces of a card, each set of optional costs, two abilities of one permanent with the same cost, and the commander of spec 062 with its own rule.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::differentChoicesStay
- **AC-4** A person's target question for a trigger of Optimistic Scavenger and of Nova Hellkite has the trigger's text in the title. For Ethereal Armor nothing stands after the colon. A seat that is not a person's gets today's titles.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::targetQuestionsSayWhatFor
- **AC-5** With one untapped land a person is asked about Spellbook Vendor's trigger, with its text. With none the answer is no and there is no question. A model's seat is asked in both cases.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aTriggerThatCannotBePaidIsNotAsked
- **AC-6** A title never holds the text of a card that the seat may not see.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::titlesKeepHiddenCards
- **AC-7** The page shows the new titles as `Choose a target for Nova Hellkite: ...` and, as it does today for a trigger with text, `Use trigger? Spellbook Vendor: ...`, without `CARDNAME` and without a number in brackets.
  Check: tests/test_viewer.py::Page.test_titles_of_triggers
- **AC-8** The saved prompts match, and no file in `tests/prompts/` is changed.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-9** The published patch holds the same controller as the source.
  Check: tests/test_safety.py::Sources.test_patch_holds_the_same_controller
- **AC-10** `runtime.zip` has the new table.
  Check: manual: after `make runtime`, unpack the new `runtime.zip` into an empty folder. `cmp` finds no difference between its `ClaudeController` classes, inner ones included, and a fresh build. Then `make smoke` names a winner.

## 6. Context files

- `ClaudeController.java`: `chooseSpellAbilityToPlay`, `askTargets`, `confirmTrigger`, `about`, `src` and `secret`.
- `specs/062-play-with-a-commander-in-the-browser.md`: "It is there twice", and `CommanderTest.theCommanderIsOfferedOnce`. Its last lines say that two ways to a spell in the graveyard are two choices. With two copies of Karador that stays true.
- `viewer.html`: `TITLES`, `about` and `question`.
- `play.py` and `coach.py`: where they read `TARGET for`.

## 7. Open questions

None
