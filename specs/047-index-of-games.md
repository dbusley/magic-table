---
id: "047-index-of-games"
title: "An index of the saved games in SQLite"
version: 1
status: draft
depends_on:
  - "029-same-deals"
produces:
  - "tools/games_db.py"
  - "tests/test_games_db.py"
touches:
  - "Makefile"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 047: An index of the saved games in SQLite

## 1. Purpose

There are over 1,000 saved games, and every question about them starts with a new script that reads all the folders. This spec is backlog item 40: one script reads `games/` into one SQLite file, with a row for each game and a row for each turn. Its first use is spec 048, win probability. It serves "every claim comes with saved games to back it up" in `INTENT.md`. Principle 6 rules out a database server, and ADR 0007 allows a local index that can be rebuilt from the files.

## 2. Non-goals

- Anything that lives only in the database. It can be deleted at any time.
- Using it in a game, in the viewer, in the app or in `bench.py`. They read the files as today.
- Writing to `games/`, or changing what a game saves.
- Updating the index row by row, or keeping it up to date by itself.
- Postgres. The columns only keep it possible.
- The order of the libraries, every picture of a turn, and the moves. Item 41 needs the first one later.

## 3. Interfaces

**The command**

    python3 tools/games_db.py [--games FOLDER] [--db FILE]

`FOLDER` is `games/` by default and `FILE` is `build/games.sqlite`. `/build/` is already in `.gitignore`. It prints:

    1020 games and 17209 turns in build/games.sqlite.
    Left out 6 folders: 6 without summary.json or replay.json.gz, 0 that cannot be read.

If some cannot be read, one line for each follows: `Cannot read NAME: REASON`. It exits with 0 when it wrote the file, and with 1 when `FOLDER` does not exist or the file cannot be written. The numbers above are an example.

**`tools/games_db.py`.** It is the only file that imports `sqlite3` or holds SQL.

    DB: str                                          # the path of build/games.sqlite

    def build(games: str, db: str) -> dict           # {'games': int, 'turns': int, 'missing': int, 'unreadable': [(name, reason), ...]}
    def read(db: str) -> tuple[list[dict], list[dict]]   # every row of games and of turns, by column name

`read` returns games by `id` and turns by `game`, then `turn`. It turns the JSON columns into lists. It raises `FileNotFoundError` if there is no file, and never makes one.

**Table `games`.** The key is `id`. Ada is `a` and Ben is `b` in every column name.

| Column | Type | From |
| --- | --- | --- |
| `id` | TEXT | The name of the folder |
| `label` | TEXT | `label` of the summary |
| `round` | INTEGER | `game` of the summary |
| `deck_a`, `deck_b` | TEXT | `decks` of the replay |
| `pilot_a`, `pilot_b` | TEXT | `pilots` of the replay |
| `help_a`, `help_b` | INTEGER | 1 with help, 0 plain, NULL for Forge's AI and for a person. See section 4. |
| `seed` | BIGINT | The first line of `result.txt`. NULL without one. |
| `starter` | TEXT | Who has turn 1 in `gamelog.txt`: `Ada`, `Ben` or NULL |
| `winner` | TEXT | `winner` of the summary: `Ada`, `Ben`, `draw` or `void` |
| `turns` | INTEGER | `turns` of the summary, which is Forge's number of the last turn |
| `detail` | TEXT | `detail` of the summary |

**Table `turns`.** The key is `game` and `turn`, and `game` refers to `games.id`. Each column with `_a` has a twin with `_b`.

| Column | Type | What it holds |
| --- | --- | --- |
| `game` | TEXT | The game |
| `turn` | INTEGER | Forge's number, which counts the turns of both players |
| `phase` | TEXT | The phase of the picture that was used |
| `active` | TEXT | Whose turn it is |
| `life_a` | INTEGER | Life |
| `library_a`, `hand_a`, `graveyard_a`, `exile_a` | INTEGER | How many cards are there |
| `lands_a`, `creatures_a`, `walkers_a` | INTEGER | How many are on the battlefield: cards with `l`, with `pt` and with `lo` in the replay. A card can count twice. |
| `power_a` | INTEGER | The power of those creatures added up. A negative power counts as 0. |
| `board_a` | TEXT | The names of the cards on the battlefield, sorted, as a JSON list |
| `hand_cards_a` | TEXT | The names of the cards in hand, sorted, as a JSON list. **Hidden from the other player.** |

## 4. Behavior

**Which folders.** Every folder directly in `FOLDER` that has a `summary.json` and a `replay.json.gz`. One without either is counted as missing. Other files in `games/`, such as `formats-012.txt`, are not counted. A void game is in the index with `winner` `void`, and so is a game that a person played.

**Which turn.** A turn gets a row if the replay has a picture of it. Turn 0, the opening hands, gets none. The recorder looks five times a second, so it misses some of the fast turns of Forge's AI. A missed turn has no row, and nothing is filled in.

