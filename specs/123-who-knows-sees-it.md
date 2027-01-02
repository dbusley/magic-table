---
id: "123-who-knows-sees-it"
title: "Who knows a card sees its name, and the lists say what was paid"
version: 1
status: draft
depends_on:
  - "101-commander-and-the-board-in-view"
  - "105-nothing-vanishes"
  - "114-ask-before-an-extra-cost"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/forge-changes.patch"
  - "runtime.zip"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "viewer.html"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "tests/test_viewer.py"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 123: Who knows a card sees its name, and the lists say what was paid

## 1. Purpose

From the games of 2027-01-01:

- A player searched with Imperial Seal and put the card on top of the library. Nothing on the page said so, to either player. The sentence on the stack said that the card is revealed, which is not true.
- The lists did not say that an extra cost was paid, told a copy as a second cast, and did not say whose creature died.

The owner's rule, as in Arena: a card is named to all who know it. With Vampiric Tutor that is the one who cast it, with Worldly Tutor it is everybody.

This serves "follow what is happening and why" in `INTENT.md`.

## 2. Non-goals

- Anything that a model, a Claude agent, the coach or Forge's AI reads or is asked. They read what they read before.
- Scry and surveil (specs 115 and 116), a mulligan, and cards that only change their places in the library, as with Ponder.
- Remembering where a known card lies later on. It is told once, when it is put there.
- Choosing the order in which several cards go on top. Forge picks it today.
- What a person is asked or may do: spec 124.

## 3. Interfaces

**A picture (`Duel.java`)** gets three lists of what happened since the last picture, each left out when empty:

    "placed":[{"by":"Ben","of":"Ben","at":1,"i":57,"n":"Necropotence","to":["Ben"]}]
    "paid":[{"by":"Ben","n":"Light 'Em Up","what":["Casualty 2"]}]
    "copied":[{"by":"Ben","n":"Light 'Em Up"}]

- `placed`: `by` is the player whose spell or ability did it, `of` the owner of the library. `at` is the place from the top, from 1, or 0 for the bottom. `to` lists the players who know the card. `to` is left out when all know it.
- `paid`: the extra costs in the words of spec 114, such as `Casualty 2` or `Multikicker {1}, 2 times`.

**The app (`Table.java`)** builds a new entry for each reader from these fields and no others. `to` is never passed on. `i` and `n` are passed on if `to` is missing in the picture, or if the reader's name is in it. Everybody else reads `{"by":"Ben","of":"Ben","at":1}`. Who only watches is in no `to`. A picture with one of the three lists is kept, even if nothing else in it has changed.

The page for two AIs and a finished game have all of it, as they have the hands.

## 4. Behavior

### A card that is put into a library

The lists, the gold line and the log say it once:

| Who reads | What happened | The sentence |
| --- | --- | --- |
| The one who did it | Vampiric Tutor | `You put Necropotence on top of your library.` |
| The other player | the same | `Ben put a card on top of their library.` |
| Everybody | Worldly Tutor, which reveals it | `Ben put Craterhoof Behemoth on top of their library.` |
| Its owner | the other player puts a creature there | `Ben put your Serra Ascendant on top of your library.` |
| The one who did it | Brainstorm | `You put Opt and Shock on top of your library. Opt is drawn first.` |
| The other player | the same | `Ben put 2 cards on top of their library.` |

- For the bottom it is `on the bottom of`, for another place `into their library, 3rd from the top`.

**Who knows a card:**

- All players, if it lay face up on the battlefield or on the stack, or if it lay in a graveyard, in exile face up or in the command zone.
- All players, if the effect revealed it, or if it left the battlefield face down: the rules reveal it then.
- Otherwise the players to whom Forge showed it: who chose it, and its owner if it came from the owner's hand.
- Nobody, if it was put there unseen or by chance. In doubt, nobody.
- **A commander is the exception.** Spec 101 says that one that goes to a library is named nowhere. So `to` has its owner alone, and the others read `a card`.

**When it is told:** only when the spell or ability has finished, or the cost is paid. Forge moves a card first and reveals it or shuffles after that, and a picture can be taken in between. If a library was shuffled after the card was put there, its entry is dropped, as nobody knows the place any more. Vampiric Tutor shuffles first, so it is told.

