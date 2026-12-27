---
id: "039-a-players-own-turns"
title: "Count turns the way players do: the page, the Terminal and the docs"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "007-readable-viewer"
  - "024-finished-games-in-java"
  - "031-start-a-game-in-java"
produces: []
touches:
  - "viewer.html"
  - "viewer.py"
  - "play.py"
  - "app.py"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Games.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/GamesTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java"
  - "tests/test_viewer.py"
  - "tests/test_play.py"
  - "tests/test_safety.py"
  - "README.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "docs/how-i-play.md"
  - "docs/viewer.png"
  - "specs/README.md"
  - "specs/007-readable-viewer.md"
---

# Spec 039: Count turns the way players do

## 1. Purpose

Forge numbers the turns of both players in one row, so its turn 7 is usually somebody's fourth. Players count their own turns. Wherever a person reads a turn, it now says whose it is and counts only that player's, as in "Ada's turn 3". This serves "follow what is happening and why" in `INTENT.md`.

Spec 040 does the same for the line that the Java app prints. It is separate because both together would change seven code files, and the limit is five.

## 2. Non-goals

- Any change to a prompt, a menu or a command. What a model reads is a later step, see section 4.
- Any change to Forge, the three Java files of the table, `runtime.zip` or the table's protocol.
- Any change to what is in a saved file. Forge's number stays in `summary.json`, `replay.json.gz`, `decisions-NAME.txt`, `gamelog.txt` and the transcripts.
- Changing the numbers in specs that are built, in ADRs or in `tests/prompts/`. They are records.
- Changing the model's own words. A reason that says "turn 10" stays as the model wrote it.
- `seat.py`, `table.py` and `PILOT.md`. Claude agents read those.

## 3. Interfaces

### The page, `viewer.html`

Three new functions between `// pure:start` and `// pure:end`:

    // The players' own turns by Forge's number: ownTurns(frames)[7] is "Ben's turn 4". Index 0 is ''.
    function ownTurns(frames)
    // A saved result as a person reads it: 'Ben wins on turn 9' gives "Ben wins on Ben's turn 5".
    function ending(result,turns)
    // A line of Forge's log as a person reads it: 'Turn: Turn 7 (Ben)' gives "Ben's turn 4". Other lines are unchanged.
    function logLine(line,turns)

`turns` is what `ownTurns` returns. `actions` still gives Forge's number in `turn`.

### `viewer.py`

    def turn_owners(log):
        """Whose turn each was, from Forge's log or a seat's transcript: {7: 'Ben'}."""

    def own_turn(owners, n):
        """Forge's turn n as that player counts it, "Ben's turn 4", or '' if a turn up to n is missing."""

    def last_turn(folder):
        """The last turn of the game in this folder, "Ben's turn 5", from its gamelog.txt, or ''."""

### `play.py`

    class Seat:
        turns: dict    # as turn_owners gives, filled by parse
        def own(self, text):
            """The text as a person reads it: turns are the players' own."""

### `/games`

Each game gets one more field, at the end: `on`, the text of `last_turn`, or `""`. It is `""` whenever `winner` is `void`. `turns` stays Forge's number.

    {"id": "20261225-182800-1-50000", "winner": "Ben", "turns": 21, "label": "...", "on": "Ben's turn 11"}

In `Games.java`:

    /** viewer.last_turn: the last turn of the game in this folder as that player counts it, or "". */
    static String lastTurn(Path game)

## 4. Behavior

### How turns are counted

Forge writes `Turn: Turn 7 (Ben)` in its log when a turn begins. Ben's own number is how many such lines up to that one name Ben. So a player who takes two turns in a row counts both, and the opponent's number stands still.

- A line counts only if all of it has that form. The number is 1 to 9999, in the digits 0 to 9.
- Before turn 1 nothing changes: the page says "Opening hands".

**The page can miss a turn.** A replay has no `gamelog.txt` in it, and the recorder loses log lines when a lot happens between two pictures. So `ownTurns` takes the owner of a turn from, in this order:

