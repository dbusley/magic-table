---
id: "086-find-a-card-by-part-of-its-name"
title: "Name a card without knowing its exact name"
version: 1
status: draft
depends_on:
  - "030-seat-view"
  - "085-small-things-from-the-friend-games"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/ViewChannelTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/Board.java"
  - "runtime.zip"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Person.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 086: Name a card without knowing its exact name

## 1. Purpose

Petrified Hamlet asks its player to name a land. The page shows an empty box, and only the whole name in the right spelling counts. After a typing mistake the game says `not a legal name` and asks again. Nobody knows the name of every land. The page should find the card from a part of its name, from a name that is nearly right, or from a description, such as "that black blue land that can become a 4/4 shark". The rules for tournaments see it the same way: a player may describe a card, as long as it can be no other one. The owner noticed this in their own games. It serves "You can start a game from the browser in under a minute and follow what is happening" in `INTENT.md`.

## 2. Non-goals

- Picking a card for the person. The page shows names, and the person decides.
- Advice on which card is good to name. The order of the names follows rules that anyone can read.
- Understanding language. The description is matched by its words, without a model. What the words do not say, it does not find.
- Pictures in the list.
- The menus of models and Claude agents. They stay as they are, and so do the saved prompts.
- The deck builder. Its text and its check stay as they are.
- Questions in which Forge gives a short list of names. They have buttons already.

## 3. Interfaces

**The table.** When a person is asked to name a card, the answer to a `json` request has one more field beside `decision` and `view`:

    "names":{"all":["Academy Ruins",...],"mine":["Island",...],"about":["Legendary Land\n{T}: Add {C}. ...",...]}

- `all`: every name that this question accepts, each once, in alphabetical order.
- `mine`: those of them that are in the main deck with which this seat started the game, each once, in alphabetical order.

- `about`: for each name of `all`, at the same place, what is printed on that card: the type line, the power and toughness if it has them, its colors as words, and the rules text. The colors are those of the mana signs in its cost and its rules text and of its basic land types, so Restless Reef is blue and black.

The field stands in the answer and not in the view, so saved views and saved games do not grow. It comes again with each answer that has this question, and never with another question.

**The app.** `Person.Question` becomes

    record Question(int decision, ObjectNode view, JsonNode names)

`names` is null if the table sent none. The `seat` of `/game` gets the field `names`, unchanged, whenever it has the `view` of such a question. A page gets a view once for each question, so it gets the names once too. A friend's page gets the names for its own question only.

**The page** gets two functions without side effects, for the tests:

    // Letters, digits and single spaces, small, without accents. An apostrophe goes away, other signs become a space.
    function plainName(name)
    // At most 8 names for what was typed, best first. shown: names that the opponent has shown.
    function findNames(typed,names,shown)
    // The names that a description fits, and how many there are: {names,count}. At most 8 names.
    function describedNames(typed,names,shown)

## 4. Behavior

**What counts as the same.** Names are compared after `plainName`. So `barad dur` is Barad-dûr, and `urzas saga` is Urza's Saga.

**The list below the box** changes with every letter. It has at most eight names, in these groups:

1. The name is what was typed.
2. The name begins with what was typed.
3. Each typed word begins a word of the name, in any order: `foun hal` finds Hallowed Fountain.
4. The name contains what was typed: `ountai`.
5. Close enough: each typed word is nearly the beginning of a word of the name. For a word of 4 or 5 letters one mistake is allowed, for a longer one two, and for a shorter one none. A mistake is a letter that is wrong, missing or too many, or two neighbours that changed places. So `halowed fontain` finds Hallowed Fountain. Fewer mistakes stand first.

A name stands only in the first group that fits. Inside a group, or inside the same number of mistakes, the names that the opponent has shown stand first, then those of the own deck, then the others, each part in alphabetical order.

**A description.** If the text has two words or more, or fewer than eight names were found by name, the page also looks for cards that the words describe. They stand below those found by name, eight lines in all.

