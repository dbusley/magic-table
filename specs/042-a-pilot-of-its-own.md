---
id: "042-a-pilot-of-its-own"
title: "A model's pilot as a program of its own"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "011-lost-connection"
produces:
  - "pilot.py"
  - "tests/test_pilot.py"
touches:
  - "play.py"
  - "Makefile"
  - "tests/test_play.py"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
---

# Spec 042: A model's pilot as a program of its own

## 1. Purpose

This is the Python half of step P in `docs/java-move.md`. A small program, `pilot.py`, plays one seat of a table that another program started, lists the local models, and loads one. The Java app needs all three, because it never talks to a model itself (ADR 0007). It serves principle 6 of `INTENT.md`, and "you can follow what is happening and why".

### How step P is split

Step P is about 320 lines of code in eight files. The limit is about 300 lines and five files. So it is two specs, built in this order, and one rule for step O.

| Part | What it does | Size |
| --- | --- | --- |
| **042**, this spec | `pilot.py`: play a seat, list the models, load one | about 80 lines, 3 files |
| **043** | The app's menu offers the models for either seat or both. Their games are shown live, with reasons, and saved. | about 240 lines, 5 files |
| With step O | A person against a model. Spec 043 builds and tests the rule that keeps the reasons hidden until the end. Whichever of step O and 043 is built second puts the two together. | a few lines |

Step O has no spec yet, so the last row cannot be written as one now. Section 4 of spec 043 says what it has to keep.

## 2. Non-goals

- Any change to prompts, help, guardrails, menus, votes, or how `Seat` plays.
- Using `pilot.py` in `play.py` or `app.py`. They keep running their seats in threads.
- Reading the `SeatView`. That is step R.
- Any change in Java, in the app or in the page.
- A person's seat, and Claude agents. `seat.py` stays as it is.
- New libraries.

## 3. Interfaces

### `pilot.py`

    python3 pilot.py models
    python3 pilot.py load
    python3 pilot.py seat

Everything it is told comes on stdin and everything it says goes to stdout: one JSON object on each line, in UTF-8. No key, model or address is on the command line. With any other argument, or none, it prints how to use it on stderr and ends with exit code 2.

**`models`** answers each line with one line, until stdin closes. `url` is a model server, or null for LM Studio and Ollama on this computer.

    in:   {"url": null}
    out:  {"models": ["google/gemma-3-4b", "qwen3:8b"]}

The list is that of `Model.available`.

**`load`** reads one line, answers with one, and ends.

    in:   {"url": null, "model": "google/gemma-3-4b"}
    out:  {"model": "google/gemma-3-4b", "url": "http://127.0.0.1:1234"}
    or:   {"problem": "No local model found. ..."}

It makes a `Model` and calls `warm`, as `app.py` does before a set. `model` and `url` are those that were found.

**`seat`** reads one line and plays until the game is over.

    in:   {"port": 50123, "key": "0f3a...", "name": "Ada", "url": "http://127.0.0.1:1234",
           "model": "google/gemma-3-4b", "votes": 5, "help": true}
    out:  {"say": {"q": "", "pick": "cast Hired Claw {R}", "why": "3 of 5 votes: early pressure"}}
          ...
    last: {"end": {"problem": "", "seat": {...}, "log": ["T1 Ada: ...", "..."]}}

- `say` is what `Seat` passes to `Recorder.say` today, at the moment it does, without `who`.
- `end` is always the last line. `seat` has the fields that `one_game` writes for a seat in `summary.json`, in the same order: `decisions`, `asked`, `bad`, `fallback`, `helped`, `model`, `seconds`. `log` has the lines of `decisions-NAME.txt`.
- `problem` is empty, or why this pilot cannot go on.

The context size is 16,384 and the longest reply 3,000 tokens, as in `app.py`. Both are constants in `pilot.py`, so the program that starts it does not need to know them.

### `play.py`

`Model` keeps its signature. Only which model it picks changes, see "The model that was chosen".

## 4. Behavior

### Ending a pilot

**Stdin stays open as long as the pilot is wanted.** When it closes, `seat` prints `end` with what it has so far and ends within a second, also in the middle of a call to the model. That covers Stop, a time limit, and a starter that is gone, also after `kill -9`, because the system then closes the pipe. It is the same idea as `Engine$Guard` in spec 031.

So the game is played in a thread. The main thread waits for it or for stdin, prints `end` and leaves with `os._exit`, without waiting for a call that is still open. After `end` nothing more is printed.

`models` ends when stdin closes. `load` does not watch stdin, because the program that starts it can end it.

`pilot.py` ignores `SIGINT` and `SIGHUP`. Ctrl+C and a closed window reach every program in the terminal, and the pilot would otherwise be gone before it could hand over its log. The one that started it closes stdin.

### Stdout is for JSON only

`play.py` prints notes, such as `... is running, but has no model matching ...`. `pilot.py` sends all that to stderr. Text from a model may hold half of an emoji, which UTF-8 cannot write. It becomes `?`, so that a line can always be written and read.

### When things go wrong

