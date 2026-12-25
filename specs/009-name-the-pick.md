---
id: "009-name-the-pick"
title: "Test answer formats on saved prompts"
version: 1
status: superseded
superseded_by: "012-clearer-questions"
depends_on:
  - "000-baseline"
  - "005-you-and-opponent"
  - "008-saved-prompts"
produces:
  - "tools/formats.py"
  - "tests/test_formats.py"
touches:
  - "Makefile"
  - "docs/ARCHITECTURE.md"
---

# Spec 009: Test answer formats on saved prompts

## 1. Purpose

Gemma 3 4B often gives a number that does not match its own reason. This spec adds a quick test that sends saved decisions to a local model in three answer formats, and a fourth as a control, and counts the mismatches, without playing a game. It serves the first half of `INTENT.md`: making small models play better, and measuring every step.

**It measures consistency, not good play.** A model can name a bad move and give the right number for it. No result of this test shows that a format wins more games.

What the logs of 2026-12-24 show (`games/20261224-1[5-9]*/decisions-Ada.txt`, plain and with help together, counted with a rough script):

| | Count |
| --- | --- |
| Reasons for an action that open by backing a card, where the pick is something else | 146 of 505 (29%) |
| Targets for the red deck's damage cards where the pick was the model's own side | 84 of 307 (27%) |
| Of those 84, the player itself, which is option 1 | 54 |

### Result

Gemma 3 4B, 5 samples, 760 answers, run on 2026-12-25.

| | `today` | `named` | `targets` | `words` |
| --- | --- | --- | --- | --- |
| Decisions | 45 | 45 | 45 | 17 |
| Unusable replies | 4 of 229 (2%) | 11 of 377 (3%) | 17 of 395 (4%) | 2 of 197 (1%) |
| No usable answer after three tries | 0 of 225 (0%) | 2 of 225 (1%) | 3 of 225 (1%) | 0 of 85 (0%) |
| Name and number differ, first usable reply | - | 74 of 223 (33%) | 85 of 222 (38%) | 57 of 85 (67%) |
| Name and number still differ at the end | - | 61 of 223 (27%) | 66 of 222 (30%) | 51 of 85 (60%) |
| Reason backs another card | 0 of 12 (0%) | 1 of 19 (5%) | 2 of 19 (11%) | - |
| Damage at its own side | 45 of 85 (53%) | 73 of 85 (86%) | 15 of 84 (18%) | 21 of 85 (25%) |
| Picked option 1 | 32 of 85 (38%) | 51 of 85 (60%) | 31 of 84 (37%) | 17 of 85 (20%) |
| Ended the turn with a castable creature | 12 of 100 (12%) | 4 of 98 (4%) | 3 of 98 (3%) | - |
| Seconds per decision | 3.0 | 4.1 | 4.2 | 4.3 |

- **Naming the pick made it worse**, so the idea is dropped. Most mismatches named the card she had already cast, not the target.
- **Spelling out the targets helped**, mostly through the words and less through the order.
- 10 of the 15 misses in `targets` were two Plasma Bolt decisions, `red-mirror 22` and `red-blocks 46`, 5 of 5 each.
- Some replies wanted to cast cards only the opponent has. The rules text is one list with no owners.

Spec 012 follows this up. When it is built, it replaces this spec.

## 2. Non-goals

- Any change to `play.py`, to a prompt in a real game, or to the files in `tests/prompts/`. The best format gets its own spec and a full benchmark.
- Judging whether a move was good, or naming a winner. The script prints counts and the owner decides.
- Voting, help and guardrails. The sample is plain only, because help takes the model's own side off the menu for damage. The full benchmark of the next spec covers help.
- Saving to `benchmarks/`. Those files are results of games.
- Running in `make verify`. The tests use a stand-in for the model.

## 3. Interfaces

**Command**

    python3 tools/formats.py [--model NAME] [--url URL] [--samples N] [--out FILE]

| Option | Meaning |
| --- | --- |
| `--model` | Part of the model's name, as after `local:` in `play.py`. Default: the loaded model. |
| `--url` | As in `play.py` |
| `--samples` | How often each decision is asked in each format. Default 5, at least 1. |
| `--out` | A new file for every reply, one JSON object on each line. Never overwrites. |

