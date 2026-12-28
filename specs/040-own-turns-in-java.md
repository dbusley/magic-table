---
id: "040-own-turns-in-java"
title: "The Java app prints a player's own turn"
version: 1
status: implemented
depends_on:
  - "031-start-a-game-in-java"
  - "037-new-game-in-java"
  - "039-a-players-own-turns"
produces: []
touches:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/Duel.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java"
  - "specs/031-start-a-game-in-java.md"
  - "specs/037-new-game-in-java.md"
---

# Spec 040: The Java app prints a player's own turn

## 1. Purpose

Spec 039 counts turns the way players do on the page and in `play.py` and `app.py`. The Java app prints a line for each game too, with Forge's running number. This spec changes that line, so that everything a person reads counts the same way. It waits for spec 037, which prints the line in a second place.

## 2. Non-goals

- The page and `/games`. Spec 039 does both, also for the Java app.
- Any change to `summary.json`, `replay.json.gz` or `Table`.
- Any other change to what the app prints.

## 3. Interfaces

In `ViewerApp`:

    /** The line for a game that is over. `game` is its summary, `on` is Games.lastTurn of its folder. */
    static String told(ObjectNode game, String on)

It is the only place that writes the line. A game started with `--deck-a` and `--deck-b` and the sets of `Launcher` both use it.

## 4. Behavior

| Game | Today | From now on |
| --- | --- | --- |
| Won | `Game 1: Ben, turn 13 (Ada life -1 \| Ben life 13)` | `Game 1: Ben, Ben's turn 7 (Ada life -1 \| Ben life 13)` |
| Draw | `Game 1: draw, turn 30 (...)` | `Game 1: draw, Ada's turn 15 (...)` |
| Void | `Game 1: void, turn 0 (stopped)` | `Game 1: void (stopped)` |
| The turn is not known | | `Game 1: Ben (...)` |

A void game never has a turn, whatever `on` is. The lines are those of `app.py` after spec 039. The turn comes from `gamelog.txt` in the folder that the summary names. If the log cannot be read, the turn is left out, and the game counts as before.

- The stand-in for Forge in the tests, `app/src/test/java/com/dnabusleyllc/magictable/Duel.java`, writes a `gamelog.txt` whose turns fit its result.
- `specs/031-start-a-game-in-java.md` and `specs/037-new-game-in-java.md`, one version up each: their examples of the line.

Expect about 15 lines of code in two files.

## 5. Acceptance criteria

- **AC-1** `told` gives the lines of section 4 for a win, a draw, a void game with and without a turn in `on`, and a turn that is not known.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::tellsThePlayersOwnTurn
- **AC-2** A game started with two decks prints the last turn as that player counts it, from the log the stand-in wrote.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::printsThePlayersOwnTurn
- **AC-3** Each game of a set started from the menu prints the same form.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::printsThePlayersOwnTurn
- **AC-4** It works with Forge.
  Check: manual: run `./gradlew -q :app:run --args="--deck-a=red --deck-b=auras"`. The printed turn is the one in the page's result. `turns` in the game's `summary.json` is still Forge's number.

## 6. Context files

- `specs/039-a-players-own-turns.md`: how turns are counted, and `Games.lastTurn`.
- `ViewerApp.play`, and the place in `Launcher` that prints a game once spec 037 is built.
- `app.py`: `Launcher`, whose line this has to match.

## 7. Open questions

None