1. a `Turn:` line in any frame, also a later one than the frame shown
2. `active` of the last frame with that number
3. the player who did not have the turn before it. For missing turns at the start, it counts back from the first known turn in the same way.

An extra turn is wrong only if both its line and every picture of it are lost.

### What a person reads

| Where | Today | From now on |
| --- | --- | --- |
| Page, top | `Turn 7, Ben: first main phase` | `Ben's turn 4: first main phase` |
| Page, headings in "What happened" | `Turn 7, Ben` | `Ben's turn 4` |
| Page, the result | `Ben wins on turn 9` | `Ben wins on Ben's turn 5` |
| Page, the result of a draw | `draw wins on turn 30` | `Draw on Ada's turn 15` |
| Page, "Full game log" | `Turn 7 (Ben)` | `Ben's turn 4` |
| Page, the list of games | `12/25 18:28 · Ben · turn 21` | `12/25 18:28 · Ben won on Ben's turn 11` |
| `play.py`, a result | `Game 1: Ben won on turn 9 (...)` | `Game 1: Ben won on Ben's turn 5 (...)` |
| `app.py`, a result | `Game 1: Ben, turn 9 (...)` | `Game 1: Ben, Ben's turn 5 (...)` |
| Terminal game, the board | `== Turn 7 (MINE) MAIN1 \| me 20 life` | `== Ada's turn 4 (MINE) MAIN1 \| me 20 life` |
| Terminal game, the events | `Turn: Turn 8 (Ben)` | `Ben's turn 4` |
| `--show` | `T7 Ada: play Mountain  [...]` | `Ada's turn 4, Ada: play Mountain  [...]` |

- In the list of games, a draw is `draw on Ada's turn 15`, and any other winner, such as `void` or `?`, stands alone.
- "Ben's turn" beside the phases has no number and stays.
- The lines of a void game are the same as before in `play.py`. In `app.py`, `Game 1: void, turn 0 (stopped)` becomes `Game 1: void (stopped)`.
- `--show` prints the new form and still saves `T7 Ada: ...` in `decisions-Ada.txt`.
- `Seat.own` is used only where `decide` prints for a person. `prompt` never calls it, and `state` and `events` keep Forge's words, because `menu`, `guard` and the tools read them.
- `play.py` and `app.py` call `last_turn` when `one_game` has returned.

### Old games

Every saved game shows the new numbers, because they are worked out when it is shown. No file is rewritten.

### When the number is not known

Forge's number is never shown in its place. The text leaves the turn out:

| Where | Shown |
| --- | --- |
| Page, the result | `Ben wins`, or `Draw` |
| Page, the list of games | `Ben won` |
| `play.py` | `Game 1: Ben won (...)` |
| `app.py` | `Game 1: Ben (...)` |
| Terminal game | `== Ada's turn (MINE) MAIN1`, `Ben's turn` |
| `--show` | `Ada: play Mountain  [...]`, also before turn 1 |

`last_turn` gives `''` if `gamelog.txt` is missing or cannot be read, if it has no turn, or if a turn is missing in it. Bytes that are not UTF-8 are replaced and do no harm. `Games.lastTurn` does the same. A result that does not have the form of the table, such as `Game not finished`, is shown as it is.

### Docs

- `docs/how-i-play.md`, after its first paragraph: "Turns here are a player's own: turn 4 is the fourth turn that player takes."
- `README.md`, "The viewer": turns are counted for each player, as players do, and the files in `games/` keep Forge's number, which counts both.
- `CLAUDE.md`, "Style": "In text for people, a turn is a player's own, such as 'Ada's turn 3'. Forge's running number stays in files and prompts." In "Testing with a real model": the `T7` in a decisions file is Forge's number.
- `docs/ARCHITECTURE.md`: `on` in `/games`, where the counting is, and that `turns`, `T7` and the transcripts have Forge's number.
- `specs/007-readable-viewer.md`, one version up: its two examples of a turn's heading.
- `docs/viewer.png`: a new picture, of a saved game with a similar board, 1280 x 900.
- `specs/README.md`: the turns below, and backlog item 40 from "What a model reads".

These turns in `specs/README.md` are Forge's. They were converted with the games' logs:

