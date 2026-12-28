---
id: "060-your-own-decks-in-the-app"
title: "The app checks, saves and plays a player's own decks"
version: 1
status: draft
depends_on:
  - "041-games-with-a-commander"
  - "043-models-in-the-java-app"
  - "044-a-persons-seat-in-the-app"
  - "056-card-pictures"
  - "059-check-a-deck"
produces:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Decks.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/DeckCheck.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/DecksTest.java"
touches:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Engine.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/EngineTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - ".gitignore"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
---

# Spec 060: The app checks, saves and plays a player's own decks

## 1. Purpose

The second of three parts of step Q, the deck builder. The app can check a deck with the program of spec 059, save it, give it back, and start a game with it. Spec 061 is the page that uses this.

Useful by itself: a file that a player puts into `decks/mine/standard/` shows up in the New game menu and is checked before the game. It serves "try decks and matchups" in `INTENT.md`.

## 2. Non-goals

- Any change to `viewer.html`. That is spec 061.
- Any change to a Python program. `app.py` does not list a player's own decks. `play.py` can play one by its path.
- Changing, checking against a format, or deleting a deck of the repository.
- Deleting or renaming a player's own deck in the app.
- Starting a Brawl or Commander game from the menu.
- Rebuilding `runtime.zip`, or any change in `src/`.
- Reading a deck's text in the app. Only `DeckCheck` does that.

## 3. Interfaces

### Files

A player's own decks are in `decks/mine/FORMAT/NAME.txt`. `FORMAT` is `standard`, `pioneer`, `modern`, `historic`, `any`, `brawl` or `commander`. The file holds the tidy text of spec 059. `.gitignore` gets `/decks/mine/`.

A deck's **id** is its path below `decks/`, without `.txt`:

| Id | Deck |
| --- | --- |
| `red` | A Constructed deck of the repository |
| `brawl/torbran` | A Brawl deck of the repository |
| `mine/standard/Burn` | A player's own |

### Requests

The GETs and POSTs have the checks of today: `Host`, `Origin`, and `X-Magic-Table` for a POST. The routes exist only with the menu, as `/start` does. Otherwise a GET is a 404 and a POST a 403.

**`GET /decks`**

    {"formats":[{"id":"standard","name":"Standard"}, ...],
     "list":[{"id":"mine/standard/Burn","name":"Burn","format":"standard","mine":true},
             {"id":"red","name":"Mono-Red","format":"any","mine":false}, ...]}

The formats are in the order of the list above, with the names Standard, Pioneer, Modern, Historic, Any cards, Brawl and Commander. A player's own decks come first, then those of the repository, each sorted by name.

**`GET /deck?id=ID`**: one entry of that list, with `text`, the content of the file. For an id that is not in the list: `{"error":"There is no such deck."}`.

**`POST /check`** with `{"format":"standard","text":"..."}`: the answer of `DeckCheck`, unchanged, with `"error":""` in front. If it could not be checked, only `error`, with the text for the person.

**`POST /save`** with `{"format":"standard","name":"Burn","text":"...","was":"mine/standard/Burn"}`: the answer of `/check`, and `id` at the end if the deck was saved. `was` is the id of the deck that was opened, or `""`.

The body of `/check` and `/save` may have 65,536 bytes. For every other POST it stays at 4,096.

**`/options`** gets one more field, last: `"builder": true`. `decks` also has a player's own Constructed decks, after those of the repository, with the name and the format: `Burn (Standard)`.

### Classes

Package `com.dnabusleyllc.magictable.app`. `Decks` does not import Spring.

    /** The decks in decks/, and a player's own in decks/mine/. */
    final class Decks {
      Decks(Path folder)
      /** What GET /decks answers. */
      ObjectNode list()
      /** What GET /deck answers. */
      ObjectNode read(String id)
      /** What POST /check answers. */
      ObjectNode check(String format, String text)
      /** What POST /save answers. */
      ObjectNode save(String format, String name, String text, String was)
      /** Why a game cannot start with these decks, for the person, or "". Checks only a player's own. */
      String problem(List<String> ids)
      /** The ids for a format of the table: "", "brawl" or "commander". Those of the repository first. */
      static List<String> ids(Path folder, String format)
      /** The file of an id that ids() gave. */
      static Path file(Path folder, String format, String id)
    }

    // Engine
    /** Starts a program of the engine that reads stdin to its end. It has no Guard. */
    static Process run(Path runtime, String main) throws IOException