If the table already told a person that this card was revealed (`You were shown`), it is told once, with the sentence above.

### What the lists say

- `Ben cast Light 'Em Up and paid Casualty 2.` Also if nobody could respond, so that the spell was never seen on the stack.
- `Ben got a copy of Light 'Em Up.` in place of a second `cast`.
- A card that leaves the battlefield always says whose it was: `Ben's Manifold Mouse went to the graveyard.` If the page cannot tell, the line stays as it is.
- **The stack** shows the card's own rules text in place of Forge's sentence, if the spell or ability searches a library, puts the card back into it and reveals nothing. Only the page does this, from the text that it has.

### Hidden information

- The name of a card in a library goes to the players who know it and to nobody else: not into the other seat's view or text, its log, its pictures, a file that the app serves during the game, or an error message. Whichever card was chosen, all of that is the same for the other player, byte for byte.
- The coach gets none of the three lists.
- Spec 049 keeps Forge's own lines about such cards hidden during a game. That stays.

### When something goes wrong

- If the table cannot tell where a card went, it says nothing about it and the game goes on. If it cannot tell who saw it, nobody is in `to`.
- If `runtime/` is older than the page, the lists are missing and the page is as before this spec.

## 5. Acceptance criteria

- **AC-1** In the real engine `placed` and `to` are right for Vampiric Tutor, Worldly Tutor, Brainstorm, a creature that the other player puts on top, a face-down one, a commander, one on the bottom and one third from the top. Nothing is told for a card that is shuffled away, for scry and for a mulligan.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::whoKnowsACardInTheLibrary
- **AC-2** A picture that is taken after the move and before the reveal or the shuffle has no `placed`.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::nothingIsToldHalfway
- **AC-3** Two games that differ only in the card that is chosen give the other seat the same view, text, log and errors, byte for byte.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::theOtherSeatCannotTell
- **AC-4** The app gives `i` and `n` only to those who know the card, and never `to`: for the owner of the table, a friend, one who watches and the coach. A picture with nothing but such a list is kept.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::onlyWhoKnowsSeesTheCard
- **AC-5** The sentences of the table above, each told once, also beside a revealed card.
  Check: tests/test_viewer.py::Page.test_a_card_on_top_of_the_library
- **AC-6** In the real engine `paid` and `copied` are right for casualty, multikicker twice, a copy and a spell without either, also when the other player cannot respond.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::extraCostsAndCopiesAreTold
- **AC-7** The lists say what was paid, that something is a copy, and whose card left the battlefield.
  Check: tests/test_viewer.py::Page.test_extra_costs_and_copies_in_the_lists
- **AC-8** The stack shows the rules text for Imperial Seal and Forge's sentence for Worldly Tutor.
  Check: tests/test_viewer.py::Seat.test_honest_words_for_a_search
- **AC-9** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-10** A game on two pages with both tutors, Brainstorm and a copy: each page names what its player may know, and no answer to the other page has more.
  Check: manual: an agent plays both pages and searches all answers to the second one for the name

## 6. Context files

- `Duel.java`: `News` and `picture`, which tell what was countered and which modes were chosen (spec 105). The new lists go the same way.
- `ClaudeController.java`: `reveal`. Forge calls it for each player but the card's owner, and for Forge's AI on a controller that is not ours. So what one opponent was shown through `GameAction.reveal` counts as shown to all.
- In Forge: `ChangeZoneEffect`, `GameAction.moveToLibrary` and `reveal`.
- `Table.java`: `seen`, `forCoach`, and `keep`, which drops a picture in which nothing has changed.
- `viewer.html`: `tellSince`, `entryLines`, `wentBy`. Spec 108 changes the same lists later: its sentences stay true.

About 230 lines of code are expected.

## 7. Open questions

1. **Who sees a card that goes from a hand to the top, as with Brainstorm?** Suggestion: only its owner sees the name. The other player reads `put 2 cards on top of their library`.
2. **Is a commander that goes to a library named to all?** At a real table everybody sees it go. Spec 101, which you approved, names it to nobody. Suggestion: leave it as in 101, and tell only its owner.
3. **Should the player choose the order with Brainstorm?** Today Forge picks it. Suggestion: yes, but in a later spec. This one says which card is drawn first.
