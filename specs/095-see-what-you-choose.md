---
id: "095-see-what-you-choose"
title: "See what you choose from, and what the other player chose"
version: 2
status: implemented
depends_on:
  - "075-see-what-a-card-really-is"
  - "074-card-pictures-for-a-friend"
  - "088-say-what-happened"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "runtime.zip"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "docs/ARCHITECTURE.md"
  - "README.md"
  - "specs/README.md"
---

# Spec 095: See what you choose from, and what the other player chose

## 1. Purpose

From a second friend's games on 2026-12-30, and from the owner:

- Surveil and Consult the Star Charts show names only. Whoever does not know the cards cannot choose.
- For surveil one clicks the cards that go to the graveyard. A click on a card feels like taking it, so people get it the wrong way round. Scry has the same words.
- With Three Steps Ahead on the stack, the other player does not see which modes were chosen.
- Petrified Hamlet does not tell the other player which land was named. The table passes on a chosen creature type, but no chosen name and no color.
- Seasoned Cryomancer has an ability in the graveyard: exile it, draw two cards. On the stack it looks like casting another Seasoned Cryomancer.
- `5 in hand` is a number in small letters. Five backs of cards would be seen at once.

## 2. Non-goals

- The order of the cards that go back on top. Forge keeps it, as today.
- What models and Claude agents are asked or told. Their titles, menus and prompts stay.
- Questions about cards on the battlefield or in one's own hand. They are chosen on the board.
- A new way to search a whole library. A list of more than 12 cards stays a list.
- Downloading pictures that the page does not have, except those of the cards a player chooses from, for that player.

## 3. Interfaces

**The stack** in the view (`SeatView.OnStack`) and in a picture (`Duel.java`) has one new field, `modes` in the view and `mo` in the picture: the texts of the chosen modes, in the order of the card, `[]` or left out for a spell without modes. They are public as soon as the spell is on the stack. The text of the entry stays as it is.

A second new field is `kind` in the view and `kd` in the picture: `spell`, `ability` for one that a player activated, or `trigger`. The table takes it from the ability itself, so the page no longer has to find it in the log.

**A card** in the view (`SeatView.Shown`) has two new fields, `chosenName` and `chosenColors`, and in a picture `cn` and `cc`: the card name that was chosen for it, such as `Watery Grave`, and the colors, as letters of `WUBRG`. Without a choice they are `""`, or left out of the picture. They come from Forge's public view of the card, as `chosenType` does. **`ct` in the picture is taken from there too:** today it is the card's own field, which also holds a type that was chosen in secret. A card that is face down has none of the three.

**The app** (`Table.java`) passes on only the fields of a card that it knows. In a game with a person it now passes on `ct`, `cn` and `cc` too, for cards on the battlefield only. They are safe to pass on because `Duel.java` takes them from Forge's public view. The tests that put a secret into `ct` put it into a field that is still not passed on.

The app describes the cards that a player sees in the picture, so that the page can find their pictures. It now describes the cards in that player's open question too, for that player alone: not for the other player, and not for who watches.

**The questions do not change.** `Put into GRAVEYARD (rest stays on top)` and `Put into BOTTOM (rest stays on top)` are answered with the cards that go away, as today. Only the page shows them in another way.

**In `viewer.html`**, between `// pure:start` and `// pure:end`:

    // 'piles' for surveil and scry, 'cards' for up to 12 cards that are not on the board, '' for a list
    function shape(view)

## 4. Behavior

### Large cards

- A question whose choices are all cards outside the battlefield and one's own hand, 12 at most, opens as a window over the board with the cards large: 150 pixels wide, and 120 in windows below 900.
- Each card is its picture. Without one it has its name, cost, type and whole rules text, and power and toughness.
- Pointing at a card, or a tap that is held, opens the window for a card, as elsewhere.
- Below a card stands what sets it apart from another with the same name, as in the list today.
- The title says what the choice does, as today, and how many cards one picks: `Pick 1`, `Pick up to 2`.
- With one card to pick, a click picks it and `Done` sends it. So a wrong click can be taken back. Picked cards have the edge and a check mark, not a color alone.
- The window folds to one button, as the one of spec 076, so that one can look at the board first.
- It holds for a friend too. Cards that only this player may see stand in no picture of the other one, and no address of a picture tells anything about them that spec 074 does not allow.

