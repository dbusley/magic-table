---
id: "118-four-at-the-table"
title: "Commander for four: the table"
version: 1
status: draft
depends_on:
  - "101-commander-and-the-board-in-view"
  - "104-honest-words-at-a-cost"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/main/java/com/dnabusleyllc/magictable/OpenLog.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/DuelTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Engine.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/EngineTest.java"
  - "runtime.zip"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 118: Commander for four: the table

## 1. Purpose

Most people play Commander with four players, and the owner wants to play it with three friends. Forge can do it: on 2027-01-01 four of its AIs played a whole game, 62 turns in 91 seconds with just under 1 GB of memory, and three players dropped out one after the other. Our table, though, seats exactly two.

This is the first of three parts. After it the table can play a game with three or four players, and it tells each person what they may see. Spec 119 is the page, and spec 120 the menu and the links for friends. Until then nobody can start such a game from the browser.

## 2. Non-goals

- Models and Claude agents in such a game, and the coach. Their facts and prompts know one opponent.
- Other formats than Commander with more than two players, teams, and five or more.
- Any change to a game with two players: its views, pictures, files and prompts stay the same, byte for byte.

## 3. Interfaces

**The names.** The players are `Ada`, `Ben`, `Cleo` and `Dan`, in the order in which they sit. Forge draws who begins.

**What the table reads on stdin.** A game with two players keeps its three lines. With more, a line before them says how many:

    players 4
    Ada KEY deckfile
    Ben KEY deckfile
    Cleo KEY deckfile
    Dan AI deckfile
    ADMINKEY commander 1 2 3

`Engine.Guard` hands on as many lines as the first one asks for. Any other number than 3 or 4, another format than `commander`, or a seat that is neither a person's nor `AI`, is refused with a sentence, as decks that do not fit are today.

**The view of a seat (`SeatView`)**

| Field | What it says |
| --- | --- |
| `others` | A `Side` for each opponent, in turn order from the reader on, also for one who is out. Left out with two players |
| `them` | With more than two players the first one of `others` who is still in |
| `Side.out` | `true` for a player who is out. Left out otherwise |
| `Side.turn` | `true` for the player whose turn it is. Left out with two players |
| `Fight.at`, `Choice.at` | The name of the player who is attacked, or whose planeswalker or battle it is. Left out with two players |

**The picture (`Duel.spectate`)** has all players in `players`, in the order of the seats, with `out` in the same way.

**A new command of a seat:** `concede`. With more than two players that player is out, by Forge's own rule, and the game goes on. With two players it is not known, as today.

**Files.** `seat3.txt`, `seat4.txt` and their `.jsonl.gz` as for the first two seats.

## 4. Behavior

- **Attacking.** Each creature that can attack has one choice for each opponent still in and for each of their planeswalkers and battles. The label names the player: `Danitha Capashen 2/2 id7 -> Ben`. In one combat creatures can attack different players.
- **Blocking.** A player is asked only about creatures that attack them or their planeswalkers and battles. The others are told who attacks whom.
- **Asking.** Each player gets priority in turn order, as Forge gives it. What a person has set, such as full control or passing until their turn, holds for that seat alone. `Pass until my turn` ends when the turn of that person comes, and before that when something attacks or targets them, as today.
- **A player who is out** is not asked again. What was theirs leaves the board, as the rules say. Their seat still gets its view to the end: the public things, and their own hand no more. They see nobody else's hand.
- **The end.** The game ends when one player is left, or none. `result.txt` names the winner, and lists the others with the turn on which they went out, in that order.
- **Commander damage** is counted for each player from each commander, as today, now from up to three opponents.
- **The log.** The lines that are open to all stay the same kinds, now with four names.

### Hidden information

- Each player sees their own hand and nobody else's, whatever number plays. What a card shows to one player, such as with `look at target player's hand`, only that player's view has. What is revealed to all, all have.
- A face-down card shows what it is to its controller only.
- While one player is asked for a cost, all others see the board as it was before.
- A name from a card, such as a deck's own text, can never stand in for a player's name in the log.

### When something goes wrong

- If the table crashes, the game is void, as today.
- A seat that does not answer holds the game up, as today. Spec 120 says what the owner can do then.

## 5. Acceptance criteria

- **AC-1** With two players the lines on stdin, the views, the pictures, the files and the saved prompts are the same as before.
  Check: src/test/java/com/dnabusleyllc/magictable/DuelTest.java::DuelTest.twoPlayersAreAsBefore
- **AC-2** Three and four players start from the new lines, and every wrong form is refused with a sentence.
  Check: src/test/java/com/dnabusleyllc/magictable/DuelTest.java::DuelTest.seatsForFour
- **AC-3** Ten games of four of Forge's AIs, with a limit of turns, end without a crash, and the result names everyone in the right order.
  Check: src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java::RandomGamesTest.fourPlayersFinish
- **AC-4** A person attacks two players and a planeswalker of the third in one combat. Each defender is asked only about their own attackers.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::PersonTest.attacksSeveralPlayers
- **AC-5** In a game with four people no view and no picture has a card of another hand, of a library, a face-down card of somebody else or a cost that is being paid. Checked for each of the four, at every question of a whole random game.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::PersonTest.fourSeatsKeepTheirSecrets
- **AC-6** Looking at a hand shows it to one player only, and revealing it to all four.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::PersonTest.aLookIsForOne
- **AC-7** A player concedes on their own turn, on another one's, and while they are asked. The game goes on, they are not asked again, and their view has `out`.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::PersonTest.theGameGoesOnWithoutOne
- **AC-8** `others` and `them` are in the right order from every seat, before and after somebody is out.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::PersonTest.theOthersInTurnOrder

## 6. Context files

- `Duel.java`: `main`, `people`, `player`, where `forVariants` is told that two play, `spectate` and `writeViews`.
- `SeatView.java`: `of`. `ClaudeController.java`: `declareAttackers`, `declareBlockers`, and the places that look for the first player who is not this one.
- `Engine.java`: `Guard`. `OpenLog.java`: the names in its patterns. The app compiles it too.

About 350 lines of code. Past 450, stop and follow rule 8.

## 7. Open questions

1. **Three players too, or only four?** If a friend cannot come, three can still play, and the table does not care. Suggestion: three and four.
