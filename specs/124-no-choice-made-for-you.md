---
id: "124-no-choice-made-for-you"
title: "Untap a mistake, see that you can attack, and aim your own copies"
version: 1
status: draft
depends_on:
  - "101-commander-and-the-board-in-view"
  - "114-ask-before-an-extra-cost"
  - "117-a-done-button-you-cannot-miss"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/forge-changes.patch"
  - "runtime.zip"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "viewer.html"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "README.md"
  - "specs/README.md"
---

# Spec 124: Untap a mistake, see that you can attack, and aim your own copies

## 1. Purpose

From the games of 2027-01-01:

- A player tapped Phyrexian Tower by hand, did nothing with the mana and could not take it back.
- A new player did not know that an attack was possible. The question came only after a click on `Pass`.
- Forge chose the target of a copy and the keyword from Manifold Mouse, without asking the player.
- A question for a number did not say what paying once gives.

This serves "two players, one real game" in `INTENT.md`: a person makes their own choices.

## 2. Non-goals

- Anything that a model, a Claude agent or Forge's AI is asked or told.
- Taking back anything but mana: a land that was played, a spell, an attack.
- Advice on whether an attack is good.
- What the lists say about copies and costs: spec 123.

## 3. Interfaces

**`SeatView.Question`** gets one more field, the last one: `List<Integer> attackers`, the numbers of the person's creatures that could attack if they went to combat now. It is filled only for a person's priority in their own first main phase with an empty stack, and left out when empty.

**`SeatView.Choice`** has a new kind `untap`, with the card that is to be untapped. Its `id` is `#` and a number like the others.

Two questions are new, for a person only. Both are of the kind `pick` and take one id:

    TARGET for the copy of NAME
    KEYWORD for SOURCE: CREATURE

For a face-down creature, CREATURE is `a face-down creature`.

## 4. Behavior

### Untapping what was tapped by mistake

- A permanent that a person tapped by hand for mana can be untapped again, as long as all of its mana is still there and the person has done nothing since but tap and untap by hand.
- A click on the tapped card does it. The card has the gold edge, and `Untap Phyrexian Tower` stands in its list of choices. Its mana is gone from the pool, and mana that was paid for it, as for a Signet, is in the pool again.
- Several can be taken back in any order, as far as the mana is still there. So the land that paid for a Signet can be untapped after the Signet, not before.
- It is not offered if making the mana did anything else: a life was paid, damage was dealt, a counter was used, something was sacrificed, or an ability triggered. Nor if Forge says that it cannot be undone.
- It ends with the next spell, ability, land or `Pass`, also if that spell is then taken back.
- The other player sees the card tapped and then untapped, as at a real table, and is asked nothing.

### One can see that an attack is possible

- While `attackers` is not empty, each of those creatures has a small sword on its card, with `can attack this turn` at the mouse, and the strip says `2 of your creatures can attack.`
- The button `Pass this phase` is then called `Go to attack`. It sends the same as before.
- With creatures, none of which can attack, the strip says why, if the page knows one reason for all: `Your creatures came this turn and cannot attack yet.` or `Your creatures are tapped.` Otherwise: `None of your creatures can attack this turn.` Without a creature it says nothing.
- While attackers are picked, those that are picked step forward by a third of their height, toward the other player. They cover no card that can be picked.
- The main button then says `Attack with 2`. This changes the word `Done` of specs 101 and 117 for attacks with at least one creature, and nothing else about that button. Without one it is `Done` as there.

### Questions that Forge answered

- **The target of a copy.** If a person gets a copy and may choose new targets for it, they are asked for each copy, before it goes on the stack: `Choose the target for the copy of Light 'Em Up.` The first choice is `Keep Grizzly Bears`, if that is still legal. If there is nothing to choose, because only the old target is legal, nothing is asked. If the old one is not legal and one other is, that one is taken.
- A copy with several targets asks for one after the other. Damage that is divided stays divided as it was: the rules do not let it change.
- **A keyword to choose,** such as from Manifold Mouse: `Which one does Goblin Guide get?` with `Double strike` and `Trample`.
- **A number** (multikicker, replicate, squad) shows the card's reminder text under the question, as spec 114 does for yes and no. If the card has none, nothing is made up.
- The list "What Forge decides for you" on the page and in the README no longer names the target of a copy and the keyword.

