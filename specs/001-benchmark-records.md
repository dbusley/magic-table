---
id: "001-benchmark-records"
title: "Save benchmark results"
version: 3
status: implemented
depends_on:
  - "000-baseline"
produces:
  - "bench.py"
  - "tests/test_bench.py"
touches:
  - "play.py"
  - "Makefile"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/000-baseline.md"
---

# Spec 001: Save benchmark results

## 1. Purpose

`--compare` plays each round plain and with help, prints the totals and forgets them. `INTENT.md` asks for saved evidence behind every claim that the pilots improved. This spec writes each run to a small file that can be committed and compared later, so it comes before any spec that tries to make the pilots better.

## 2. Non-goals

- Charts, a web page, or a database.
- New statistics. Keep the interval `play.py` already prints.
- Resuming an interrupted run.
- Saving games or replays. They stay in `games/`, which is not committed.
- Comparing vote counts.

## 3. Interfaces

New option: `play.py ... --save`. It works with and without `--compare`. Without a local model in a seat it exits before any game with `--save needs a local model in one of the seats.`

`bench.py`:

    def interval(won: int, played: int) -> tuple[float, float]:
        """The 95% Wilson interval for a win rate. (0.0, 1.0) when nothing was played."""

    def record(args, pilots: list[str], commit: str, dirty: bool, finished: bool, arms: list[dict]) -> dict:
        """The run as plain data, in the format below."""

    def save(rec: dict, folder: str) -> str:
        """Write one new file and return its path. Never overwrites."""

    def load(folder: str) -> list[dict]:
        """Every readable record, oldest first. Skips files it cannot read, with a warning."""

`pilots` is Ada's then Ben's: `local:` and the model's real name, or `ai`, or `me`. `record` takes `decks`, `context` and `max_tokens` from `args`, and sets `date` itself. Each item of `arms` is complete, as in the format below.

`play.py` saves to `benchmarks/` under `play.H`, and reads git in `play.H`.

File `benchmarks/YYYYMMDD-HHMMSS-MODEL.json`:

    {"schema": 1, "date": "2026-12-24T22:40:00Z", "commit": "9ff65ba", "dirty": false,
     "decks": ["red", "red"], "pilots": ["local:google/gemma-3-4b", "ai"], "context": null, "max_tokens": 3000,
     "finished": true,
     "arms": [{"name": "plain", "help": false, "votes": 1, "seat": "Ada", "ada": 3, "ben": 17, "draw": 0, "void": 0,
               "rate": 0.15, "low": 0.05, "high": 0.36,
               "decisions": 812, "calls": 640, "bad": 31, "fallback": 2, "helped": 0, "seconds": 1210}]}

`python3 bench.py` reads `benchmarks/` next to `bench.py` and prints one line per arm of every saved run. For the record above:

    2026-12-24 22:40  9ff65ba  red vs red  google/gemma-3-4b (Ada)  plain, votes 1: 3-17, 0 draws, 0 void, 15% (5% to 36%)

## 4. Behavior

The record

- `seat` is the seat whose results the arm reports: the local model's, or Ada if both are local. `rate`, `low` and `high` are that seat's. `ada` and `ben` are wins by seat.
- The line `play.py` prints stays Ada's rate, whatever `seat` says.
- `decisions`, `calls`, `bad`, `fallback`, `helped` and `seconds` add up that seat over every game in the arm that ended, void games included. `calls` is the seat's `asked`.
- Void games and draws are counted but left out of `rate`, `low` and `high`. With no other games, `rate` is 0 and the interval is 0 to 1.
- `name` is `plain` or `with help` with `--compare`, and empty without it. `help` is false for a plain arm.
- `date` is UTC.
- `context` is `args.context` if the model in `seat` runs on Ollama, and `null` otherwise, because `play.py` does not set it in LM Studio. `play.py` sets `args.context` to `None` before calling `record` when that applies.
- `commit` and `dirty` are read from git when the run starts. `dirty` counts changes to tracked files only. If `play.H` is not a git checkout, or git is missing, they are `""` and `false`.
- A record never holds file paths, host names, the server URL or user names. Decks are saved by file name without the folder or `.txt`.

The file