**Which picture.** The first one of the turn that is not in `UNTAP`, `UPKEEP` or `DRAW`. So the active player has drawn, and has usually not played anything yet. If the turn has no such picture, the last one counts. `phase` says which it was, because a picture can also be from combat or later. A picture taken after the game ended is kept too: a life total of 0 or less shows it.

**Help.** A label that ends in `, plain` or `, with help` decides. Otherwise the transcript does: with help, it has a line that is exactly `  > facts`. `seat1.txt` is Ada's and `seat2.txt` is Ben's. Without a transcript the value is NULL.

**Always from the beginning.** Every run reads all the games and writes a new file next to the old one, with `.part` after its name. Only a finished file takes the place of the old one. If the run fails or is stopped, the old file is still there and whole. The folder of the file is made if it does not exist.

**A game that cannot be read** is left out whole, with no row in either table, and is named with its reason. That is a file that is not JSON, is cut off, or lacks a value that section 3 needs. A missing `result.txt` or `gamelog.txt` is no such fault. One bad game never stops the run.

**While games are played.** A running game has no replay yet, so it is counted as missing. The next run has it.

**Same files, same rows.** Two runs on the same games give the same rows. Nothing in the index depends on the time or the computer, and it holds no paths.

## 5. Acceptance criteria

- **AC-1** A made up game with two turns gives one row in `games` and two in `turns`, with every column as in section 3. The two sides are not mixed up when Ben is first in the picture.
  Check: tests/test_games_db.py::Build.test_every_column
- **AC-2** The picture of a turn is chosen as in section 4: after the draw, the last one if there is nothing later, none for turn 0, and no row for a missed turn.
  Check: tests/test_games_db.py::Build.test_which_picture
- **AC-3** Help comes from the label, then from the transcript, and is NULL for Forge's AI, for a person and without a transcript.
  Check: tests/test_games_db.py::Build.test_help
- **AC-4** Void games are in. A folder without a replay is counted. A replay that is cut off, a summary that is not JSON and one without a winner are named, leave no row, and the other games are in.
  Check: tests/test_games_db.py::Build.test_games_that_cannot_be_used
- **AC-5** A missing `result.txt` gives no seed, and a missing `gamelog.txt` no starter. A seed of 9223372036854775807 comes back unchanged.
  Check: tests/test_games_db.py::Build.test_seed_and_starter
- **AC-6** If writing fails halfway, the old file is unchanged. A second run gives the same rows, and a deleted game is gone.
  Check: tests/test_games_db.py::Build.test_rebuilt_whole
- **AC-7** `read` gives the rows in order with lists for the JSON columns. Without a file it raises `FileNotFoundError` and makes none.
  Check: tests/test_games_db.py::Read.test_read
- **AC-8** The command prints the lines of section 3 and exits with 0, and with 1 for a folder that does not exist.
  Check: tests/test_games_db.py::Command.test_output
- **AC-9** No other Python file that git tracks outside `tests/` imports `sqlite3`.
  Check: tests/test_games_db.py::Command.test_only_place_with_sql
- **AC-10** The real games go in.
  Check: manual: run `python3 tools/games_db.py`. The number of games is the number of folders with a summary and a replay, and winners by label match a count from the summaries. For every game with ` plain` or ` with help` in its label, the transcript gives the same help. `git status` shows nothing new.

## 6. Context files

- `viewer.py`: `Recorder`, which writes the replay, and `Duel.java`: `js` and `spectate`, for what the letters in a picture mean.
- `play.py`: the end of `one_game`, which writes the summary. The Java app writes the same files (`Table.java`).
- `tools/blunders.py`: `_helped`, which reads the help from the transcript the same way.
- `docs/ARCHITECTURE.md`: "Files a game leaves". Add the script and the database there.

**Tried on 2026-12-27** with throwaway scripts on the owner's games.

- 1,026 folders: 1,020 have both files, 4 have neither, and 2 have a replay and no summary. 1,002 games have a winner and 18 are void.
- Reading every replay took about 1 second.
- Of the 17,855 turns of the games with a winner, 842 (5%) have no picture. 565 games miss none, and the worst misses 11.
- The very first picture of a turn is already in the first main phase for 88% of the turns, and before it for 7%.
- The transcript agrees with the label in all 580 of the 998 usable games (spec 048) whose label says plain or with help. The other 418 have no such label. In 393 of them a model plays, and by their transcripts all 393 were played with help.

## 7. Open questions

1. **Where does the database go?** In `games/` it would be next to its source, but `make finish` refuses to delete a worktree that has files there. Suggestion: `build/games.sqlite`. It is ignored by git already. `./gradlew clean` deletes it, and one command brings it back.
2. **Which moment stands for a turn?** One row for each turn means choosing one picture. Suggestion: the first after the draw, as in section 4. It is the moment when the player starts to decide. The end of the turn would mix in what the player did.
3. **Are void games in the index?** Suggestion: yes, with `winner` `void`, so the index can also say how many were void. Whoever counts wins has to leave them out.