`Table.decks(folder, format)` returns what `Decks.ids` does. For Brawl and Commander, a deck of the repository keeps its short id there, such as `torbran`, so `--deck-a=torbran` stays. So both of these work on the command line:

    ./gradlew -q :app:run --args="--deck-a=mine/standard/Burn --deck-b=red"
    ./gradlew -q :app:run --args="--format=brawl --deck-a=mine/brawl/Mice --deck-b=torbran"

## 4. Behavior

### Checking

- Each check starts `DeckCheck` once, with a limit of 512 MB of memory, writes the decks to its stdin and closes it. That took about 2.6 seconds in a trial. Nothing stays open between two checks.
- One check runs at a time. The others wait. No lock that Stop, `/game` or `/answer` needs is held meanwhile.
- After 30 seconds the program is killed.
- If the app is killed, the program ends by itself, because its stdin has ended.
- Its stderr is read and thrown away, unless it fails. Then its last lines go to the app's own stderr.

| What goes wrong | `error` |
| --- | --- |
| The card data is not unpacked | The text of `Engine.ready` |
| The format is not in the list | `Pick a format.` |
| The text is empty or only spaces | `Paste a deck first.` |
| The program takes more than 30 seconds | `The check took too long. Try again.` |
| It cannot be started, or ends without an answer | `The deck could not be checked. The window that Magic Table runs in says why.` |

A line end of any kind counts as one in the text, and a NUL is a line that is not understood.

### Saving

The checks come in this order. The first that fails gives `error`, and nothing is written.

1. **The name** has 1 to 40 characters: letters from A to Z in either case, digits, spaces, `-` and `'`. It begins and ends with a letter or a digit. Otherwise: `A deck's name can have up to 40 letters, digits, spaces, - and '.` So a name can never be a path, a hidden file or an option.
2. **It is free.** If another deck in the folder of the same format has that name, upper and lower case ignored, and its id is not `was`: `There is already a deck called Burn for Standard. Pick another name.`
3. **It can be checked**, as above.

Then:

- If the deck is not `usable`, nothing is saved. The answer has the problems and no `id`, and `error` is empty.
- If it is usable, the tidy text is saved, also with problems such as 40 cards or a banned card. So an unfinished deck can be kept.
- The file is written as `.part` beside it and then renamed, so a deck is never half written. If that fails: `The deck could not be saved: ` and the reason, without a path.
- Saving under another name or for another format makes a new file. The old one stays.

### Which decks there are

- `ids` lists what is in the folders at that moment, so a file put there by hand shows up. Hidden files, folders and names that rule 1 does not allow are left out. Symbolic links below `decks/mine/` are left out too.
- An id from a request is only compared with that list. It is never made into a path before.
- `title` of a player's own deck is the file's name. That is what the page, `summary.json` and the replay show: `Burn vs Mono-Red`. The format is only in the menu.

### Starting a game

`/start` takes a player's own Constructed decks as well. After the checks of today, and after `Engine.ready`, it calls `problem`:

- Only decks in `decks/mine/` are checked, both in one run of the program, and the same one once. With two decks of the repository nothing is started, and Start is as quick as today.
- If a deck does not fit, the game does not start: `Burn does not fit Standard: line 3: Black Lotus is not legal in Standard.` Only the first problem is named. If there are more, ` There are 4 more problems.` follows, or ` There is 1 more problem.` For the format `any` it says `Burn cannot be played: ` instead.
- The check takes seconds, and another set could start meanwhile. So `running` is asked after it, as today.

A game from the command line does not call `problem`. The table's own checks hold there, as for every deck: a card that does not exist, and in Brawl and Commander the deck rules, but not banned cards.

### Who may see what

- The page is told a player's decks only through these routes, which answer this computer alone.
- While a person plays, the opponent's deck name is not shown at the table (spec 053). Nothing here changes that.
- A deck's name and text are never written to the page as HTML, and are not printed by the app.

### Settled already

Spec 041 left banned cards and legal sets to step Q. For a player's own decks in the menu they are now checked.

### Tests without Forge

`app/src/test/java/com/dnabusleyllc/magictable/DeckCheck.java` is a stand-in, as `Duel.java` is there. It speaks the protocol of spec 059, knows a handful of names, and can hang, fail or print noise when the text asks for it.

### Other files