- Words that say nothing are left out: `a, an, and, are, can, card, become, becomes, has, have, into, is, it, of, one, or, that, the, to, turn, turns, which, who, with, you, your`.
- Each other word has to begin a word of the card's name, type, colors, power and toughness or rules text. `4/4` counts as one word. An `s` at the end of a word of more than four letters does not matter.
- `shark land` and `that black blue land that can become a 4/4 shark` both find Restless Reef and nothing else.
- With more matches than fit, the line below says how many there are: `16 cards fit. Add a word.` The order is that of a group above.
- Behind a card found this way stands the first line of its rules text that has one of the words, cut to one line.
- Nearly right spelling counts for names only.

**Before anything is typed** the list has the names that the opponent has shown and then those of the own deck, eight at most. Behind such a name stands `Ben has shown it` or `In your deck`, also while typing.

**What the opponent has shown** is what this page has shown already: the names of the opponent's cards on the battlefield, on the stack, in the graveyard, in exile and in the command zone, in the pictures of this game so far and in the open question, and cards of theirs that were revealed to this seat. The page takes them from what it has and asks nobody for more. A face-down card does not count.

**Nothing here may tell about hidden cards.** `all` depends on the question alone. No name is marked, moved or left out because of a card in the opponent's hand or library.

**Choosing.**

- A click on a name writes it into the box. `Done` sends it. So does Enter.
- The arrow keys down and up move through the list, and Enter writes the marked name into the box. A second Enter sends it. Escape takes the mark away.
- What is sent is the name in Forge's spelling, also if it was typed in small letters or without an accent.
- If the text in the box is no name of the list `all`, `Done` is off, and Enter without a mark does nothing. Below the box stands `No card has exactly this name. Pick one from the list.` With no name in the list at all: `No card like this can be named here.` A description is never sent, also if it fits one card only: the person picks the card.
- Never is a name sent that the person did not type in full or pick.

**On the screen.** The room for eight names is there from the start, so nothing moves while typing. The list never covers the box or `Done`. In a low window it scrolls. It is a list box for a screen reader: the box says that it has a list, and the marked name is read out. Names are written with `textContent`.

**When something goes wrong.** If the table sent no names, for example because `runtime/` is older than the app, or because making the list failed, the page has the plain box of today, which sends what was typed. A failure in making the list never ends a game. If the game refuses a name, it asks again, as today.

## 5. Acceptance criteria

- **AC-1** For `NAME a card for Petrified Hamlet: Land`, a person's answer from the table has `names`. `all` has Hallowed Fountain and Barad-dûr, no Shock, no name twice, and is in alphabetical order. Each fiftieth name in it is accepted as an answer.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::theNamesThatCount
- **AC-2** `mine` has the lands of the own deck and no other card, also when they have been drawn or played. A card of the opponent's deck that is not in the own one is not in it.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::theNamesOfYourDeck
- **AC-3** Two games that differ only in the opponent's hand, library and deck give the same `names`, byte for byte.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::theNamesSayNothingHidden
- **AC-4** Other questions have no `names`, and neither has the saved view of this one. A seat without a person makes no list. If making the list fails, the question comes without it and the game goes on.
  Check: src/test/java/com/dnabusleyllc/magictable/ViewChannelTest.java::namesOnlyWithTheirQuestion
- **AC-5** The app passes `names` on with the view of its question, once, and not to the other seat or to a page that watches.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java::namesComeWithTheQuestion
- **AC-6** A friend gets `names` for their own question, and nothing of them for the owner's.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::namesForAFriend
- **AC-7** `findNames` finds a name in each of the five groups, with the examples of section 4, in the order of section 4, and eight names at most.
  Check: tests/test_viewer.py::Page.test_find_a_card_name
- **AC-8** The mistakes that are allowed, by the length of the word: one letter wrong, missing, too many, and two that changed places. With one mistake more the name is not found.
  Check: tests/test_viewer.py::Page.test_a_name_that_is_nearly_right
