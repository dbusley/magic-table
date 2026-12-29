---
id: "068-combat-math-in-the-view"
title: "The view of a person's seat holds the table's combat math"
version: 1
status: draft
depends_on:
  - "016-java-tests"
  - "027-count-the-attack-right"
  - "030-seat-view"
  - "038-a-persons-seat"
  - "044-a-persons-seat-in-the-app"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/forge-changes.patch"
  - "runtime.zip"
  - "src/test/java/com/dnabusleyllc/magictable/Board.java"
  - "src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
  - "specs/030-seat-view.md"
---

# Spec 068: Combat math in the view

## 1. Purpose

A pilot with help asks the table for `facts`: what an attack is sure to do, what each block does, and which spell wins now. With that help Gemma 3 4B won 41 of 100 games, and 13 of 100 without (`specs/README.md`). The coach of spec 065 needs the same numbers, and it reads only the view of a person's seat. It cannot ask for them: `facts` answers the open question and opens it again under a new number, so the answer that the person is about to give would be refused. Here the table puts the numbers into the view itself. It serves "a small model that plays well enough to teach you something" in `INTENT.md`.

It is the first of four parts: 068, 065, 066, 067. Spec 065 has the whole split.

## 2. Non-goals

- Any change to what `facts`, `LETHAL`, `WINCAST` and `BURN` print, to a prompt, a menu or a guardrail.
- New math. The view gets what `facts` works out today and nothing better.
- The numbers in the views of a model, a Claude agent or Forge's AI. Step R of `docs/java-move.md` may need them there, and decides it then.
- Showing the numbers on the page. `viewer.html` does not change.
- Any change to `app/` or to a Python file. The app hands the view on as it is.

## 3. Interfaces

### `SeatView.java`

One more component of `SeatView`, after `cards`:

    SeatView.Worked worked

    /**
     * What the table worked out for the seat that is asked: the lines of `facts` without "  FACT ",
     * the ids of the creatures that win by attacking, and the id of the choice that wins now.
     */
    record Worked(List<String> facts, List<Integer> lethal, String win, boolean failed) {}

In JSON, with the rules of spec 030:

    "worked": {"facts": ["Attacking with everything deals 5 if nothing blocks, and at least 3 even against their best blocks. They have 3 life.",
                         "Attacking with everything WINS THE GAME unless they have a trick."],
               "lethal": [36, 41]}

| `worked` | Meaning |
| --- | --- |
| Absent | Nothing was worked out: another kind of question, or not a person's seat |
| `{}` | It was worked out and there is nothing to say |
| `{"failed": true}` | It could not be worked out. No other field is there. |

`win` is an id of `question.choices`, such as `#3`: the first choice for which `facts` prints `WINCAST`.

### `ClaudeController.java`

    /** The numbers for the view of this kind of question, or null if it gets none. Never throws. */
    SeatView.Worked worked(String kind)

`SeatView.of` keeps its parameters and asks the pilot for them.

## 4. Behavior

### When

Only if a person plays the seat (`seat.person`), and only for `priority`, `attack` and `block`. These are the questions for which `Seat.study` in `play.py` asks for `facts`. The numbers are worked out when the view is made, so they belong to the same board. A question that is asked again gets new ones.

**The views of all other seats stay the same, byte for byte.** This is not only to be tidy: a comment in `chooseSpellAbilityToPlay` warns that an object hash which is taken for a pilot changes its games. So nothing of this may run for a seat that is not a person's.

### What

`facts` and `worked` use one calculation. `facts` prints its lines, and `worked` sorts them into the fields. No number is worked out in a second way.

There are two differences, both only in `worked`:

1. **A spell that wins now is told only at a `priority` question.** `facts` looks at the spells that were offered last. At an attack or a block these are from an earlier question, and the card may be gone. Nobody can cast it then anyway.
2. **Damage that depends on something hidden or on chance is not counted**, see below.

### What the seat may not know

**The rule of spec 030 stays: if two games differ only in cards that are hidden from the seat, the views are the same, byte for byte.** That now includes `worked`.

- **For that seat only.** The numbers are worked out for the player who is asked, from their side. They are in no other seat's view, not in the referee's picture and not in the replay. If both seats are people, each has only its own.
- **Combat** is worked out from the battlefield, both life totals and the seat's own cards. All of it is in the view already. A face-down creature counts as the 2/2 it looks like and has no name.
- **Burn** uses the amount that the card's script gives. If that script, or a value it leads to, reads a library, looks into a hand for what is there, or draws a random number, the spell is left out: neither a line nor `win`. The number of cards in a hand is public and counts.
- **A trick** in the opponent's hand is not hinted at. The lines say `unless they have a trick`, always in the same words.

