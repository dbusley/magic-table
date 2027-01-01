---
id: "102-my-arena-games"
title: "My Arena games: results by deck, opponent and who went first"
version: 1
status: draft
depends_on:
  - "061-a-deck-builder-on-the-page"
  - "089-the-page-in-readable-files"
  - "090-java-and-python-in-one-format"
produces:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ArenaLog.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ArenaCards.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/ArenaLogTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/ArenaCardsTest.java"
touches:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "page/"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - ".gitignore"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 102: My Arena games

## 1. Purpose

On 2026-12-31 an agent read the owner's Arena games of four days and found something that the owner had not seen: one deck won nearly every game and lost each time to the same kind of deck. Counting was enough for that, without a model. This spec puts the counting on a page: results by deck, by opponent and by who went first, always with the number of games. It serves "teach you something about a deck" in `INTENT.md`.

**Size.** About 420 lines of code: the log about 150, the card names about 130, the server about 40, the page about 100. At 450, stop and follow rule 8.

## 2. Non-goals

- Anything during a match: no live view, no advice, no watching of the file. It reads when the person presses a button.
- Replays of Arena games, moments worth another look, practice against a matchup, and written reasons. Each would be a spec of its own.
- A guess of the page at the kind of deck the opponent played. Here the page shows colors and cards, and the person types the kind. See open question 6.
- Draft and sealed, and a login, an upload or any request to Arena or to another website.
- Matches of more than one game as one result. Each game counts by itself. No such match was in the logs seen so far.
- A model, and any use of these games for training.

## 3. Interfaces

**Command line.** `--arena=FOLDER` turns it on. FOLDER holds Arena's logs, `UTC_Log - *.log`, `Player.log` or `Player-prev.log`, and the card names, `Raw_CardDatabase_*.mtga`, directly or in any folder below it, at most four deep. So Arena's own folder works, and so does a folder with copies. A folder that does not exist stops the app with a sentence that names it. Without the option there is no button and both addresses answer 404.

**`GET /arena`** answers what is saved, newest first. **`POST /arena`** with `{}` reads the logs, saves what is new and answers the same. **`POST /arena`** with `{"deck": "d1", "name": "Blue-black"}` names a deck, and with `{"game": "<id>", "kind": "green landfall"}` the opponent's kind of deck. A name has at most 40 characters, an empty one takes it away.

    {"games": [{"id": "...", "at": "2026-12-30T21:04:11Z", "queue": "Ladder", "commander": "",
                "deck": "d1", "first": true, "won": true, "end": "game", "turns": 15,
                "colors": "G", "seen": ["Mossborn Hydra"], "kind": "green landfall", "gaps": 0}],
     "decks": [{"id": "d1", "name": "Blue-black"}],
     "read": {"logs": 2, "new": 5, "skipped": 0, "warnings": []}}

- `first` is null when nobody had a turn yet. `won` is null for a draw. `end` is `game`, `conceded`, `time` or `other`.
- `colors` are those of the spells that the opponent cast, in the order `WUBRG`. `seen` are the names of these spells, each once.
- `turns` counts both players' turns, as Arena does.

**On disk.** `arena/<id>.json` for each game and `arena/decks.json`, beside `games/`. `arena/` is in `.gitignore`.

**New classes**, both without Spring: `ArenaLog` reads one log line by line into games. `ArenaCards` opens the card names for reading only and gives a name for a number.

## 4. Behavior

**Reading.**
1. Only lines with `greToClientEvent` or `matchGameRoomStateChangedEvent` count. A line that is not whole JSON is skipped and counted in `skipped`.
2. A game begins with `GREMessageType_ConnectResp` and ends with `finalMatchResult`. One without an end is not saved: it may still be running. It is read again next time.
3. Messages are applied in order, and an undo (`GameStateUpdate_Undo`) goes back to the state in `prevGameStateId`, so that no spell counts twice.
4. A game that is saved already is left alone, whatever the log says now. So names and kinds stay, and reading the same log twice adds nothing.
5. A game in which Arena left out a part (`[Message summarized`, or a state that does not follow the last one) gets `gaps`. Result, deck, queue and length stay. The page says at such a game: `Arena's log has a gap here. Some of the opponent's cards may be missing.`

