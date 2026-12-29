---
id: "062-play-with-a-commander-in-the-browser"
title: "A person plays Brawl and two-player Commander in the browser"
version: 1
status: draft
depends_on:
  - "041-games-with-a-commander"
  - "045-play-in-the-browser"
  - "046-click-cards-and-follow-the-game"
  - "058-keep-first-and-concede-in-the-panel"
  - "059-check-a-deck"
  - "060-your-own-decks-in-the-app"
  - "061-a-deck-builder-on-the-page"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "runtime.zip"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"
  - "viewer.html"
  - "src/test/java/com/dnabusleyllc/magictable/CommanderTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java"
  - "tests/test_viewer.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/061-a-deck-builder-on-the-page.md"
  - "specs/README.md"
---

# Spec 062: A person plays Brawl and two-player Commander in the browser

## 1. Purpose

The second part of backlog item 14. Spec 041 taught the game's process both formats, but only Forge's AI plays them, and only from the command line. Now the New game menu offers them, and a person can have either seat. "Play it" in the deck builder works for them too. It serves "try decks and matchups" and "start a game from the browser in under a minute" in `INTENT.md`.

**When to build it.** After 061. All the specs in `depends_on` have to be on `main` first.

**Size.** About 120 lines in three code files: 25 in `ClaudeController`, 35 in `Launcher` and 60 in `viewer.html`. In `ViewerApp` only a comment changes. So it is one spec. If it grows past 300, stop and follow rule 8.

## 2. Non-goals

- Models or Claude agents in these formats. The menu does not offer them, `/start` refuses them, and the table goes on refusing them.
- Any change to `play.py`, `app.py` or another Python program, or to prompts and help.
- More than two players, two people in one game, sideboards, companions, and the 60-card Brawl.
- Changing how a deck is checked. Spec 060 already checks a player's own Brawl and Commander decks before a game, banned cards and legal sets included. The decks of the repository are checked by the table, as today.
- Taking the extra cost of Liesa, Shroud of Dusk right (backlog item 48), and face-down commanders (item 47).
- An advice text about commanders, and new pictures or a new place for the command zone.

## 3. Interfaces

### Requests

**`GET /options`** gets one more field, last: `formats`.

    "formats": [{"id": "brawl", "name": "Brawl",
                 "decks": [{"id": "torbran", "name": "torbran"},
                           {"id": "mine/brawl/Mice", "name": "Mice (Brawl)"}]},
                {"id": "commander", "name": "Commander", "decks": [...]}]

Always these two, in this order. `decks` has the ids of `Table.decks(folder, id)` in its order, with the names that spec 060 gives. The field `decks` beside it stays Constructed only.

**`POST /start`** may have `"format"`: `""`, `"brawl"` or `"commander"`. Without it the game is Constructed, as today. `deck_a` and `deck_b` are then ids of that format.

### `viewer.html`

In the New game window, above the two seats, stands `<select id="format">` with the label `Format` and the entries `Constructed` (value `""`), `Brawl` and `Commander`. It is hidden if `/options` has no `formats`, as with `app.py`.

`pictured`, `question`, `choices` and `commanders` keep their signatures. A player that `pictured` returns gets `cz`, `cmd` and `cd` as spec 041 defines them for `spectate`, if the view has a command zone, commanders or commander damage for anyone. Otherwise the keys are absent.

### `ClaudeController.java`

No new public names. One title of a question is new, for the seat whose commander it is:

    Danitha Capashen, Paragon would go to your hand. Put it into the command zone instead?
    Danitha Capashen, Paragon would go to your library. Put it into the command zone instead?

## 4. Behavior

### The menu

- Choosing a format fills both deck lists with the decks of that format, and only those. The first is picked for both seats. Going back to Constructed brings back today's lists.
- In Brawl and Commander the pilots are `Me` and `Forge's AI`. Local models are not in the lists. A seat that had a model gets Forge's AI, and `Me` stays `Me`.
- `Refresh` and the regular requests for `/options` keep the format, the decks and the pilots that are picked, as they do today for decks.
- Two of Forge's AIs may play these formats from the menu too, also as a set of games. With a person it is one game, as today.

### Starting