### Hidden information

- `attackers`, `untap` and the questions go only to the person who is asked. The other player reads `Waiting for Ada`, as for any question.
- The coach reads what it read before. It is not asked for help with the two new questions.

### When something goes wrong

- If Forge refuses to take back the mana, the card stays tapped, the mana stays, and the strip says `This cannot be untapped any more.`
- If a copy's targets cannot be asked, the copy keeps the old ones and the game goes on.
- If `runtime/` is older than the page, the new fields are missing and the page is as before this spec.

## 5. Acceptance criteria

- **AC-1** A land and a Signet paid with another land are untapped again, and the lands in any order that the rule allows. The pool and the board are as before, and the other seat is asked nothing.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aTapIsTakenBack
- **AC-2** It is not offered after a part of the mana was spent, after another action, for mana that cost life or a sacrifice, when a trigger came of it, and for an amount that is counted.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aTapThatCounted
- **AC-3** `attackers` is right with a creature that is tapped, one that came this turn, one with haste, one with defender and one that an Aura holds back. It is empty in other phases.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::whoCouldAttack
- **AC-4** The target of each of two copies is asked and used. `Keep` keeps it. With nothing to choose, nothing is asked. A copy whose old target is gone goes to the only other one.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::targetsOfACopy
- **AC-5** Manifold Mouse asks for the keyword, and the creature gets the chosen one.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::chooseAKeyword
- **AC-6** In the same positions, a seat that is no person gets none of the new questions, choices and fields.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::onlyAPersonGetsTheseChoices
- **AC-7** The coach and the other player get none of the new fields.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::newChoicesStayWithTheirSeat
- **AC-8** The sword, each sentence about attacking, `Go to attack`, `Attack with 2` and `Done`. What is sent is as before.
  Check: tests/test_viewer.py::Seat.test_go_to_attack
- **AC-9** A click on a tapped land untaps it, the two questions are shown in the words above, and a number has its reminder text.
  Check: tests/test_viewer.py::Seat.test_untap_and_new_questions
- **AC-10** Attackers that step forward cover no card that can be picked, at 1440x813, 1280x720 and 390x844.
  Check: tests/test_layout.py::Layout.test_attackers_step_forward
- **AC-11** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-12** A game through the real page: a land is untapped, an attack is found without help, and two copies are aimed.
  Check: manual: an agent plays it

## 6. Context files

- `ClaudeController.java`: `chooseSpellAbilityToPlay`, `priority` and `tapped` for the taps by hand, `askTargets`, which clears the old targets first, and `pick`. It gets `chooseKeywordForPump`, which gives the source and the creature.
- **Copies:** Forge's AI picks their targets in `PlayerControllerAi.orderAndPlaySimultaneousSa`, in a method that a class of ours cannot replace. A way that looks possible and was not tried: ask in `orderSimultaneousSa`, which gets the copies first, and then call `setMayChooseNewTargets(false)`, so that Forge does not choose again.
- **Untapping:** `SpellAbility.undo` on the chosen ability, then `ManaRefundService` and `MagicStack.clearUndoStack`. `MagicStack.undo` takes back only the newest one.
- `CombatUtil.canAttack`. `Table.java`: `forCoach`. `viewer.html`: the strip, `skips`, `Attack with all`.

About 260 lines of code are expected.

## 7. Open questions

1. **Until when can a tap be taken back?** Suggestion: until the player does anything else than tap by hand. That is simple, and nobody can have gained anything by then.
2. **Is each copy asked for its target?** With a replicate of 4 that is four questions. Suggestion: yes, each with `Keep` as the first choice, because aiming each copy is what the card is for.
3. **Does the strip also say why nobody can attack?** It helps a new player and is one more line each turn for you. Suggestion: yes.
