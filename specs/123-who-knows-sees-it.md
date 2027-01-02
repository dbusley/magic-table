---
id: "123-who-knows-sees-it"
title: "Who knows a card sees its name, and the table asks what Forge decided"
version: 1
status: draft
depends_on:
  - "099-take-a-spell-back"
  - "101-commander-and-the-board-in-view"
  - "114-ask-before-an-extra-cost"
  - "116-order-for-scry-and-targets-of-modes"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/forge-changes.patch"
  - "runtime.zip"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "viewer.html"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "tests/test_viewer.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 123: Who knows a card sees its name, and the table asks what Forge decided

## 1. Purpose

From the games of 2027-01-01:

- A player searched with Imperial Seal and put the card on top of the library. Nothing on the page said so, to either player.
- A player tapped Phyrexian Tower by hand, did nothing with the mana and could not take it back.
- A new player did not know that an attack was possible. The question came only after a click on `Pass`.
- Forge chose the target of a copy and the keyword from Manifold Mouse, without asking the player.
- The lists did not say that an extra cost was paid, told a copy as a second cast, and did not say whose creature died.

This serves "two players, one real game" and "follow what is happening and why" in `INTENT.md`.

## 2. Non-goals

- Anything that a model, a Claude agent or Forge's AI is asked or told. Their choices, texts and saved prompts stay as they are.
- Scry and surveil (specs 115 and 116), and the cards put back after a mulligan.
- Remembering where a known card lies later on. It is told once, when it is put there.
- Taking back anything but mana: a land that was played, a spell, an attack.
- Advice on whether an attack is good.
- How attackers look while they are chosen.

## 3. Interfaces

**A picture (`Duel.java`)** gets `placed`, a list of what was put into a library since the last picture. It is left out when empty:

    "placed":[{"by":"Ben","of":"Ben","at":"top","i":57,"n":"Necropotence","to":["Ben"]}]

`by` is the player who put it there, `of` the owner of the library, `at` is `top`, `bottom` or a number from 2 for the place from the top. `to` lists the players who know the card.

**The app (`Table.java`)** passes it on to a reader without `to`, and with `i` and `n` only if the reader's name is in `to`. So everybody else reads `{"by":"Ben","of":"Ben","at":"top"}`. The live page for two AIs and a finished game have all of it.

**`SeatView.Question`** gets one more field, the last one: `List<Integer> attackers`, the numbers of the person's creatures that could attack if they went to combat now. It is filled only for a person's priority in their own first main phase with an empty stack.

**`SeatView.Choice`**: a new kind `untap`, with the card that is to be untapped. Its `id` is `#` and a number like the others.

**`SeatView.OnStack`** gets two more fields, the last ones: `boolean copy`, and `List<String> paid`, the extra costs that were paid, in the words of spec 114, such as `Casualty 1` or `Multikicker {1}, 2 times`. In a picture they are `cp` and `pd`, left out when `false` or empty.

Two questions are new for a person: `TARGET for the copy of NAME`, and `KEYWORD for NAME`. Both are answered with one id.

## 4. Behavior

### A card that is put into a library

- The lists, the gold line and the log say it once. Whoever knows the card reads its name:

| Who | What happened | The sentence |
| --- | --- | --- |
| The one who put it there | Vampiric Tutor | `You put Necropotence on top of your library.` |
| The other player | the same | `Ben put a card on top of their library.` |
| Everybody | Worldly Tutor, which reveals it | `Ben put Craterhoof Behemoth on top of their library.` |
| The owner, and everybody | a creature on the board is put there by the other player | `Ben put your Serra Ascendant on top of your library.` |