`/start` checks in this order, and the first that fails is the answer. Nothing is started then, and no folder is made in `games/`.

| What is wrong | Answer |
| --- | --- |
| `format` is something else, or not a text | `Pick a format.` |
| A deck is not in the list of this format | `Pick a deck for both players.` |
| A pilot is not `me` or `ai`, in Brawl or Commander | `Only you and Forge's AI can play Brawl for now.`, or `Commander` |

After that come the checks of today. `Decks.problem` of spec 060 gets both ids, so `Mice does not fit Brawl: ...` stops a game here as it does for Standard. Python is not asked for models when the format has none.

Everything else about the game is as in Constructed: Stop, Concede, no time limit for a person, what stays hidden, and the saved files with their `format`.

### Your commander on the page

- **While a question is open** the board is drawn from the seat's view. `pictured` leaves the command zone out today, so the lines about commanders would come and go. With `cz`, `cmd` and `cd` they stay, for both players.
- **The bar** of each player says what spec 041 made it say: `Commander: Danitha Capashen, Paragon, {4}{W} to cast`, with the extra cost in it, and the commander damage.
- **The card.** While you can cast your commander from the command zone, or a question has a choice for it there, its card lies beside your hand with the mark `command zone`. That is what cards in the graveyard and in exile do. A click opens its list, as for those.

### Casting it

The table offers the commander when it can be paid for, extra cost included. That works today. Two things about the choice do not:

**It is there twice.** Forge finds the same spell in two ways, so each game offers it as two equal choices. `chooseSpellAbilityToPlay` leaves out a spell from the command zone if one before it has the same card, the same face, the same cost and the same alternative and optional costs. Nothing changes for cards in other zones, so no saved prompt changes.

**It says the printed cost.** `choices` adds the extra cost, {2} for each time you cast this commander from the command zone:

| Cast before | Text | Hint |
| --- | --- | --- |
| never | `Cast Danitha Capashen, Paragon, {2}{W}` | `From your command zone` |
| once | `Cast Danitha Capashen, Paragon, {2}{W} plus {2}` | `From your command zone. You cast it from there once` |
| twice | `Cast Danitha Capashen, Paragon, {2}{W} plus {4}` | `From your command zone. You cast it from there 2 times` |

- The number is `cast` of the entry in the view's `commanders` for `you` with the card's name. So each of two partners has its own. Without such an entry nothing is added.
- `plus` comes after an alternative cost too: that costs {2} more as well.
- Other effects that change the cost are not in this line, as for every other card. They are in the total on the bar.
- A commander that you cast from your hand has no extra cost, and its line is as for any card.

### Putting it back

Forge asks its owner, in both formats, whoever controlled the commander and whichever way it left:

| Where it goes | When Forge asks | The question on the page |
| --- | --- | --- |
| Graveyard or exile | After it got there. Triggers such as "when it dies" happen. | `Danitha Capashen, Paragon was put into your graveyard or into exile. Put it into the command zone?` |
| Hand or library | Before it gets there | The title of section 3, which says which of the two |

- The answers are `yes` and `no`, as for every such question.
- On "no" the commander stays where it went. Forge does not ask again unless it goes to one of these zones once more.
- The first question comes from Forge with its whole rule as the title. `question` puts the sentence above in its place.
- For the second, Forge's text names neither the card nor the place, and the view has no other way to tell. The place matters: from the hand it can be cast without the extra cost, and in the library it is as good as gone. `ClaudeController.confirmReplacementEffect` knows both, from the replaced event, and asks with the new title. It uses `SeatView.commanderName`. If either is missing, it asks as today.
- The question is only ever asked of the commander's owner. The other player learns the answer from the command zone, which is public.
- Forge's AI answers for its own commander, as today.

### The deck builder

- `Play it` works for Brawl and Commander as for the other formats. It saves, and if the deck has no problems, the New game window opens with that format chosen, this deck for Ada and `Me` as her pilot. Ben gets the first deck of the format and Forge's AI.
- The sentence `The menu plays Constructed games only for now.` goes away. For Standard, Pioneer, Modern, Historic and "Any cards" the menu's format is Constructed.

### `runtime.zip`

It is rebuilt here with `make java` and `make runtime`, from a `main` that has 058 and 059. An app with an older archive still plays. It then has the two equal choices and Forge's own words for the hand and the library.