**`tools/formats.py`**

    FORMATS = ('today', 'named', 'targets', 'words')     # A, B, C and the control for C

    SAMPLE = {
        'red-short': (6, 8, 10, 13),
        'red-mirror': (3, 6, 8, 11, 14, 15, 17, 22, 25, 28, 35),
        'red-blocks': (6, 9, 10, 12, 17, 24, 27, 29, 34, 37, 46),
        'red-lantern': (3, 8, 10, 14, 18, 21, 23, 25, 31, 36, 43, 52),
        'red-long': (6, 13, 17, 21, 33, 44, 76),
    }

    class Case:
        """One saved decision, ready to be asked in each format."""
        name: str            # 'red-long 17'
        question: dict       # what Seat.parse returned
        menus: dict          # format -> list of (label, command), in the order shown. `words` only if damage.
        prompts: dict        # format -> the user message. `words` only if damage.
        creature: bool       # the menu offers `turn` and a creature to cast
        damage: bool         # damage, with both sides on the menu

    def cases(folder: str) -> list[Case]:
        """The sample, in the order of SAMPLE. ValueError if a decision is missing or was not asked."""

    def system(fmt: str) -> str:
        """The system message for a format."""

    def read_named(text: str) -> tuple[list[int], list[str], str] | None:
        """Numbers, moves and reason from a reply in any format but today. None if there is no answer."""

    def agrees(case: Case, fmt: str, picks: list[int], moves: list[str]) -> bool:
        """Do the moves name the options with these numbers? Picks count from 0."""

    def strays(case: Case, fmt: str, picks: list[int], reason: str) -> bool | None:
        """True if the reason opens by backing a card on the menu and the pick is something else. None if it backs none."""

    def run(model, case: Case, fmt: str) -> dict:
        """Ask one decision once, with its second and third tries. Returns one line of the --out file."""

    def report(rows: list[dict]) -> str:
        """The table for the terminal."""

`model` is anything with `ask(messages, temp)`, such as `play.Model`.

**One line of the `--out` file**

    {"case": "red-long 17", "format": "named", "sample": 1, "replies": ["..."], "bad": 0,
     "differ": 1, "picks": [2], "command": ["#1"], "reason": "...", "strays": null,
     "own_side": false, "ended": null, "seconds": 2.1}

`picks` counts from 1, as shown. `picks` and `command` are `null` if there was no usable answer. `differ` is the number of usable replies whose name and number did not match, and is `null` for `today`. `strays`, `own_side` and `ended` are `null` where they do not apply. `main` adds `sample`, which starts at 1.

## 4. Behavior

**The decisions.** `cases` replays the transcripts without help, using `Replay` from `tools/prompts.py`, and keeps the decisions in `SAMPLE`. Numbers are those in the `.plain.txt` files. There are 45:

- 17 where damage can go to either side. These are all there are in the five red games.
- 20 with a creature to cast and the choice to end the turn
- 4 attacks and 4 blocks, where the answer can be a list or empty

`blackmail` was played by a stand-in and `made-by-hand` has invented cards, so neither is used.

**The plan line is left out.** The saved prompts have a placeholder there, such as `plan 12`, which would mean nothing to a model. The plan is empty for every decision and every format. Apart from that, `today` sends exactly the saved prompt.

**The formats.** The first three are asked for all 45 decisions, `words` only for the 17 damage decisions.

- **`today`** sends `play.SYSTEM` and reads the reply with `play.read_choice`.
- **`named`** sends the same user message. In the system message, everything from `Reply with only this JSON:` on becomes:

      Reply with only this JSON:
      {"reason": "under 30 words", "move": ["the text of your choice"], "choice": [number], "plan": "under 25 words, what you intend next"}
      "move" is a list with the text of each choice, copied from the menu. "choice" is a list of their numbers, in the same order. The menu starts at 1. Use [] for both only when the question allows choosing zero.

- **`targets`** is `named` with other words and another order for the 17 damage decisions. The other 28 are sent exactly as in `named`. The amount is the one the engine gives in its `BURN` line, so it is exact, also for a card with two amounts. The options become:

  | Target | Text |
  | --- | --- |
  | The opponent | `deal 2 damage to your opponent` |
  | Something the opponent controls | `deal 2 damage to the opponent's ` and the label |
  | The model's player | `deal 2 damage to yourself` |
  | Something the model controls | `deal 2 damage to your own ` and the label |

  They are listed in the order of this table. Within a row the order stays as it was. Commands move with their options.

- **`words`** is the control for `targets`: the same new text, in today's order. `targets` changes the words and the order at once, and most damage at its own side is option 1, so a model that always says 1 would look cured. The step from `named` to `words` shows what the words do, and the step from `words` to `targets` what the order does.