### Surveil and scry

- The window has two piles side by side: **`Keep on top`** at the left, and **`Graveyard`** at the right, or **`Bottom of the library`** for scry. In narrow windows they stand one above the other.
- All cards begin in `Keep on top`. A click moves a card to the other pile and back.
- The title is `Surveil 2: which cards do you keep on top?`, or `Scry 2: ...`, with the number of cards.
- The button that sends it says what will happen: `Keep both`, `Keep 1, put 1 into the graveyard`, `Put both into the graveyard`. With one card `Keep it` or `Put it into the graveyard`.
- With several cards on top the pile says `The first one is drawn first`, and they stand in the order in which they lie.
- It works with the keyboard: each card is a button that says `Opt, on top. Press to put it into the graveyard`.

### Modes on the stack

- Below a spell on the stack stand the chosen modes, one line each, for both players and for who watches, and in a replay.
- A question about that spell, such as whether to respond, has them in sight too.
- Two copies of a mode that was chosen twice are two lines.

### Abilities on the stack are not spells

- Only a spell stands on the stack as a card. An ability or a trigger is a flat box with a mark at the left, a small picture of its card, and what it does as the large text:

  | Kind | Line above | Text |
  | --- | --- | --- |
  | `ability` | `Ada uses Seasoned Cryomancer from the graveyard` | `Draw two cards.` |
  | `trigger` | `Seasoned Cryomancer triggers` | `Draw two cards, then discard two cards. ...` |

- `from the graveyard`, `from the hand` or `from exile` is there if the ability can only be used there. The cost is not in the text, because it is paid.
- The movement of a card that is cast (spec 077) is only for a spell. An ability has a short light on its card, or on the graveyard if it came from there.
- The button that uses it says the same: `Use Seasoned Cryomancer from your graveyard: Draw two cards.`, with the cost below.
- "What happened" and the sentence in the strip say `Ada used Seasoned Cryomancer: Draw two cards.`, also if the line of the log is no longer among the last ones. When it has resolved, the line for the cards that were drawn follows as today. The other player sees a number and no names.

### What was chosen for a card

- On the board the choice stands on the card, where a creature type stands today: `named: Watery Grave`, `chosen: blue`. It is there for both players, for who watches and in a replay, for as long as Forge keeps it. A long name is cut with `…` and is whole in the window for the card.
- The window for a card has it as a sentence: `Chosen name: Watery Grave.`
- "What happened" says it once, when it is chosen: `Ada named Watery Grave for Petrified Hamlet.` The page makes this line from two pictures, one without the choice and one with it. The table's log does not change, so models read what they read before. It also stands in the gold line of what happened since the other player's last action.
- Two lands with one name but another choice are never one tile.

### The other player's hand

- In place of `5 in hand` the bar has backs of cards that overlap, one for each card, and the number on the last one. Above 7 there are 7 backs and the number.
- With no card it says `no cards in hand`. Pointing at it says `Ben has 5 cards in hand`, and a screen reader hears the same.
- It is the same for each hand that is not shown on the page. A hand that is shown keeps its number in the bar.
- The backs say nothing else: no order, no mark for a card that was seen.

### When things go wrong

If the page cannot tell which kind of question it is, it shows the list, as today. A replay without `mo` shows the stack as today. If the table cannot read the modes of a spell, the field is left out and the game goes on.

## 5. Acceptance criteria