6. The id of a game is the match's id and the number of the game in it. The time is that of its start.

**What stands where in the log,** seen in 47 games of December 2026. Each useful line has one JSON object, from its first `{` on. Arena has not written this down anywhere, so an update may change it.

| What | Where |
| --- | --- |
| time | `timestamp` at the top of the object, text, milliseconds since 1970 |
| start, the person's seat, the deck | `GREMessageType_ConnectResp`: `systemSeatIds[0]`, `connectResp.deckMessage` with `deckCards` and `commanderCards` |
| match and game | `gameStateMessage.gameInfo`: `matchID`, `gameNumber`. In the room's messages `gameRoomConfig.matchId` and `finalMatchResult.matchId` |
| queue | `eventId` of `gameRoomConfig.reservedPlayers`. Nothing else is taken from there |
| result | `gameRoomInfo.finalMatchResult.resultList`, the entries with `MatchScope_Game`: `winningTeamId`, and `reason` with `ResultReason_Game`, `_Concede` or `_Timeout` |
| turns, who went first | `gameStateMessage.turnInfo`: `turnNumber`, and `activePlayer` of turn 1 |
| what was cast | the annotation `AnnotationType_UserActionTaken` for a card of the other seat |
| a card | `gameObjects`: `grpId`, and `color` with `CardColor_White` and so on. No `color` means colorless |
| a card's new number in another zone | the annotation `AnnotationType_ObjectIdChanged` |

Most states are `GameStateType_Diff` and hold only what changed.

**Card names.** Arena's file is an SQLite database with pages of 4,096 bytes and text in UTF-8. Table `Cards`: `GrpId`, `TitleId`, `ColorIdentity`. Table `Localizations_enUS`: `LocId`, `Formatted`, `Loc`. A name is the `Loc` with the card's `TitleId` and `Formatted` 1, without `<...>` tags. The first number of a row is not its rowid, because the columns are declared `INT`. `ArenaCards` finds the columns by their names in the table's own text, so a new column does no harm. It reads both tables once, when the button is pressed. Names are saved with each game.

**Private things.** Names of players, account ids and anything else about a person in the log are never saved, sent to the page or printed, also not in an error. Only the fields in section 3 leave `ArenaLog`.

**The same deck.** Two games have the same deck if they have the same commander, or, without one, at least two thirds of their cards in common. A new deck is called by its commander, or `Deck 1`, `Deck 2` and so on, until the person names it.

**The page.** The menu has a button `My Arena games`. It opens a dialog with `Read the new games` and, if there are games:
- **By deck:** wins and losses, then the same when going first and when going second.
- **By opponent,** for the deck that is picked: one row for each kind that was typed, and one for each set of colors without a kind.
- **The games,** newest first: date, deck, opponent, result, how it ended, turns, and the cards seen. Here the person types the kind.

Every row shows wins and losses as numbers. A percentage stands beside them only from 20 games on. Under the tables stands: `A few games show a tendency, not a proof.` Draws and games without a first turn are counted in their own words and never as a loss.

**When something goes wrong.** The dialog says so in one sentence, and what is saved stays:
- No log: where it looked, and that Arena must have been started once.
- `DETAILED LOGS: DISABLED`, or a log without any game message: to turn on detailed logs in Arena's options.
- No card names, or a file that cannot be read: results and colors are shown, with numbers in place of names.
- Games began but none ended, unknown cards, or unknown words for a result: `Arena may have changed its log. These numbers may be wrong.` with the counts.

**With a friend.** The friend's port has neither address, and nothing of it is in the friend's page.

## 5. Acceptance criteria