| Item | Game | Today | New |
| --- | --- | --- | --- |
| 32 | `20261225-005728-83-51857` | turn 15 | Ada's turn 8 |
| 33 | `20261224-231038-42-59132` | turn 16 | Ada's turn 8 |
| 33 | `20261224-225030-35-51326` | turn 14 | Ada's turn 7 |
| 34 | `20261224-222241-24-54060` | turn 9 | Ada's turn 5 |
| 35 | `20261225-014150-98-51698` | turns 2, 4, 12 and 16 | Ada's turns 1, 2, 6 and 8 |
| 36 | `20261224-213701-8-49736` | turn 14 | Ada's turn 7 |

The results of spec 019 already count the opponent's own turns. Its two games there become "Ben's turn 5" and "Ben's turn 6", and its table says "by their turn 4" and "by their turn 6".

### What a model reads

Nothing changes in this spec. A later one could change the prompt, in `Seat.you` only:

| Today | Then |
| --- | --- |
| `== Turn 7 (YOUR TURN) MAIN1 \| you 20 life` | `== Your turn 4, MAIN1 \| you 20 life` |
| `== Turn 8 (OPPONENT'S TURN) MAIN1 \| you 20 life` | `== Opponent's turn 4, MAIN1 \| you 20 life` |
| `Turn: Turn 8 (opponent)`, in the recent events | `Opponent's turn 4` |

**Suggestion: test it on saved decisions first, and do not hurry.**

- It changes nearly every prompt. All saved prompt files change, and the two baseline runs of spec 029 no longer compare with later runs.
- There is little to win. Of 28,921 saved reasons, 52 name a turn by number.
- Small changes of wording have made this model worse before, in specs 009, 018 and 028.
- The test asks whether it does harm: the same saved decisions with today's words and the new ones, and marks for unusable replies and for blunders that must not go up. That costs no game.
- If it passes, it goes into games together with the next wording that passes a test, so the baseline is played again once and not twice.

This becomes backlog item 40.

### Size

About 90 lines of code in five files: 30 in `viewer.html`, 25 in `viewer.py`, 20 in `play.py`, 3 in `app.py` and 15 in `Games.java`.

## 5. Acceptance criteria

**Counting**

- **AC-1** `ownTurns` counts each player's own turns, whoever begins. With turns of Ada, Ben, Ben, Ada it gives "Ada's turn 1", "Ben's turn 1", "Ben's turn 2" and "Ada's turn 2".
  Check: tests/test_viewer.py::Page.test_own_turns
- **AC-2** `ownTurns` fills a missing turn from a later line, from `active` and by taking turns, in that order. A line wins over `active`. Missing turns at the start and several in a row are filled.
  Check: tests/test_viewer.py::Page.test_own_turns_with_gaps
- **AC-3** `turn_owners`, `own_turn` and `last_turn` give the same for a log with an extra turn. They give `''` for a missing file, an empty one, one with a missing turn, and a number that is not in it. A card or a line that only contains `Turn 3 (Ada)` is not counted. A transcript counts like a log.
  Check: tests/test_viewer.py::OwnTurns.test_from_the_log

**The page**

- **AC-4** The top of the page, the headings in "What happened" and the lines of the full log show the player's own turn. Before turn 1 the page says "Opening hands".
  Check: tests/test_viewer.py::Page.test_turns_are_the_players_own
- **AC-5** `ending` gives the text of section 4 for a win, a draw, a turn that is not known, `Game not finished` and an empty result.
  Check: tests/test_viewer.py::Page.test_ending
- **AC-6** `/games` has `on` for a game whose folder has a log. It is `""` without a log and for a void game. `turns` is Forge's number as before. The page's list shows `on` as in section 4, for a win, a draw, `void` and `?`.
  Check: tests/test_viewer.py::OwnTurns.test_list_of_games
- **AC-7** The Java app answers `/games` as `viewer.py` does, for games with a log, without one, with a gap, with an extra turn, with bytes that are not UTF-8, and for a void game.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameGames

**The Terminal**