- For the bottom it is `on the bottom of`, for another place `into their library, 3rd from the top`. Several unknown cards of one effect are one sentence: `Ben put 2 cards on top of their library.`
- **Who knows a card:** all players, if it lay face up on the battlefield, on the stack, in a graveyard, in exile or in the command zone, or if the effect revealed it. Otherwise the players to whom Forge showed it: the one who chose it, and the owner if it came from the owner's hand. Nobody, if it was put there unseen or by chance.
- A face-down card on the battlefield is known to the player who controlled it only.
- If the library is shuffled after that in the same effect, nothing is told: nobody knows the place any more. Vampiric Tutor shuffles first, so it is told.
- In doubt the table names nobody in `to`.
- Forge's sentence on the stack says `reveals it` for some searches that reveal nothing, such as Imperial Seal. If a search of a library reveals nothing, the stack shows the card's own rules text instead.

### Untapping what was tapped by mistake

- A land or another permanent that a person tapped by hand for mana can be untapped again, as long as all of its mana is still there and the person has done nothing since but tap and untap by hand.
- A click on the tapped card does it. It has the gold edge, and `Untap Phyrexian Tower` stands in its list of choices. Then the mana is gone from the pool and the card is as before.
- It is not offered if making the mana did anything else: a life was paid, damage was dealt, a counter was used, something was sacrificed, or an ability triggered.
- It ends with the next spell, ability, land or `Pass`. Mana from several permanents can be taken back in any order.
- The other player sees the card tapped and then untapped, as at a real table, and gets no question.

### One can see that an attack is possible

- While `attackers` is not empty, each of those creatures has a small sword on its card, with `can attack this turn` at the mouse, and the strip says `2 of your creatures can attack.`
- The button `Pass this phase` is then called `Go to attack`. It sends the same as before.
- With creatures, none of which can attack, the strip says why, if there is one reason for all: `Your creatures came this turn and cannot attack yet.` or `Your creatures are tapped.` With several reasons: `None of your creatures can attack this turn.` Without a creature it says nothing.
- Attackers that are picked step forward by a third of their height, toward the other player, and the button says `Attack with 2`. They cover no card that can be picked.

### Questions that Forge answered

- **The target of a copy.** If a person gets a copy and may choose new targets for it, they are asked for each copy: `Choose the target for the copy of Light 'Em Up.` The first choice is `Keep Grizzly Bears`, if that is still legal. With only one legal target nothing is asked. A spell with several targets asks for one after the other.
- **A keyword to choose,** such as from Manifold Mouse: `Which one does Goblin Guide get?` with `Double strike` and `Trample`.
- **A number** (multikicker, replicate, squad) shows the reminder text of the card under the question, as spec 114 does for yes and no. So the person reads what paying once gives.
- The list "What Forge decides for you" on the page and in the README no longer names these two.

### What the lists say

- `Ben cast Light 'Em Up and paid Casualty 2.`
- `Ben got a copy of Light 'Em Up.` in place of a second `cast`.
- A card that leaves the battlefield always says whose it was: `Ben's Manifold Mouse went to the graveyard.` If the page cannot tell, the line stays as it is.

### Hidden information

- The name of a card in a library goes to the players in `to` and to nobody else: not into the other seat's view, its log, its live picture, a file that the app serves during the game, or an error message. The answers to the other player are the same, byte for byte, whichever card was chosen.
- Spec 049 keeps the lines of Forge's log that name such cards hidden during a game. That stays.
- `attackers`, `untap` and the two questions go only to the person who is asked.

### When something goes wrong

- If the table cannot tell where a card went or who saw it, it says nothing about it and the game goes on.
- If Forge refuses to take back the mana, the card stays tapped, the mana stays, and the strip says `This cannot be untapped any more.`
- If `runtime/` is older than the page, the new fields are missing and the page is as before this spec.

## 5. Acceptance criteria