- **AC-9** Names that the opponent has shown stand first in their group and before anything is typed, each with its words behind it. A card that is only in the opponent's hand in the test's data, and a face-down card, change nothing.
  Check: tests/test_viewer.py::Seat.test_names_the_opponent_has_shown
- **AC-10** A click, and the arrow keys with Enter, write the name into the box and send nothing. `Done` or a second Enter sends it once, in Forge's spelling.
  Check: tests/test_viewer.py::Seat.test_pick_a_card_name
- **AC-11** A text that is no name is not sent, by `Done` or by Enter, and the page says why. A name typed in small letters is sent in Forge's spelling.
  Check: tests/test_viewer.py::Seat.test_a_text_that_is_no_name
- **AC-12** Without `names` the box works as before.
  Check: tests/test_viewer.py::Seat.test_a_box_without_names
- **AC-13** A name with HTML in it stays text.
  Check: tests/test_viewer.py::Seat.test_names_are_text
- **AC-14** `about` has as many entries as `all`. That of Restless Reef has Land, blue, black, 4/4 and Shark. It is the printed card, whatever happens on the board.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::whatIsPrintedOnThem
- **AC-15** `describedNames` finds only Restless Reef for the two descriptions in section 4, from a list with other Restless lands and other blue and black lands. A word that fits nothing finds nothing. More than eight matches give eight names and the right number.
  Check: tests/test_viewer.py::Page.test_a_card_by_its_description
- **AC-16** Cards found by a description stand below those found by name, with the line that fits, and are picked in the same way. A description that fits one card is not sent by Enter without a mark.
  Check: tests/test_viewer.py::Seat.test_pick_a_described_card
- **AC-17** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-18** By hand, in a real game with Petrified Hamlet: type a few letters, a name with a mistake and a description, and pick with the mouse and with the keys. Nothing jumps, and the list keeps up with typing, also with all names of Forge (a test page with about 35,000).
  Check: manual: play decks/azorius.txt as Me and name a land; the builder measures the time for one letter with 35,000 names in the headless browser and writes it in the pull request

## 6. Context files

- `ClaudeController.java`: `askCardName`, `show`, and in `Seat` `open()` and `requestView`. The list belongs to the open question and has to go away with it.
- `Person.java`: `talk`, `Question`, `fits`. `Table.java`: the place that builds the seat, and `friendsSeat`, which lists the fields that a friend gets.
- `viewer.html`: the part with `kind=='name'` in `panel`, `reply`, and `pane`, which opens this question as a window over the board.
- `specs/014-no-void-games.md`: how a model gets this question. It does not change.

**Measured on 2026-12-30:** Forge knows 34,923 different names, about 0.6 MB, and 1,294 of them are lands, about 22 KB. With type, colors and rules text it is about 7.4 MB for all and 0.2 MB for the lands. Forge's own search does not care about capital letters.

**Tried on 2026-12-30** with the word search of section 4 on all lands of Forge: `that black blue land that can become a 4/4 shark` and `shark land` found Restless Reef alone. `blue black surveil land` found two, `red white land that becomes a creature` eight, `land that exiles a graveyard` sixteen. `land that taps for any color and makes creatures uncounterable` found none, because Cavern of Souls says it in other words.

About 230 lines of code in four files are expected. This is a Java change, so `make java`, the patch and `runtime.zip` belong to it.

## 7. Open questions

1. **Does a click on a name send it at once?** One click is faster, but a wrong one cannot be taken back, and the card names a land for the rest of the game. Suggestion: no, the click fills the box, and `Done` or Enter sends it.
2. **Is 7.4 MB all right when any card may be named?** For Petrified Hamlet it is 0.2 MB. On this computer 7.4 MB does not matter, and a friend waits a second or so, once for each such question. Leaving the descriptions out there would make it 0.6 MB. Suggestion: send them. Questions of that kind are rare, and there the description helps most.
3. **Should cards that the opponent has shown stand first?** It is public, and a player could look it up on the board. It does save the person from remembering it. Suggestion: yes, because this list is for a person, and it only says what the page has already shown.