- **AC-1** Three Steps Ahead with one mode, with two and with all three, and a spell with a mode chosen twice, have the right `modes` in both seats' views and in the picture. A spell without modes has none. An error leaves the field out.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::chosenModesOnTheStack
- **AC-2** Consult the Star Charts, surveil 2 and scry 1 ask the person with the whole cards in the view. The other seat's view and the pictures have none of them, before, during and after, except the ones that go to the graveyard.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::cardsToChooseFromStayHidden
- **AC-3** `shape` is right for surveil, scry, 1, 12 and 13 cards of a library, cards in a graveyard, permanents, one's own hand, players and modes.
  Check: tests/test_viewer.py::Seat.test_the_shape_of_a_question
- **AC-4** Large cards with a picture and with none show what section 4 says, a pick can be taken back, `Done` sends the right ids, and two cards with one name can be told apart.
  Check: tests/test_viewer.py::Seat.test_large_cards_to_choose
- **AC-5** Surveil and scry begin with everything on top. What is sent are exactly the cards of the other pile, for none, some and all, with the words on the button.
  Check: tests/test_viewer.py::Seat.test_two_piles
- **AC-6** The modes stand below the spell for both players, for who watches and in a replay, and an old replay opens.
  Check: tests/test_viewer.py::Seat.test_modes_on_the_stack
- **AC-7** The backs and the number are right for 0, 1, 5, 7 and 12 cards, for a friend, for who watches and in a replay, and the page has no name of a hidden card in them.
  Check: tests/test_viewer.py::Seat.test_a_hand_of_backs
- **AC-8** With 2, 5 and 12 cards nothing in the window is cut or out of reach at 1440x813, 1280x720, 900x700 and 390x844, with permanent scroll bars and with none. The bar has the height it has today.
  Check: tests/test_layout.py::Layout.test_cards_to_choose_fit
- **AC-9** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-10** It cannot be misread.
  Check: manual: cast something with surveil and Consult the Star Charts, best with somebody who does not know the cards. Ask before each click what they think will happen
- **AC-11** Petrified Hamlet that names a land, Pithing Needle and a card with a chosen color have the choice in both seats' views and in the picture. A card without a choice, a card that is face down and a type that is chosen in secret show none to the other player.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::chosenNamesAndColors
- **AC-12** The choice stands on the card, in its window, in the log and in the gold line, for both players and in a replay. Two Petrified Hamlets with two names are two tiles.
  Check: tests/test_viewer.py::Seat.test_a_chosen_name_on_the_card
- **AC-13** Seasoned Cryomancer cast, its trigger, and its ability from the graveyard have the kinds `spell`, `trigger` and `ability` in both seats' views and in the picture, also for a copy and for an ability of a token.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::spellAbilityOrTrigger
- **AC-14** The three look and read as section 4 says, for both players, for who watches and in a replay. Only the spell moves as a card. An old replay without `kd` shows them as today.
  Check: tests/test_viewer.py::Seat.test_an_ability_is_no_spell
- **AC-15** In a game with a person the app passes on `ct`, `cn` and `cc` of a card on the battlefield to both players and to who watches, and never those of a card in a hand, a library or in exile. Any other field that it does not know is still left out.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::chosenThingsReachThePage
- **AC-16** The cards of an open question are described for the player who is asked. The other player and who watches get nothing about them, neither a name nor a text nor an address of a picture, before, during and after.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::onlyTheAskedPlayerGetsTheCards

## 6. Context files

- `ClaudeController.java`: `arrangeForScry`, `arrangeForSurveil` and `split`, for the titles, and `chooseModeForAbility`. It does not change.
- `SeatView.java`: `OnStack`, and where `Duel.java` writes `"stack"`. Forge: the list of chosen parts of a `SpellAbility`.
- `Table.java` in `app/`: `CARD`, `seen`, `player` and `describe`.
- `viewer.html`: `build`, `pane`, `choices`, `TITLES`, `openCard`, the pictures of spec 074, and the bar with `in hand`.

If spec 089 is built first, the page is in `page/`.

About 390 lines of code are expected, 90 of them in Java.

## 7. Open questions

None