### Tried on 2026-12-28

With throwaway code on `main`, Java 21 and macOS. A stand-in answered for the person. It took the commander whenever it was offered, and otherwise mostly picked at random.

- **Four full games** between a person's seat and Forge's AI, two in each format, with the person as Ada and as Ben once each. All ended with a winner, after 10 to 21 seconds and 38 to 52 questions.
- The commander was offered as two equal choices every time. The first and the last of them both worked.
- Its choice always had the printed cost. A Danitha cast three times said `{2}{W}`, and the view's `commanders` said `{8}{W}`.
- With four lands and one earlier cast Danitha was not offered, and with five she was.
- On a set up board, both answers did what they say for all four zones in Brawl. In Commander only "yes" was tried.
- The replaced event has the card and `Destination`, `Hand` or `Library`, under `OriginalParams`.

**Not tried:** the page, the menu, the new title, and partners.

### Other files

- `README.md`: the formats in the part about the menu, with the extra cost and the question about the command zone. The sentences that only Forge's AI plays them, and only from the command line, go away for the app. That a player's own decks are checked for banned cards and legal sets, and the repository's are not.
- `docs/ARCHITECTURE.md`: `formats` and `format` in the requests, and the row of `Launcher`.
- `docs/java-move.md`: step O says that Brawl and Commander with a person are built.
- `specs/061-a-deck-builder-on-the-page.md`, one version up: "Play it" names this spec for the two formats, in section 4 and in AC-7.
- `specs/README.md`: item 14 has models and the check of the prompt left. Item 48 names the new line on the menu too.
- `ViewerApp.java`: the comment that the menu plays Constructed only.

## 5. Acceptance criteria

**The menu**

- **AC-1** `/options` has `formats`, last, with both formats, the decks of the repository and a player's own in their order. `decks` has none of them. Apart from `formats` and the fields named in specs 044, 043 and 060 the answer is that of `app.py`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameMenuWithModels
- **AC-2** `/start` with `brawl` and with `commander` starts a game in that format with `me` as Ada, with `me` as Ben, and with two of Forge's AIs. The table gets the deck files of that format and the right third line, such as `KEY brawl 2`. Without `format` and with `""` the lines are those of today.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::startsAFormat
- **AC-3** Each row of the table in "Starting" gives its answer, for `modern`, `Brawl` and a number as the format, a Constructed deck in Brawl, a Brawl deck in Constructed and in Commander, and a model in either seat. A player's own deck with a problem is refused with the text of spec 060. No folder is made.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::refusesWhatDoesNotFitTheFormat
- **AC-4** Choosing a format on the page leaves only its decks and the pilots `Me` and `Forge's AI`, keeps `Me`, and sends `format`. Refreshing keeps what is picked. Going back to Constructed brings back its decks and the models. Without `formats` the select is hidden.
  Check: tests/test_viewer.py::Seat.test_menu_formats
- **AC-5** In the builder, `Play it` with a Brawl deck and with a Commander deck opens the New game window with the format, the deck and `Me` for Ada. With a Standard deck the format is Constructed. The old sentence is gone.
  Check: tests/test_viewer.py::Seat.test_builder_plays

**The commander**

- **AC-6** On a set up board of each format, a commander that can be paid for is offered once, by the table's text and by the view. With one mana too few for the extra cost it is not offered. A commander with an optional cost has one choice for each set of costs.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::theCommanderIsOfferedOnce
- **AC-7** `choices` gives the rows of the table in "Casting it", for `you` as Ada and as Ben, for two partners with different numbers, with an alternative cost, and for a commander in hand without anything added.
  Check: tests/test_viewer.py::Page.test_casting_a_commander
- **AC-8** `pictured` gives both players' `cz`, `cmd` and `cd` from a view, so that `commanders` says the same as for the picture of `spectate`. From a view of a Constructed game it gives none of the keys.
  Check: tests/test_viewer.py::Page.test_pictured_commanders
- **AC-9** While the commander can be cast, its card is beside the hand with the mark `command zone`, and a click on it offers the choice. Without a choice for it there is no card, and the bar still names it.
  Check: tests/test_viewer.py::Seat.test_commander_can_be_clicked