- **AC-8** A person at the Terminal reads the board and the events with the players' own turns, also after an extra turn. A question without a known count shows the turn without a number.
  Check: tests/test_play.py::OwnTurns.test_person_reads_own_turns
- **AC-9** `--show` prints the player's own turn, and the line in `decisions-Ada.txt` is the same as before.
  Check: tests/test_play.py::OwnTurns.test_show
- **AC-10** `play.py` prints the last turn of a game as in section 4, for a win with a log and without one. The lines of a draw and a void game are unchanged.
  Check: tests/test_play.py::OwnTurns.test_result_line
- **AC-11** `app.py` prints its line as in section 4, for a win with a log and without one, a draw and a void game.
  Check: tests/test_safety.py::Menu.test_result_line

**Nothing else moves**

- **AC-12** `summary.json` has Forge's number in `turns`, and `result` in the replay is `Ada wins on turn 5` as before.
  Check: tests/test_play.py::OwnTurns.test_saved_files_keep_forges_number
- **AC-13** No file in `tests/prompts/` changes.
  Check: manual: `make verify` passes, and `git diff --stat main...spec/039-a-players-own-turns -- tests/prompts src runtime.zip` prints nothing.
- **AC-14** Saved games are counted right.
  Check: manual: with a throwaway script, compare `ownTurns` with `gamelog.txt` for every game in `games/` that has both. There is no difference. Say how many games were compared.
- **AC-15** The page reads well.
  Check: manual: run `python3 viewer.py` and open an old game and a new one. The top, the headings, the result, the full log and the list of games have no number of Forge's. The headings of each player count up by one. In a narrow window the longer list of games does not push anything out.
- **AC-16** The docs say it.
  Check: manual: `docs/how-i-play.md` has the sentence of section 4 once, and `git grep -nE '\bturns? [0-9]' README.md docs specs/README.md` shows no number of Forge's without saying so.

## 6. Context files

- `viewer.html`: `actions`, `happened`, `draw` and `list`, for every place that writes a turn.
- `viewer.py`: `Recorder.snap`, which keeps at most 40 log lines for each picture, and `Show.games`.
- `play.py`: `Seat.parse`, `Seat.you`, `Seat.decide`, the end of `one_game` and the printing in `main`.
- `app/src/main/java/com/dnabusleyllc/magictable/app/Games.java`: `list`, which has to match `Show.games`.
- `docs/ARCHITECTURE.md`: "Files a game leaves".

**Tried on 2026-12-27** with throwaway scripts on the owner's saved games.

- Of 1,022 games with a replay, 1,002 have a `gamelog.txt`. None of those logs misses a turn, and the last turn in it is always `turns` of the summary. The other 20 are void or have no summary.
- 52 replays miss at least one `Turn:` line. Counting only the lines that are there gives a wrong number in 21 games. The rule of section 4 was right in all 1,002.
- None of 977 seat transcripts misses a turn, so the Terminal needs no rule for gaps.
- **No saved game has an extra turn.** That case rests on tests with made up logs, and on Forge writing the same line for an extra turn, which was not tried.
- Reading the logs of 200 games, as `/games` would, took 0.05 seconds.

## 7. Open questions

1. **Should "Full game log" change too?** It is Forge's own log, but it is on the page and people read it. Suggestion: yes, only its turn lines. The file `gamelog.txt` stays as Forge wrote it.
2. **May the page work out a turn that the recorder lost?** The other way is to leave the number out, in 52 of 1,022 saved games. Suggestion: yes, with the rule of section 4, which was right in every saved game that could be checked.
3. **How should a result read?** "Ben wins on Ben's turn 5" repeats the name, but it is clear when a player dies on their own turn: "Ben wins on Ada's turn 4". Suggestion: keep this one form everywhere.
4. **Should the backlog and the picture in the README change as well?** Built specs are records and stay. Suggestion: yes. The backlog's games are looked up on the page, where the old numbers would no longer be found.
5. **Test the model's wording before it goes into games?** Suggestion: yes, as a backlog item for now. Test it for harm on saved decisions, and put it into games together with the next wording that passes, so the baseline is played again only once.