| What happens | `problem` |
| --- | --- |
| The game is over, or stdin closed | empty |
| The model server stops answering | `the model server stopped answering (...)`, the text of `Lost` |
| No server has the model when the seat begins | `the model server stopped answering (no local model found)` |
| The table is gone | `lost the table (...)` |
| Anything else in `Seat.play`, such as `stuck: ...` | the text of the exception |

These are the texts `one_game` puts behind the seat's name. When a game is over, the table may close while a pilot is still asking. That `lost the table` does not count, but the pilot cannot know it. The one that started it looks at `result.txt` first, as `one_game` does.

The first line of `seat` or `load` is empty or not JSON: exit code 2, and nothing on stdout.

### The model that was chosen

`Model` takes the first model whose name contains the text it was given. With `tiny-it` and `tiny` on the server, choosing `tiny` in the menu plays `tiny-it` today. This was reproduced on 2026-12-27 with a stand-in server.

From this spec on, a model with exactly that name comes first, on whichever of the two servers it is. Only if there is none does the old search count. So `--ada local:gemma` works as before. This also corrects `play.py`, `app.py` and the tools that make a `Model`.

### Keys

The pilot gets the key of its own seat and nothing else: not the referee's key and not the other seat's. With two models, each is a process of its own.

### Other files

- `Makefile`: `pilot.py` joins `SOURCES`.
- `docs/ARCHITECTURE.md`: a row for `pilot.py`, and under "Trust boundaries" that a pilot's process knows one key.
- `docs/java-move.md`: row P names specs 042 and 043 and what waits for step O.
- `specs/README.md`: backlog item 16 names this spec.

## 5. Acceptance criteria

The tests use a stand-in for the table and one for the model server, each on a free port. None of them asks a real model server.

- **AC-1** `seat` plays a short game from prepared printouts to its end. What the table was sent, the `say` lines, `seat` and `log` equal those of a `Seat` that runs in the test on the same printouts and replies. It is done with 1 vote and with 5, with help and without.
  Check: tests/test_pilot.py::SeatTest.test_plays_like_a_seat_in_a_thread
- **AC-2** When stdin closes while the model server holds back its reply, `end` comes within a second as the last line, with the decisions made so far and an empty `problem`, and the process ends with exit code 0.
  Check: tests/test_pilot.py::SeatTest.test_ends_when_stdin_closes
- **AC-3** After `kill -9` of the program that started it, the pilot is gone within 2 seconds.
  Check: tests/test_pilot.py::SeatTest.test_does_not_outlive_its_starter
- **AC-4** `SIGINT` and `SIGHUP` during a game change nothing. `end` still comes when stdin closes.
  Check: tests/test_pilot.py::SeatTest.test_ignores_signals_of_the_terminal
- **AC-5** Each row of "When things go wrong" gives its `problem`, with the log so far.
  Check: tests/test_pilot.py::SeatTest.test_when_things_go_wrong
- **AC-6** Every line on stdout is a JSON object in UTF-8, also when `play.py` prints a note and when a reply holds half an emoji, a line break or a control character.
  Check: tests/test_pilot.py::Lines.test_stdout_is_json_only
- **AC-7** `models` answers three lines with three lists in one process, an empty one when no server answers, and ends when stdin closes.
  Check: tests/test_pilot.py::Lines.test_models
- **AC-8** `load` gives the name and the address that were found, calls `warm` once, and gives the problem when there is no such model.
  Check: tests/test_pilot.py::Lines.test_load
- **AC-9** The seat's key is not on the command line, in the environment or on stderr, and is never printed on stdout.
  Check: tests/test_pilot.py::SeatTest.test_key_stays_secret
- **AC-10** With `tiny-it` listed before `tiny`, on one server or on two, `tiny` gives `tiny`. A part of a name still finds the first model that contains it, and no name still gives the first model.
  Check: tests/test_play.py::ChosenModel.test_exact_name_first
- **AC-11** No committed prompt changes.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts

## 6. Context files

- `play.py`: `Model`, `Seat.play`, `Lost`, and `run` inside `one_game`. This is what has to match.
- `app.py`: `Launcher.work`, for `warm` and the two sizes.
- `viewer.py`: `Recorder.say`.
- `tests/test_play.py`: the printouts and `Fake`. `tests/test_measure.py`: `Server`, a stand-in for a model server.
- `specs/043-models-in-the-java-app.md`: the program that starts the pilots.

**Tried on 2026-12-27** with throwaway code, on macOS with Python 3.14 and the real engine. A stand-in server picked moves at random, and no real model was asked. That proves the plumbing, not the play.

- One pilot against Forge's AI, and two pilots against each other, played whole games to a winner.
- With a server that takes a second for each reply, closing stdin brought `end` within 0.01 seconds, and the process was gone.
- A Java program started a process and two pilots, and was ended with `kill -9`. All three were gone when looked at a second later.
- A server that went away gave `the model server stopped answering`, after the 25 seconds of waiting that `Model.ask` has today.
- One `models` process answered three requests in 0.4 seconds in all, its start included.
- The trial had 59 lines without blank lines and comments. It did not handle signals or wrong input.

## 7. Open questions

1. **Should the exact name of a model come first, for every program?** Today the menu can play another model than the one that was picked. The fix is about five lines in `play.py`, and it changes which model plays only when one name is part of another. The other way is to leave it, and to show the name that was really used. Suggestion: fix it here.