**Looked at on 2026-12-29:** of Forge's 34,491 card files, 1,163 targeted damage abilities were read by a script. 855 have a plain number. Of the 308 others none reads a library, one draws a random number (`Jaya Ballard Avatar`), one counts the seat's own hand by a search of it (`Spiraling Embers`), and the rest read public things, as far as the script can tell. So this rule is for safety. It should change nothing with the decks of this repository.

### It changes nothing in the game

It reads the game as `facts` does. It takes no number from Forge's random generator, prints nothing, uses no decision number, and adds nothing to `said`.

### When it fails

`worked` catches everything, as `show` does. The view is whole and has `{"failed": true}`. The exception is not in the view, because its text may name a card. The person's game goes on.

### Who gets to see it

The app hands the view to the page of that seat, so the numbers are in `/game` for the person, also without a coach. They are nothing that the person may not know, and the page does not show them. They are also in the view file of that seat (`seat1.jsonl.gz` or `seat2.jsonl.gz`).

### Other files

- `src/forge-changes.patch` and `runtime.zip`: this spec rebuilds both, with `make java` and `make runtime`.
- `docs/ARCHITECTURE.md`: `worked` in the rows of `SeatView`, and that `runtime.zip` is current from this spec on.
- `specs/030-seat-view.md`, one version up: the component and the table above.
- `specs/README.md`: backlog item 52.

Expect about 80 lines of code in two files: 65 in `ClaudeController` and 15 in `SeatView`. If it grows past 200, stop and follow rule 8.

## 5. Acceptance criteria

- **AC-1** On every board of `CombatMathTest`, with a person in the seat, `worked("priority")` has the lines of `facts` in the same order, `lethal` has the ids of `LETHAL`, and `win` is the id of the choice with the label of the first `WINCAST`.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::theViewSaysTheSame
- **AC-2** What `facts` prints on these boards is the same text as before this spec, written out in the test.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::factsAreAsBefore
- **AC-3** An attack and a block have `worked`, without a line about a spell, also when a spell that would win was offered before. A target, a mulligan, an order and a card name have none. A quiet board gives `{}`.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::numbersForThreeKindsOfQuestion
- **AC-4** On the same board, the view of a pilot's seat has no `worked`, is the same text as before, and the calculation was not run for it.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::onlyAPersonGetsTheNumbers
- **AC-5** Two boards that differ only in the opponent's hand, in both libraries and in what a face-down creature of the opponent is, with the same ids, have the same `worked` at a priority question, an attack and a block. No name of a hidden card is in it.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::hiddenCardsDoNotChangeTheNumbers
- **AC-6** A damage spell whose amount reads a library, the cards in a hand or a random number is in neither `facts` nor `win` of the view. One that counts creatures or the number of cards in a hand is. After all of them the random generator gives the number it would have given.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::numbersReadNothingHiddenOrRandom
- **AC-7** If the calculation throws an exception or an error that names a hidden card, the view has every other field, `worked` is `{"failed": true}`, the name is nowhere, and the question can be answered.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::failedNumbersLeaveTheView
- **AC-8** Working it out prints nothing, does not change the decision number, and leaves the stack, the board and the next view as they are.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::workingItOutChangesNothing
- **AC-9** In whole random games with people in both seats, every priority, attack and block question has `worked`, and none has `failed`. In games between pilots none has it.
  Check: src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java::viewsSayWhatTheTextSays
- **AC-10** The saved prompts match.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-11** `runtime.zip` has it, and the app needs no change.
  Check: manual: after `make runtime`, unpack `runtime/` anew and start a game as `Me` in the Java app. At a main phase with a creature, and at a block, ask for `/game` as this seat: `seat.view.worked` has the lines that fit the board. The page looks as before. `git diff --stat main...spec/068-combat-math-in-the-view` lists nothing in `app/` and no `.py` file.

## 6. Context files

- `ClaudeController.java`: `facts`, `burn`, `sureAttack`, `offered`, `show`, and `Seat.take` for why a person's seat cannot ask.
- `SeatView.java`: `of`, `json` and `leftOut`. A record with nothing in it is written as `{}`.
- `specs/030-seat-view.md`: "Hidden information". `specs/027-count-the-attack-right.md`: what is counted.
- `play.py`: `Seat.study` and `Seat.guard`, which use these numbers for pilots.
- `CombatMathTest.java` and `Board.java`: `new Board(true)` has a person in the seat.

**Not tried:** no Java was written or run for this spec. It comes from reading the code and the card files.

## 7. Open questions

1. **Only in the views of a person's seat?** I read "for that seat only" this way. A model's view could have the numbers too, and step R would need them. But then plain games would work them out as well, and that may change those games, so new benchmarks could not be compared with old ones. Suggestion: only a person's seat for now.
2. **Should the page show you the numbers too?** They will be in the view, also without a coach, and it would be a small change. But then every game of yours has help, and nothing in the saved game says so. Suggestion: no. If you want them, it gets a switch and a spec of its own.
