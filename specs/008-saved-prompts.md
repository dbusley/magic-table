---
id: "008-saved-prompts"
title: "Replay saved games and compare every prompt"
version: 1
status: implemented
depends_on:
  - "000-baseline"
produces:
  - "tools/prompts.py"
  - "tests/test_prompts.py"
  - "tests/prompts/README.md"
  - "tests/prompts/system.txt"
  - "tests/prompts/red-short.txt"
  - "tests/prompts/red-mirror.txt"
  - "tests/prompts/red-blocks.txt"
  - "tests/prompts/red-lantern.txt"
  - "tests/prompts/red-long.txt"
  - "tests/prompts/blackmail.txt"
  - "tests/prompts/made-by-hand.txt"
touches:
  - "play.py"
  - "Makefile"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
---

# Spec 008: Replay saved games and compare every prompt

## 1. Purpose

Nothing shows what a change to `play.py` does to the prompts. This spec replays saved games through the pilot and compares every menu and prompt with a committed file. It is useful at once, because spec 006 changes the prompts and the diff will show exactly how. It is also the first step of the move to Java (`docs/java-move.md`): the Java pilot has to write the same files.

It fixes one thing on the way. `Seat.names_in_play` sorts a set by length only, so cards with equally long names change places each time Python starts. One saved game, replayed in two Python processes, gave different prompts at 47 of its 52 decisions. The lines were the same and only their order changed.

## 2. Non-goals

- Any Java.
- Any change to the words of a prompt, a menu, the help or the table protocol.
- Judging whether a choice was good.
- Testing what a model answers, votes, retries, or the message sent after a bad reply. `tests/test_play.py` covers reading replies.
- Copying games by itself. A person picks which games become tests.
- Transcripts from Ben's seat. Every saved game with a model has it in Ada's.

## 3. Interfaces

**In `play.py`**, one line of `Seat.names_in_play` changes. Longest name first, then by the name itself:

    for n in sorted(known, key=lambda n: (-len(n), n)):

**`tools/prompts.py`**

    def replay(text: str, coach: bool) -> str:
        """The expected file for one transcript of Ada's seat. ValueError if the transcript cannot answer something the pilot asks."""

    def expected(folder: str) -> dict[str, str]:
        """File name to text, for system.txt and every transcript in the folder."""

    python3 tools/prompts.py            compare, print a diff for each file that differs, exit 1 if any does
    python3 tools/prompts.py --write    write the expected files again

**Files in `tests/prompts/`**

| File | What it is |
| --- | --- |
| `NAME.txt` | A transcript: `seat1.txt` of one game, copied without changes. Every `.txt` file is one, except `system.txt` and names that end in `.plain.txt` or `.help.txt`. |
| `NAME.plain.txt` | What the pilot makes of it with `coach=False` |
| `NAME.help.txt` | The same with `coach=True`. Only if the transcript has a line `  > facts`. |
| `system.txt` | `play.SYSTEM` and a line break |
| `README.md` | The replay rules in section 4, for whoever writes the Java version |

**Transcripts to copy**

| Name | From `games/` | Why |
| --- | --- | --- |
| `red-short` | `20261224-153409-5-56580` | Mulligan and a card put back. Played plain. |
| `red-mirror` | `20261224-154012-8-59428` | Holds fixture A of spec 005 |
| `red-blocks` | `20261224-155531-17-50551` | Four blocks |
| `red-lantern` | `20261224-171730-3-59993` | Unknown cards, looked up during the game |
| `red-long` | `20261224-175653-16-63573` | The longest game, with the longest prompts and a sacrifice |
| `blackmail` | `20261224-161526-1-54187` | Reveals part of the opponent's hand. Played with a stand-in and no facts. |

**`made-by-hand.txt`** covers what no saved game has, because the model has only ever played red. It uses the invented cards from `tests/test_play.py` and the exact line formats of `ClaudeController`. It has `facts`, and it contains:

- a creature spell with Cavern of Souls in play, with the `mana` answer and `tap id9 for ...` before the spell
- `? X for Test Blast  [choose 1]` with options 0 to 10
- `? NAME a card for ...`, with no options
- `? Cavern of Souls: choose Creature  [choose 1]` with more than 45 options, so the table prints `(N options; type the name)`
- `? MODE for ...`, and one yes or no question other than `KEEP?`
- a block marked `(needs 2 blockers)`
- `HELPFUL`, `HARMFUL` with `BURN`, `LETHAL` and `WINCAST`
- a move the engine refuses, with a line that starts with `!!`

**An expected file** holds one part per decision:

    === 12
    menu:
    1. play Mountain => play Mountain  id38
    asked: no, 1
    chosen: 1

    === 13
    menu:
    1. cast Hired Claw {{R}} => cast Hired Claw {{R}}  id17
    2. end the turn => turn
    asked: yes
    chosen: 2
    prompt:
    Your deck: 4 Burst Lightning, ...

    === end
    decisions: 13
    helped: 5