**Reading a named reply.** `read_choice` cannot read a move copied with its cost, such as `cast Hired Claw {{R}}`, because it stops at braces. So `read_named` drops `<think>` parts, tries to decode JSON at each `{`, and takes the last object that has a `choice` it can turn into numbers. A single number or a single text counts as a list of one. A missing or unusable `move` is an empty list. There is no other way to read a reply.

**When name and number agree.** Both are lists of the same length, and each move names the option whose number is in the same place. A move and a label are compared as sets of words: lower case, letters, digits and `'` only, without `id` numbers and without a menu number in front. A move names every option with exactly its words. If there is none, it names every option whose words contain all of its words, or whose words it contains. If a move names several options, any of them agrees. An empty move names nothing.

**Asking again.** As in `Seat.decide`, a decision gets at most three replies, at temperature 0.3. Each new try sends the first two messages, the last reply cut to 500 characters, and one line that says what was wrong:

- An unusable reply gets the message `Seat.decide` sends today.
- In every format but `today`, a usable reply that does not agree gets: `Your move and your number do not match. You wrote "MOVES", but your number stands for "LABELS". Reply again with only the JSON.` Several are joined with `; `, and an empty list is written as `nothing`. The labels are as the model saw them. The line does not say which of the two is right.

If the third reply still does not agree, the last usable numbers count, because a game has to go on. If no reply was usable, there is no answer.

**What is scored.**

| Line in the report | Counted over |
| --- | --- |
| Unusable replies | all replies |
| No usable answer after three tries | all answers |
| Name and number differ, first usable reply | answers in every format but `today`, which has no name and shows `-` |
| Name and number still differ at the end | the same |
| Reason backs another card | answers to an action whose reason opens by backing a card |
| Damage at its own side | answers to the 17 damage decisions |
| Picked option 1 | the same |
| Ended the turn with a castable creature | answers to the 20 creature decisions |
| Seconds per decision | all answers, new tries included |

All but the first three use the final answer. "Reason backs another card" is the only measure of a mismatch that `today`, `named` and `targets` share, so it is the one to compare `today` with. `words` has no actions, so it shows `-` there and for the creature decisions. Its other rows cover 17 decisions and not 45, so compare it with the others only on "Damage at its own side" and "Picked option 1".

A reason opens by backing a card if it starts with `playing`, `casting`, `activating`, `play`, `cast` or `activate` and the card's name, or with the name and then `is the`, `is a` or `is my`, up to one more word, and `best` or `better`. `the`, `a` or `an` may stand before the name. Upper and lower case are the same. The names are those on the menu after `play`, `cast` or `activate`. The part before a comma also counts, so `Tomik` is `Tomik, Izzet Sparkmage`. The pick is something else if no picked label has the name. This rule misses reasons put in other ways, equally for each format.

**Order.** For each sample, the script goes through one format after the other, and in each format through all its decisions: 17 for `words`, 45 for the others. The next sample starts with the next format. So a slow minute does not hit one format only, and the server cannot answer a decision faster because it has just read the same prompt.

**The report** starts with the model, the samples and the number of decisions in each format. Then comes one row for each line above and one column for each format, with counts and percentages such as `12 of 85 (14%)`. If nothing could be counted it shows `-`. It ends with:

    This measures whether answers are consistent, not whether the play is good.
    Several samples of one decision are not independent, so small differences mean nothing.
    named and targets differ only in the damage decisions. Any other gap between them is chance.
    words was asked only the damage decisions. Compare it only on the two damage rows.

**How long it takes.** With 5 samples, 45 decisions in 3 formats are 675 answers, and 17 decisions in `words` are 85 more: 760 in all. At the 2 seconds a call took in the benchmarks, that is about 25 minutes, plus new tries. While it runs it prints one line after each pass through a format.

**When things go wrong.**

- No model found: the message of `play.Model`, exit 1.
- `--samples` below 1, or an `--out` file that exists or cannot be created: one line that says so, exit 1, before any call to the model.
- A decision in `SAMPLE` is missing or was answered automatically, for example after a later spec changed the menus: `ValueError` with its name, such as `red-long 17 is not a decision the model is asked`. The command prints it and exits with 1.
- The model server stops answering, or the owner presses Ctrl-C: the report for the answers so far, with `Unfinished: N of 760 answers.` above it, with the total for the chosen `--samples`, exit 1. Each line of the `--out` file is written as soon as its answer is there.