- **AC-10** When a person's commander would go to the hand or the library, the title is that of section 3. On "yes" the card is in the command zone, on "no" it is where it was going. With two partners that leave together each question names its own card.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::backFromTheHandOrTheLibrary
- **AC-11** When it goes to the graveyard or to exile, the person is asked once. "Yes" puts it into the command zone, and "no" leaves it there and does not ask again. It holds in both formats.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::backFromTheGraveyardOrExile
- **AC-12** `question` turns Forge's title for the graveyard and exile into the sentence of section 4, also for a name with a comma and an apostrophe. It leaves the new title as it is.
  Check: tests/test_viewer.py::Page.test_commander_questions

**Nothing else changes**

- **AC-13** The saved prompts match, and no file in `tests/prompts/` is changed.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-14** The published patch holds the same controller as the source.
  Check: tests/test_safety.py::Sources.test_patch_holds_the_same_controller
- **AC-15** Random games with people in both seats still end in each format, and the text written from each view equals the printed text.
  Check: src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java::gamesWithACommander

**By hand**

- **AC-16** `runtime.zip` has the new table.
  Check: manual: after `make runtime`, unpack the new `runtime.zip` into an empty folder. `cmp` finds no difference between its `ClaudeController` classes, inner ones included, and a fresh build. Then `make smoke` names a winner.
- **AC-17** A person plays a whole game in each format, once as Ada and once as Ben.
  Check: manual: start the app. Play Brawl with `torbran` as Ada and Commander with `danitha` as Ben, against Forge's AI. Cast the commander, by the card once and by the button once. Let it die, put it back, and cast it again: the menu says `plus {2}`, and as many lands are tapped as the bar said. Say "no" once and see that it stays in the graveyard. In the Commander game the damage from a commander appears in the bar. Each game is in the list afterwards, with its winner.
- **AC-18** A deck from Arena is played.
  Check: manual: export a Brawl deck from Arena, paste it into the builder, save it, and press `Play it`. Start the game and keep a hand.

## 6. Context files

- `specs/041-games-with-a-commander.md`: what Forge does, what the views say, and "Found on the way".
- `specs/060-your-own-decks-in-the-app.md` and `specs/061-a-deck-builder-on-the-page.md`: `Decks`, `/options`, and "Play it".
- `ClaudeController.java`: `chooseSpellAbilityToPlay`, `confirmReplacementEffect` and `confirmAction`. `SeatView.java`: `commanders` and `commanderName`.
- `Launcher.java`: `options`, `start` and `play`. `Table.java`: the constructor with a format, which needs no change.
- `viewer.html`: `pictured`, `commanders`, `TITLES`, `question`, `choices`, `clicks`, `side`, `options`, `fill` and `alone`.
- `CommanderTest.java` and `Board.java`: `Board.commander` puts a commander into the command zone. `createCommanderEffect` of Forge's `Player` has to be called on a board as well, or nothing is replaced and the commander cannot be cast.
- Forge at the pinned commit: `GameAction.stateBasedAction_Commander`, `Player.createCommanderEffect`, `ReplacementHandler.executeReplacement` and `CostAdjustment.adjust`.

## 7. Open questions

1. **May this spec change the table and rebuild `runtime.zip`?** Without it everything else works, but the commander is offered twice, and the question about the hand or the library names neither the card nor the place. The page can hide the first, but it cannot know the second. Suggestion: yes, rebuild it here.
2. **How is the extra cost shown on the button that casts the commander?** `{2}{W} plus {2}` shows why it costs more, and it is simple to get right. One total, `{4}{W}`, is shorter, but the page would have to add up costs, or the table would have to work out each choice. The bar shows the total in any case. Suggestion: `{2}{W} plus {2}`.
3. **When does the commander's card lie beside your hand?** Only while you can use it, like cards in the graveyard, or always while it is in the command zone. Always is closer to a real table, but it takes room in the hand's row and shows a card that a click does nothing with. Suggestion: only while you can use it. The bar always names it.
4. **May two of Forge's AIs play these formats from the menu, also as a set?** You asked for a person's games. It comes with no extra code, and the command line plays only one game at a time. Suggestion: yes.