`asked: no` gives the answer of `automatic`, numbered from 1, or `none` for an empty answer. There is a prompt only after `asked: yes`. `chosen` is what the game did: numbers from 1 separated by spaces, or `none`. If a choice is not on the menu, it is `not on the menu: COMMAND`. Files are UTF-8, end lines with `\n`, and end with one line break.

## 4. Behavior

**Replay rules.**

1. A line that starts with `  > ` is a command, unless it ends in ` (only choice)`. The text up to the next command is what the table answered. The text before the first command is the first question.
2. `deck`, `facts`, `mana`, `view` and `card NAME` are lookups. Everything else is a move. `tap idN for C` belongs to the move right after it, and the pilot gets both answers joined.
3. `card NAME` is answered from anywhere in the file, and a transcript may have such a block added at its end. `facts`, `mana` and `view` are answered only from the decision they were asked in. An empty answer is an answer.
4. The replay runs the real `Seat.play` for a seat called Ada. Only `send` and `decide` are replaced. `send` answers from the transcript. `decide` writes down the menu, the answer of `automatic` and the prompt, then returns what the game did.
5. Before decision 1 the plan is empty. After decision N it is `plan N`, because the real plan is not in a transcript.
6. If the game's choice is no longer on the menu, the replay writes that down and still follows the game. So a new guardrail changes the file and does not break the replay.

**When something is missing.** If the pilot asks for something the transcript does not hold, `replay` raises `ValueError` with the decision and the lookup, for example `decision 12 needs "card Nova Hellkite", which is not in the transcript`. `tools/prompts.py` puts the file name in front, prints it and exits with 1. With `--write` it then writes nothing.

**When a prompt changes on purpose.** Run `--write` and commit the new files with the change. Only do that for a change whose approved spec changes prompts, menus or help. Show the owner the diff. In any other change a difference is a bug, and writing the files again would weaken a test (rule 7 of `AGENT_PROTOCOL.md`).

**Nothing private is committed.** A transcript holds what one seat was shown: no keys, no paths, and the opponent's cards only where the game revealed them. A test checks for paths, web addresses and keys. The card text is of the same kind as in `runtime.zip`. `CLAUDE.md` still says never to commit `games/`, and now names `tests/prompts/` as the one place for a copied transcript.

**Old results stay comparable.** The order of equally long names was random before and is fixed now. No word changes.

**Size.** A trial replay of the six saved games gave about 1.3 MB of prompts, which git compresses to well under 100 KB, and took under a second.

## 5. Acceptance criteria

Tests go in `tests/test_prompts.py`, in a class `Prompts`.

- **AC-1** Every expected file equals what `expected` returns, and there are no extra or missing files.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-2** Two Python processes with `PYTHONHASHSEED` 1 and 2 give the same text for every transcript.
  Check: tests/test_prompts.py::Prompts.test_same_text_in_every_process
- **AC-3** `names_in_play` gives the longest name first, and equally long names in alphabetical order.
  Check: tests/test_prompts.py::Prompts.test_order_of_names
- **AC-4** Together the transcripts contain every kind of question and mark in the list under `made-by-hand.txt`, and also `KEEP?`, `BOTTOM`, `DISCARD`, `SACRIFICE`, `ATTACK`, `BLOCKS`, `TARGET`, `STACK:` and `REVEALED`.
  Check: tests/test_prompts.py::Prompts.test_every_kind_of_question
- **AC-5** A lookup that is not in the transcript raises `ValueError` with the decision and the lookup. With `--write`, nothing is written.
  Check: tests/test_prompts.py::Prompts.test_missing_lookup
- **AC-6** A choice that is no longer on the menu is written as `not on the menu: COMMAND`, and the replay goes on to the end.
  Check: tests/test_prompts.py::Prompts.test_choice_no_longer_offered
- **AC-7** A move sent with a `tap` gets both answers, so an event printed between the two is in the next prompt.
  Check: tests/test_prompts.py::Prompts.test_tap_and_move
- **AC-8** No file in `tests/prompts/` holds a home folder path, a web address or a 16-digit key.
  Check: tests/test_prompts.py::Prompts.test_nothing_private
- **AC-9** On a changed copy of the folder, the command prints a diff and exits with 1. After `--write` it prints nothing and exits with 0.
  Check: tests/test_prompts.py::Prompts.test_command
- **AC-10** The made-by-hand transcript looks like what the table prints.
  Check: manual: for each kind of line in `made-by-hand.txt`, find the `println` or `ask` in `ClaudeController.java` that prints it, and list the pairs for the owner.

## 6. Context files

- `play.py`: `Seat`, above all `send`, `parse`, `names_in_play`, `prompt`, `cavern` and `play`.
- `ClaudeController.java`: `Seat.take` and `Seat.print` write the transcript. `ask`, `state`, `facts`, `askTargets`, `chooseSpellAbilityToPlay` and `chooseCardName` print the lines.
- `tests/test_play.py`: the invented cards, and `Cavern.MANA`.
- `docs/java-move.md`: what the files are for later.

Build it from `main` with spec 005 in it, so that the first saved files show the new prompts. The diff for spec 006 then shows what it changed. Do not build it in a folder where games are running.

## 7. Open questions

None