**Before running it.** The docstring says to load the model with 16,384 tokens of context, and not to run this next to a benchmark: both would share the model, and both would report wrong times. The script does not load or unload models.

`docs/ARCHITECTURE.md` gets a row for the script in its table of files, and the `Makefile` gets it in `SOURCES`.

## 5. Acceptance criteria

Tests go in `tests/test_formats.py`, in a class `Formats`, with a stand-in for the model.

- **AC-1** `cases` returns the 45 decisions of `SAMPLE` in order, 17 with `damage` and 20 with `creature`.
  Check: tests/test_formats.py::Formats.test_sample
- **AC-2** For every case, the `today` prompt is the prompt in the `.plain.txt` file without its plan line, and `system('today')` is `play.SYSTEM`.
  Check: tests/test_formats.py::Formats.test_today_is_todays_prompt
- **AC-3** `named` has the same user messages as `today`, and its system message differs only from `Reply with only this JSON:` on.
  Check: tests/test_formats.py::Formats.test_named
- **AC-4** For `red-lantern 43`, `targets` lists the opponent, the opponent's cards, the model's player and the model's cards, in that order, with the engine's amount. Each option keeps its command. The 28 other cases are the same as in `named`. For the 17 damage decisions, `words` has the same options as `targets` in the order of `today`. The other cases have no `words`.
  Check: tests/test_formats.py::Formats.test_targets
- **AC-5** `read_named` reads a move with `{{R}}` in it, a single number, a single text and a reply with chatter around the JSON. It returns no moves when `move` is missing, and `None` when there is no JSON with a choice.
  Check: tests/test_formats.py::Formats.test_read_named
- **AC-6** `agrees` accepts an exact copy, a copy without cost or id, and a card name alone. It rejects the name of another option, a name that is not on the menu, an empty move, and lists of different lengths. Two empty lists agree.
  Check: tests/test_formats.py::Formats.test_agrees
- **AC-7** A reply that does not agree is asked again with both the move and the label in the message, and the second answer counts. After three that do not agree, the last number counts.
  Check: tests/test_formats.py::Formats.test_asked_again
- **AC-8** An unusable reply gets the same follow-up messages as in `Seat.decide`, and after three there is no answer. `today` never asks again because of a reason.
  Check: tests/test_formats.py::Formats.test_unusable
- **AC-9** `strays` is true for `Playing Emberheart Challenger is the best option` with another pick, false when that card is picked, and `None` for a reason that opens in another way or for a card that is not on the menu.
  Check: tests/test_formats.py::Formats.test_strays
- **AC-10** With a stand-in that always answers 1, `today` and `words` put all 17 damage decisions at its own side and `targets` puts none there, and all three show option 1 for all 17.
  Check: tests/test_formats.py::Formats.test_always_one
- **AC-11** The report has every line of the scoring table, `-` for the name in `today` and for the reason and creature rows in `words`, and the four closing lines.
  Check: tests/test_formats.py::Formats.test_report
- **AC-12** Each pass asks different decisions in one format, 17 for `words` and 45 for the others. 5 samples ask 760 in all. Each sample starts with the next format.
  Check: tests/test_formats.py::Formats.test_order
- **AC-13** When the server stops, the report covers the answers so far, says it is unfinished, and the command exits with 1. An `--out` file that exists is not changed, and the model is not called.
  Check: tests/test_formats.py::Formats.test_errors
- **AC-14** It works with a real model.
  Check: manual: when no benchmark is running, load Gemma 3 4B with 16,384 tokens and run `python3 tools/formats.py --model google/gemma-3-4b --out /tmp/formats.jsonl`. Show the owner the report, and read 20 replies that were counted as differing to see whether the matching rule was right.

## 6. Context files

- `play.py`: `SYSTEM`, `Model.ask`, `read_choice`, and in `Seat` above all `menu`, `guard` (how it tells the model's own side), `prompt`, `zero`, `check` and `decide`.
- `tools/prompts.py`: `Replay`. Its `decide` sets the plan after each decision and may add to the menu, so take what you need before calling it.
- `tests/prompts/README.md`: the format of the saved files.
- `ClaudeController.java`: `intent`, `burn` and `askTargets` print `HARMFUL` and `BURN`.
- `docs/adr/0001-models-choose-from-a-numbered-menu.md`: the number stays the answer. The name only checks it.

## 7. Open questions

None