- **AC-1** In the real engine `placed` and `to` are right for Vampiric Tutor, Worldly Tutor, Brainstorm, a creature that is put on top by the other player, one on the bottom, and one third from the top. Nothing is told after a shuffle, for scry and for a mulligan.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::whoKnowsACardInTheLibrary
- **AC-2** The app gives the name only to the players in `to`. With two different cards chosen, all answers to the other player are the same byte for byte, a friend's too.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::onlyWhoKnowsSeesTheCard
- **AC-3** The sentences of the table above, for the one who put it, the other one, the top, the bottom and another place, and for several cards, each told once.
  Check: tests/test_viewer.py::Page.test_a_card_on_top_of_the_library
- **AC-4** A land and a mana stone are untapped again, in any order. The pool and the board are as before, and the other seat is asked nothing.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aTapIsTakenBack
- **AC-5** It is not offered after a part of the mana was spent, after another action, for mana that cost life or a sacrifice, and when a trigger came of it.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aTapThatCounted
- **AC-6** `attackers` is right with a creature that is tapped, one that came this turn, one with haste, one with defender and one that an Aura holds back. It is empty in other phases and for others than a person.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::whoCouldAttack
- **AC-7** The sword, the sentences, `Go to attack` and `Attack with 2`, and the click that untaps. What is sent is as before.
  Check: tests/test_viewer.py::Seat.test_go_to_attack
- **AC-8** Attackers that step forward cover no card that can be picked, at 1440x813, 1280x720 and 390x844.
  Check: tests/test_layout.py::Layout.test_attackers_step_forward
- **AC-9** The target of each of two copies is asked and used. `Keep` keeps it, and with one legal target nothing is asked.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::targetsOfACopy
- **AC-10** Manifold Mouse asks for the keyword, and the creature gets the chosen one.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::chooseAKeyword
- **AC-11** `copy` and `paid` are right for casualty, multikicker twice, a copy, and a spell without either. The lists say it in the words above, and say whose card left the battlefield.
  Check: tests/test_viewer.py::Page.test_extra_costs_and_copies_in_the_lists
- **AC-12** The stack shows the rules text for Imperial Seal and Forge's sentence for Worldly Tutor. The question for a number has the reminder text, and none is made up for a card without one.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::honestWordsForASearch
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aNumberSaysWhatItBuys
- **AC-13** Models, Forge's AI and Claude agents are asked as before, and the saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-14** A game on two pages: Vampiric Tutor and Worldly Tutor are cast, a land is untapped, and a copy is aimed. Each page says what its player may know.
  Check: manual: an agent plays both pages

## 6. Context files

- `ClaudeController.java`: `chooseSpellAbilityToPlay`, `priority` and `tapped` for the taps by hand, `reveal`, `askTargets`, and `pick`. It gets `chooseKeywordForPump` and the choice of targets for copies, which today come from Forge's AI, its parent class.
- In Forge: `SpellAbility.undo` and `isUndoable`, `ManaPool.accountFor`, `MagicStack.undo`, `ChangeZoneEffect` (the order of shuffling, placing and revealing), `CopySpellAbilityEffect` with `MayChooseTarget`, `PumpEffect` with `KWChoice`, and `CombatUtil.canAttack`.
- `Table.java`: `seen`, which copies a list of fields and nothing else. `OpenLog.java`, which decides on lines of the log and is not changed.
- `viewer.html`: `tellSince`, `entryLines`, `wentBy`, the strip, and `skips`.
- Spec 099 takes back spells, and says that lands tapped by hand are not its matter. Spec 108 changes the same lists later: its sentences stay true.

About 330 lines of code are expected, about 190 of them in Java. If it grows past 450, stop and follow rule 8.

## 7. Open questions

1. **Who else sees a card that goes from a hand to the top, as with Brainstorm?** Suggestion: only its owner sees the name. The other player reads `put 2 cards on top of their library`.
2. **Until when can a tap be taken back?** Endstep allows it until priority passes. Suggestion: until the player does anything else than tap by hand. That is simple, and nobody can have gained anything by then.
3. **Is each copy asked for its target?** With a replicate of 4 that is four questions. Suggestion: yes, each with `Keep` as the first choice, because aiming each copy is what the card is for.
