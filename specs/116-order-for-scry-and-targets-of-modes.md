---
id: "116-order-for-scry-and-targets-of-modes"
title: "Scry in any order, and what a Charm is aimed at"
version: 2
status: approved
depends_on:
  - "105-nothing-vanishes"
  - "115-drag-a-card-for-scry-and-surveil"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "runtime.zip"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Person.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 116: Scry in any order, and what a Charm is aimed at

## 1. Purpose

Two repairs, both from games on 2027-01-01.

**Scry.** By the rules, whoever scries 2 may put the cards that stay on top back in any order, and those for the bottom too. Surveil allows it for the cards on top. Our table never asks: `ClaudeController.split` keeps them as they lay. So a person who keeps both cannot choose which one to draw first, and that is half of what scry 2 is for. Forge itself takes any order that it is given.

**Charms and Commands.** For a spell with modes nothing says what it is aimed at, neither on the stack nor in the lists. `Boros Charm by Ben: Target creature gains double strike` does not say which creature, although you are asked whether to respond. Forge's log names no target for such a spell when it is cast.

## 2. Non-goals

- Models, Forge's AI and Claude agents. Their questions, prompts and answers stay as they are, and so does the order of their cards.
- The order of cards in a graveyard.
- Other effects that put several cards back on a library.
- Spells without modes. Their target is told already.
- Other faults of the two lists in the page.

## 3. Interfaces

**The answer of a person to surveil and scry.** The question stays as it is. The answer is the ids of the cards of the right pile, as today, and may now be followed by `top` and the ids of the cards that stay on top:

    #2                  card 2 goes away, the others stay as they lay. As today
    #2;top;#1;#0        card 2 goes away, then card 1 is drawn first and card 0 next
    top;#1;#0           all stay on top, card 1 is drawn first
    none                all stay as they lay. As today

- With `top`, every card that does not go away stands after it exactly once.
- The page sends `top` only if the order on top is another one than that in which the cards lay.
- `Person.fits` in the app lets `top` through for these two questions only, with ids of the question before and after it, each once. Whether the order is complete is the table's to say.
- For scry the ids before `top` are in the order in which the cards go under the library: the last one is the lowest.

**`SeatView.modes`** keeps its signature. A mode with targets ends with an arrow and their names: `Target creature gains double strike. → Grizzly Bears`. `modes` in the view and `mo` in the picture are these texts, as before.

## 4. Behavior

### Order

- A pile in which the order counts shows it when it has two or more cards: `1`, `2` and so on stand on the cards. That is `Keep on top` for both, and `Bottom of the library` for scry. It does not count in the graveyard.
- On top it says `1 is drawn first`, as a change of `The first one is drawn first`. At the bottom it says that the last one is the lowest.
- A card is dragged to another place in its own pile, or to a certain place in the other one. A line shows where it would land.
- Without dragging: the card that is picked up (spec 115) has two small buttons, `Earlier` and `Later`. The left and right arrow keys do the same. At the end of a pile the button that leads nowhere is off.
- A card that comes into a pile by a click on the empty place stands last there.
- Nothing is sent before the button at the top is pressed. Its words stay the same.
- What the coach suggested is taken over as today and leaves the order alone. In the game's file, `did` and `answer` have only the cards that went away, in the order in which they lay, so `followed` means the same as before and the order is not written down.

### Targets of modes

- Each mode names what it is aimed at: cards by their names, players by theirs, and spells and abilities on the stack by the name of their card. Several are joined with commas.
- What belongs to a mode as its further part counts with it.
- A card that is face down is `a face-down card`, for both players. A target that is gone from the game keeps its name.
- It stands wherever the modes stand since specs 095 and 105: on the stack, in `Since your last action`, in `What happened` and in saved games.
- A mode without a target reads as before.

### When something goes wrong

- An answer in which a card is missing after `top`, stands there twice or is unknown is refused with `need each one once`, and the same question is asked again. Nothing moves.
- If the targets of a mode cannot be read, its text stands there without them.

## 5. Acceptance criteria

- **AC-1** Scry 2, scry 3 and surveil 3: after each of the four forms of the answer, the library and the graveyard have exactly these cards in exactly this order, at the top and at the bottom.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::PersonTest.scryInAnyOrder
- **AC-2** Wrong orders are refused, nothing moves, and the right answer works afterwards.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::PersonTest.aWrongOrderIsAskedAgain
- **AC-3** A seat that is not a person gets the same question as before, `top` is no answer there, and the cards stay as they lay. The saved prompts are unchanged.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::PersonTest.onlyAPersonOrdersTheTop
- **AC-4** The other seat's view and the pictures tell nothing of the order, nor that it was changed.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::PersonTest.theOrderIsSecret
- **AC-5** In the page an order is made by dragging, with `Earlier` and `Later`, and with the keys. What is sent is right, and has no `top` if the order is the old one.
  Check: tests/test_viewer.py::Seat.test_order_of_the_piles
- **AC-6** `did` and `followed` are right for an answer with `top`, and the order stands nowhere in the game's file.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::TableTest.anOrderIsNotAnotherPick
- **AC-7** The numbers, the two buttons and the line cover no name and no text of a card, at 1440x813 and 390x844 with 2, 3 and 5 cards.
  Check: tests/test_layout.py::Layout.test_room_for_the_order
- **AC-8** A Charm with one target, a Command with two modes and two targets, one aimed at a player, one at a spell, and one at a face-down creature: the texts are right in the view of both seats and in the picture, and the face-down card has no name in any of them.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::PersonTest.modesNameTheirTargets
- **AC-9** The page shows such a mode on the stack and in both lists.
  Check: tests/test_viewer.py::Page.test_modes_with_targets
- **AC-10** It feels right.
  Check: manual: scry 2 and keep both in the other order, then draw. Let Forge's AI cast a Charm at a creature

## 6. Context files

- `ClaudeController.java`: `split`, `arrangeForScry`, `arrangeForSurveil`, `ask`. `SeatView.java`: `modes`.
- `Table.java`: `coaching`. `viewer.html`: `piles`, `piled2`.
- In Forge: `GameAction.scry` and `Player.surveil` put the first card of the list at the very top. For the bottom, the last card of the list is the lowest.

## 7. Open questions

None