- **AC-1** A made-up log with a win, a loss by conceding, a loss on time and a draw gives these four games, with queue, first player, turns and colors as written there.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ArenaLogTest.java::readsResults
- **AC-2** A game without an end is not saved, and is saved once the log goes on and ends it.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ArenaLogTest.java::leavesARunningGame
- **AC-3** Reading the same log twice, and reading it again under another file name, adds nothing and changes no name or kind.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ArenaLogTest.java::addsEachGameOnce
- **AC-4** After an undo a spell counts once.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ArenaLogTest.java::goesBackAfterAnUndo
- **AC-5** A summarized message and a missing state give `gaps`, a broken line is skipped and counted, and the result stays right.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ArenaLogTest.java::marksGaps
- **AC-6** Player names and account ids of the log are in no saved file, no answer and no message.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ArenaLogTest.java::savesNobodysName
- **AC-7** A deck with a few cards changed stays the same deck, and another commander is another deck.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ArenaLogTest.java::knowsTheSameDeck
- **AC-8** The names of cards come out of a small card file made for the test, also when its tables take more than one page, and a broken or missing file leaves numbers.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ArenaCardsTest.java::readsNames
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ArenaCardsTest.java::aBrokenFileGivesNumbers
- **AC-9** Without `--arena`, and on the friend's port, `/arena` answers 404. A POST needs the header of every other POST.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::arenaIsForTheOwnerAlone
- **AC-10** The tables count right, show a percentage from 20 games on and not before, and never count a draw as a loss.
  Check: tests/test_viewer.py::Page.test_arena_tables
- **AC-11** Each sentence for something wrong stands in the dialog, and names from a log are shown as text.
  Check: tests/test_viewer.py::Page.test_arena_says_what_is_wrong
- **AC-12** The dialog fits at 1280 by 720 and at 390 wide, with 200 games.
  Check: tests/test_layout.py::Layout.test_the_arena_dialog_fits
- **AC-13** Real logs give the same games and results as the agent's count of 2026-12-31.
  Check: manual: on the computer with the logs, start the app with `--arena=` and the folder with the seven copies, press Read the new games and compare.

## 6. Context files

- `app/.../Games.java` and `Decks.java`: how files of a person are read and written safely.
- `app/.../Web.java`: routes, the header for POSTs, and the friend's port.
- `docs/adr/0007-models-stay-in-python.md`: why this is Java.
- Spec 089: where the page's source is.

## 7. Open questions

1. **May the project read Arena's log at all?** `INTENT.md` says under "Not trying to do": "Connect to MTG Arena or any online client, or help anyone during a live match there or anywhere else." Reading a file after the match is neither, but the file should say so, and only the owner changes it. Suggestion: add after that sentence: "After a match, a person may let the app read the log that Arena keeps on their own computer, to see their own results. It reads only when asked, connects to nothing, and saves nobody's name."
2. **How are the card names read?** Arena keeps them in an SQLite file, and Java has no reader for it. Ways: a small reader of our own, for reading only and only for these two tables, about 130 lines. Or the library `sqlite-jdbc`, which is less code here but brings programs for each system along, and Defender already stopped our download once. Suggestion: our own small reader. It reads and never writes, so a mistake in it costs a name and no data.
3. **On which computer?** Arena and its logs are on the PC, the app usually runs on the Mac. Arena deletes old logs, so reading soon after playing matters. Suggestion: run the app on the PC for this, with `--arena=` and Arena's folder. A copy of the logs and the card file in a folder on the Mac works as well, with the same option.
4. **When are two decks the same?** A deck changes by a few cards from day to day. Suggestion: the same commander, or two thirds of the cards in common. The agent used more than 40 common cards, which is nearly the same for a deck of 60.
5. **From how many games on is there a percentage?** Under that, the page shows only wins and losses. Suggestion: 20. With fewer, one game moves it by more than five points.
6. **Should the page name the opponent's deck itself, and say so when it disagrees?** The owner's words: "You thought it was green landfall, we think it was Selesnya tokens, for these reasons." It needs rules for what makes a deck one kind or another, about 100 lines more, which does not fit here. Suggestion: yes, in a spec of its own right after this one. This spec already saves what it needs, the colors and the cards seen. Then: the guess and the person's word are two fields, and neither replaces the other. The guess comes from the colors and from what the cards seen do, such as landfall, tokens or one creature type, and shows these cards as its reason. Only when the cards contradict the person's word, one quiet line stands beside it, such as "You thought it was green landfall. We think it was Selesnya tokens, for these reasons: 3 white cards, 4 cards that make tokens, and no landfall among the 9 cards seen." The reasons always stand there, with the names of the cards. It is for information: no question, no button, nothing to dismiss, and the person's word stays as it is. With few cards seen there is no such line.