- `README.md`, "Decks": where your own decks are, that git ignores them, and that they are checked before a game from the menu.
- `docs/ARCHITECTURE.md`: a row for `Decks`, the routes, the folder, and the larger bodies under "Trust boundaries".
- `docs/java-move.md` and `specs/README.md`: what is built.

About 260 lines in five code files: 160 in `Decks`, 30 in `Web`, 25 in `Launcher`, 25 in `Table` and 20 in `Engine`. That is an estimate. If it grows past 300, stop and follow rule 8.

## 5. Acceptance criteria

**Checking**

- **AC-1** `/check` gives the program's answer unchanged behind `error`, for a good deck and one with problems. The program gets the format and the lines as spec 059 says.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/DecksTest.java::checksADeck
- **AC-2** Each row of the table in section 4 gives its text, and no process is left after any of them.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/DecksTest.java::whenACheckFails
- **AC-3** While a check hangs, `/game`, `/options` and Stop answer within a second.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::aCheckHoldsNothingUp

**Saving**

- **AC-4** A saved deck is read back with the tidy text, and saved again without a change to the file. A deck with format problems is saved and answers with both `id` and `problems`. One that is not usable is not saved.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/DecksTest.java::savesADeck
- **AC-5** `..`, `../red`, `a/b`, `a\b`, `.hidden`, an empty name, one of 41 characters, one with a line end and `é` are refused as names. No file appears anywhere.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/DecksTest.java::refusesNames
- **AC-6** A name that is taken is refused, also as `burn` for `Burn`, and accepted when it is `was`. The same name for another format is free. After a write that fails, the old file is unchanged and no `.part` is left.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/DecksTest.java::neverOverwritesAnotherDeck

**Listing**

- **AC-7** `/decks` has a player's own decks and those of the repository, in the order of section 3, and a file put there by hand. Hidden files, links and names with other characters are left out.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/DecksTest.java::listsDecks
- **AC-8** `/deck` gives the text of each deck in the list. For `../README`, `mine/standard/../../red`, an absolute path and an id with `%2e%2e` it says that there is no such deck.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::onlyDecksCanBeRead

**Playing**

- **AC-9** A game with `mine/standard/Burn` starts, gives the table that file, and is called `Burn vs Mono-Red` in `/games` and `summary.json`. On the command line it works with and without `--format`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::playsAnOwnDeck
- **AC-10** `/start` refuses an own deck with problems, with the text of section 4 for one problem, two and five. It makes no folder in `games/`. With two decks of the repository no check is started.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::checksOwnDecksBeforeAGame
- **AC-11** `/options` lists own Constructed decks after the others with their format, and no Brawl or Commander deck. Without own decks it answers as `app.py`, except for `person`, `nomodel` and `builder`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameMenuWithModels

**Safety**

- **AC-12** `/check` and `/save` are refused without `X-Magic-Table`, from another origin, and with 65,537 bytes. `/start` still refuses 4,097. All four routes are closed when the app shows a game of the command line.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::deckRoutesAreGuarded

**By hand**

- **AC-13** It works with Forge.
  Check: manual: save the example of spec 059 with `curl` for the format `any`, with 60 cards. It appears in the New game menu. Start a game with it as Me. Then put Black Lotus into a Standard deck by hand and start it: the menu says why not. `git status` shows no deck.

## 6. Context files

- `specs/059-check-a-deck.md`: the program and its protocol.
- `Launcher.java`: `options` and `start`. `Table.java`: `decks`, `title`, `line` and the constructor. `Web.java`: `doFilter` and `post`. `Engine.java`: `start`.
- `specs/037-new-game-in-java.md`: the checks of `/start` and their order.
- `EngineTest.java` and `TableTest.standIn`: how a test makes a runtime of its own.

## 7. Open questions

1. **Are your own decks kept out of git?** The repository is public, and `make verify` and the random games read every `decks/*.txt`. Suggestion: yes, in `decks/mine/`, which git ignores. That also means that git does not back them up.
2. **Can a deck that breaks the format's rules be saved?** Suggestion: yes, if every line is understood and every card exists. It cannot start a game from the menu until it fits. Whoever wants to play it anyway saves it as "Any cards".
3. **Can the menu start Brawl and Commander games?** The app can check and save these decks. But the menu plays Constructed only, and a person's seat in these formats is the second part of backlog item 14. Suggestion: not here. They play from the command line, as today, between two of Forge's AIs.
4. **Can a deck be deleted in the app?** You did not ask for it. Suggestion: not in the first version. The README says where the files are.