- It is written once, when the run ends, before the wait for Enter.
- `finished` is false if the run was stopped with Ctrl+C or because the model server stopped answering. The file is still written, even if no game ended.
- If the run ends any other way, such as closing the window or Java failing to start, nothing is written.
- `MODEL` is the name of the model in `seat`, without `local:`. Every character other than letters, digits, `.` and `-` becomes `-`. The time in the name is the record's `date`.
- If the name is taken, `save` adds `-2`, then `-3`, and so on. It creates the folder if needed.
- `load` sorts by `date`. A readable record is a JSON object with `schema` 1 and a list of `arms`. Warnings name the file and go to stderr.

The printed line

- A `+` follows the commit when `dirty` is true. An empty commit shows as `no-git`.
- The score is the wins of `seat`, then the other seat's.
- The arm is `plain` or `with help`, from `help`.
- An unfinished run ends its lines with `, unfinished`.
- With nothing saved, it prints `No saved runs.`

Comparing

- With `--compare`, both arms use the same number of votes, the value of `--votes` (default 1), so help is the only difference. The help text of `play.py`, `README.md`, `docs/ARCHITECTURE.md` and `specs/000-baseline.md` say so.
- `play.py` uses `bench.interval` for what it prints, so the two cannot disagree.
- `Makefile` adds `bench.py` to `SOURCES`.

Using the results

- Benchmark files are committed to the repository.
- Only records with `dirty` false and `finished` true are quoted.
- 20 games per arm is a quick look. Claiming an improvement takes at least 100 per arm. `README.md` says both.

## 5. Acceptance criteria

- **AC-1** `interval` gives 0% to 30% for 0 of 9 and 2% to 44% for 1 of 9, rounded, and (0, 1) for 0 of 0.
  Check: tests/test_bench.py::Interval.test_known_values
- **AC-2** Void games and draws do not change the rate.
  Check: tests/test_bench.py::Record.test_void_and_draws_left_out
- **AC-3** A saved record loads back the same, and a second save in the same second makes a second file ending `-2`.
  Check: tests/test_bench.py::Files.test_round_trip_and_no_overwrite
- **AC-4** A model named `../../x y/z` cannot write outside the folder.
  Check: tests/test_bench.py::Files.test_names_are_safe
- **AC-5** A record holds no folder path and no server URL, even when both were given.
  Check: tests/test_bench.py::Record.test_nothing_private
- **AC-6** A broken file is skipped with a warning and the others still load.
  Check: tests/test_bench.py::Files.test_bad_file_skipped
- **AC-7** A run stopped with Ctrl+C writes a record marked unfinished.
  Check: tests/test_bench.py::Run.test_ctrl_c_writes_unfinished
- **AC-8** For Ada 1 and Ben 8, `play.py` prints the same text as before: `Ada won 11%. With 9 games, the true rate could be anywhere from 2% to 44%.` after the same leading spaces.
  Check: tests/test_bench.py::Interval.test_play_uses_it
- **AC-9** `--compare` plays both arms with the same number of votes, with and without `--votes`.
  Check: tests/test_bench.py::Compare.test_same_votes_in_both_arms
- **AC-10** A lost model server gives `finished` false, and a completed run gives true.
  Check: tests/test_bench.py::Run.test_finished_flag
- **AC-11** `--save` writes one file, with and without `--compare`. Without a local model it exits before any game.
  Check: tests/test_bench.py::Run.test_save_option
- **AC-12** With the model as Ben, `seat`, the rate, the interval and the counts, `helped` included, are Ben's, and the printed line is still Ada's. With two local models they are Ada's.
  Check: tests/test_bench.py::Run.test_which_seat
- **AC-13** `context` is `null` for LM Studio and the number asked for with Ollama.
  Check: tests/test_bench.py::Run.test_context
- **AC-14** An untracked file leaves `dirty` false, a changed tracked file makes it true, and without git `commit` is empty.
  Check: tests/test_bench.py::Run.test_commit_and_dirty
- **AC-15** `python3 bench.py` prints the line shown in Interfaces.
  Check: tests/test_bench.py::Report.test_line

## 6. Context files

- `play.py`: `main` and `report`, where runs are counted and printed, and `Model.ollama`.
- `tests/test_play.py` and `tests/test_safety.py`: the style to follow, and how to stand in for parts.

## 7. Open questions

None
