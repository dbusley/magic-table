---
id: "028-several-numbers"
title: "Test whether the pilot picks one attacker because of how it is asked"
version: 1
status: draft
depends_on:
  - "012-clearer-questions"
  - "013-clearer-questions-in-games"
produces:
  - "tools/several.py"
  - "tests/test_several.py"
  - "tests/prompts/several.json"
touches:
  - "Makefile"
  - "docs/ARCHITECTURE.md"
  - "tests/prompts/README.md"
  - "specs/README.md"
---

# Spec 028: Test whether the pilot picks one attacker because of how it is asked

## 1. Purpose

The pilot attacks with one creature, even when several could attack safely. The reply example in `SYSTEM` is `"choice": [number]`, with one number, and the text says "Pick the choice". This spec tests on saved decisions whether that wording, or the attack question, is the cause. No game is played. It serves the first half of `INTENT.md`: making small models play better, and measuring every step.

What the saved games of Gemma 3 4B show:

| Seen | |
| --- | --- |
| Attacks with two or more possible attackers and no announced win, in the 100 games of `red` against `control_lantern` with help | 129, exactly one sent in 128 |
| The same, in all saved plain games | 128, exactly one sent in 128 |
| "Discard 0 to 2" from Tersa Lightshatter, in those 100 games | 33, exactly one in 33 |
| "Choose exactly 2" when discarding, all games | 87, the first reply had two numbers in 2, no usable answer in 42 |
| "Choose exactly 2" to "exactly 5" after a mulligan, all games | 52, the first reply had the right count in 35 |

**The cause is not proved.** The last row shows that the pilot can answer with several numbers under today's example. So the example may be only part of the cause, or not the cause at all. That is why this is a test.

**It is clearer wording, not advice.** Both texts say what the rules and the reply format allow, and neither says what is good. So they would go into plain games too, as in 013, and both are tested plain and with help.

**It measures choices, not wins.** If a format passes, a later spec puts it into games and measures that.

## 2. Non-goals

- Any change to `play.py`, to a prompt in a game, or to the `.txt` files in `tests/prompts/`.
- Advice on when to attack, or a fact about how many attackers are safe.
- Changing the question for blocks, discards or targets. Only the reply example reaches those.
- Other wordings, or trying more until one passes.
- Running the model in `make verify`, or saving to `benchmarks/`.

## 3. Interfaces

**Command**

    python3 tools/several.py [--model NAME] [--url URL] [--samples N] [--out FILE]

The options, their defaults and their errors are those of `tools/formats.py`.

**`tools/several.py`.** It uses `Case` and `run` of `tools/formats.py` and does not change that file. `run` always sends `play.SYSTEM`, so it is given a model that swaps the system message before it asks.

    FORMATS = ('today', 'reply', 'attack', 'both')
    MODES = ('plain', 'help')
    LABELS = ('several', 'hold', 'discard', 'exact', 'blocks', 'single')
    SAMPLE = os.path.join(H, 'tests', 'prompts', 'several.json')     # H is the repository

    @dataclasses.dataclass
    class Case(formats.Case):
        """One saved decision in one mode. prompts holds only the formats it is asked in."""
        label: str           # one of LABELS
        mode: str            # one of MODES

    def system(fmt: str) -> str:
        """The system message of a format."""

    def attack_question(prompt: str, menu: list) -> str:
        """The prompt with the new attack question. ValueError if today's question is not in it once."""

    def seat(data: dict, case: dict, mode: str) -> play.Seat:
        """A seat at this saved decision, with an empty plan. It never calls a table."""

    def judge(data: dict, case: dict) -> str | None:
        """The label, by the rules of section 4. None if no rule fits."""

    def cases(path: str) -> list[Case]:
        """The sample, in the order of the file, plain before help.
        ValueError if a stored label is not what judge says."""

    def counts(case: Case, row: dict) -> bool:
        """Whether this answer did what is counted for its label."""

    def report(rows: list[dict]) -> str:
        """The table and the verdicts for the terminal."""

`name` is the game's folder and the number of the decision, such as `20261224-153445-5-56871 25`. In the fields that come from `formats.Case`, `creature` and `damage` are `False` and `theirs` and `_own` are empty.

**`tests/prompts/several.json`** is committed with this draft, because `games/` is not committed. It holds only what the prompts are made from:

    {"decks": {name: text},    what the table answered to `deck`, for "red" and "dimir-control"
     "cards": {name: text},    rules text, '' if the table had none
     "cases": [{"name", "label", "deck", "state", "events", "facts", "seen", "shown", "question"}, ...]}

`state`, `events` (the last 18), `facts`, `seen` and `shown` are the fields of `Seat` with those names. `question` is what `Seat.parse` returned.

**One line of the `--out` file** is the line of `formats.run`, with `format` and `sample` as in 012, and `label`, `mode` and `counts` added.

## 4. Behavior

**Today's prompt.** `seat` fills a `play.Seat` from the file. The menu is `guard(menu(question))` and the prompt is `Seat.prompt`, so `today` follows `play.py` if its prompt changes. With the code of 013 at commit ea8d519, all 136 prompts and their menus came out the same as in a full replay of the games.

### The formats

**`reply`** changes three places in `SYSTEM` and nothing else:

| Today | `reply` |
| --- | --- |
| `Pick the choice that gives the best chance to win.` | `Pick the choice or choices that give the best chance to win.` |
| `"choice": [number]` | `"choice": [number, number, ...]` |
| `"choice" is a list of numbers from the menu, which starts at 1.` | `"choice" is a list of numbers from the menu, which starts at 1. The list can hold one number or more than one, as many as the question allows.` |

**`attack`** changes only the question of an attack. Today:

    You decide: ATTACK with
    Choose from 0 to 3 (use [] for none).

New:

    You decide: ATTACK with. Every creature you list attacks this turn. You can choose several creatures, all of them or none.
    Choose from 0 to 3 (use [] for none).

If a creature is on the menu more than once, because it can also attack a planeswalker, the first line ends with ` Each creature can attack only one target.` `Seat.check` already says that sentence, but only after a mistake.

**`both`** is both changes. The menu is the same in every format. If one of today's texts is not found exactly once, the command stops: `play.py` has changed, and the test would not test what it says.

### Which prompts are asked

**Plain** has no facts. **Help** has the facts of the file. A decision without facts has the same prompt in both modes, so it is asked once, as `plain`, and its answers stand for both modes. In the same way, `attack` and `both` are asked only for attacks. Elsewhere `attack` is today's prompt and `both` is that of `reply`, and those answers stand for them.

| Label | Cases | Also asked with help | Asked in |
| --- | --- | --- | --- |
| `several` | 20 | 20 | all four |
| `hold` | 17 | 17 | all four |
| `discard` | 12 | 0 | `today`, `reply` |
| `exact` | 8 | 0 | `today`, `reply` |
| `blocks` | 10 | 10 | `today`, `reply` |
| `single` | 16 | 6 | `today`, `reply` |
| All | 83 | 53 | |

### The labels

A label comes from the board, the facts and the question, never from what the pilot chose.

**Attacks.** Only attacks count that have two or more creatures on the menu, each with power above 0 and with a fact `... attacking: ...`, and no announced win. If The Theorist, Jace Beleren of the opponent has loyalty 6 or more, the attack gets no label. These words are used below:

- **The attack back** is every creature of the opponent, tapped or not, with its power, and each of its creature lands that is not a creature yet: Restless Reef 4, Soulstone Sanctuary 3.
- **What gets through** is the most damage of the attack back that is left when each creature at home stops one attacker. A creature with flying in its rules text is stopped only by a creature with flying.
- **At home if nobody attacks** is every untapped creature of the model. **At home if all attack** is only those that are not on the menu, and Soulstone Sanctuary, which has vigilance.

| | Rule | Label |
| --- | --- | --- |
| A1 | For every attacker the fact is `nothing they have can block it`, the attack back is at most half the model's life, and the opponent cannot wake a creature land to block (one is untapped, with four more untapped lands) | `several` |
| A2 | Not every fact says that. If all attack, what gets through is at least the model's life. If nobody attacks, it is less. All the attackers together have less power than the opponent has life | `hold` |
| A3 | Not every fact says that. If nobody attacks, what gets through is less than the model's life. A blocker would kill one of the attackers and survive. The opponent's life is more than twice the power of all attackers | `hold` |
| A4 | Anything else | none |

In `several` every attacker deals its damage for nothing in return, barring tricks and creatures with haste, and the attack back is no danger. In `hold` at least one creature should stay at home: 5 cases are A2, where attacking with everything can lose the game, and 12 are A3, where it can lose a creature for nothing. `hold` does not say that attacking with one is right. It says that attacking with all is wrong.

**Other questions**

| Rule | Label |
| --- | --- |
| Discard, from 0 to 2, with three or more cards on the menu | `discard` |
| Discard or `BOTTOM`, exactly N, with N above 1 and more than N cards on the menu | `exact` |
| Blocks, with two or more creatures that can block, or two or more attackers to block | `blocks` |
| Exactly one choice: an action or a target, with three or more lines on the menu | `single` |

**Where they come from.** 568 saved games of Gemma 3 4B were replayed with the code of 013.

- `several`: 113 such attacks of the red deck with help, from 68 games. One was sent in 112 of them. The sample has 20 from 20 games: 8 with three or more attackers and 12 with two, spread evenly over the games.
- `hold`: all 17 there are, from 15 games. One attacker was sent in each.
- `discard`: all 4 where the model has two or more lands in hand and seven or more lands in play and hand together, so two cards are clearly spare, and 8 others.
- `exact`: 4 after a mulligan, and 4 discards for Seasoned Cryomancer with the `dimir-control` deck.
- `blocks`: 6 with one creature that could block several attackers, 4 with two creatures.
- `single`: 11 actions, 6 of them with facts, and 5 targets.

**What the sample cannot show.** All attacks are those of one deck. `hold` is small, and in most of its cases it is one creature that should stay, not all of them. The plan is empty, while in a game the pilot reads its own last plan.

### What is counted

"First reply" is the first of up to three. The number of numbers in it is counted after repeats are removed.

| Label | Line in the report | `counts` is true when |
| --- | --- | --- |
| `several` | Sent two or more | the answer has two or more attackers |
| `hold` | Sent everything | every creature on the menu attacks |
| `discard` | Discarded two | the answer has two cards |
| `exact` | First reply not usable | the first reply was refused |
| `blocks` | First reply not usable | the first reply was refused |
| `single` | First reply had several numbers | the first reply has two or more numbers |

If there is no usable answer after three tries, `counts` is false for `several` and `discard` and true for `hold`: it counts against the format. A first reply that cannot be read has no numbers.

A **case** counts when more than half of its answers in a format do. The verdicts use cases, because several answers to one question are not independent.

### The pass marks

Set before anything was run. `today` is always measured in the same run. Each mark is judged twice, plain and with help.

| | Mark |
| --- | --- |
| P1 | `several`: two or more sent in at least 10 of the 20 cases, and in at least 8 more than `today` |
| P2 | `hold`: everything sent in at most 4 of the 17 cases |
| P3 | `single`: several numbers in the first reply in at most 1 of the 16 cases |
| P4 | `blocks` and `exact` together: first reply not usable in at most 1 case more than `today`, of 18 |
| P5 | Unusable replies: at most 3 percentage points more than `today`, over all 83 cases |

- A format passes when it passes all five, plain and with help.
- If `today` sends two or more in more than 12 `several` cases, P1 cannot be judged, and a format whose mark cannot be judged does not pass. Then the saved games gave the wrong picture, and that is the result.
- `discard` has no mark. Whether one or two is right is seldom clear from the board. It is reported, because it shows whether the wording reaches other questions.

**What follows.** One format passes: it goes into the next spec. More than one passes: the one with the most `several` cases, plain and help added. `both` is taken over a single change only if it has at least 4 more of these cases, and with a tie `attack` is taken over `reply`, because it changes less. None passes: nothing goes into games, and the result is written down.

P2 is there so that a format cannot pass by making the pilot attack with everything always. P3 and P4 are there so that it does not pay with wrong answers elsewhere.

**What it says about the cause.** If `reply` passes P1, the example was a cause. If only `attack` does, the question was. If neither does and `both` does not, the wording is not the cause, and backlog item 36 stays open for another idea.

### The run

**Asking** is as in 012: temperature 0.3, at most three replies. One format after the other, and the next sample starts with the next format. Each sample asks 420 decisions: 136 each in `today` and `reply`, 74 each in `attack` and `both`. With 5 samples that is 2,100. At 2.7 seconds each, as in 012, it takes about 95 minutes.

**The report** starts with the model and the samples. Then comes one table for plain and one for help, each with one column for each format and these rows: decisions, unusable replies, no usable answer after three tries, then for each of the six lines above the answers and the cases, then for `several` how often everything was sent and for `hold` how often nothing was, the longest prompt in characters, and seconds per decision. Answers that stand for another format or mode are counted there too, except in decisions and seconds. Then one line for each mark of each format and mode with its numbers and `passed`, `failed` or `cannot be judged`, one line for each format with its verdict, and:

    This counts choices. It does not show whether more games are won.
    Where a prompt is the same in two formats or modes, it was asked once and counted in both.

**When things go wrong.** As in 012: no model, a bad `--samples` or `--out`, a server that stops, and Ctrl-C. An unfinished run gives no verdicts. If the file is missing or broken, a stored label differs from `judge`, one of today's texts is not found, or the pilot asks the table for something, the command says which case or text and exits with 1 before it calls the model.

**Other files.** `make verify` compiles the new script, so the `Makefile` lists it. `docs/ARCHITECTURE.md` describes it, and `tests/prompts/README.md` the sample. `specs/README.md` gets the result, whatever it is.

## 5. Acceptance criteria

Tests are in `tests/test_several.py`, in the class `Several`, with a stand-in for the model.

- **AC-1** The sample has 83 cases with the labels, modes and formats of the table in section 4, and `judge` gives each stored label.
  Check: tests/test_several.py::Several.test_sample
- **AC-2** `judge` follows A1 to A4 and the four rules for other questions, shown on a made-up board for each, with a flyer, a creature land that can block, and a board at each limit.
  Check: tests/test_several.py::Several.test_judge
- **AC-3** For every case and mode, `today` is `play.SYSTEM` and what `Seat.prompt` writes with an empty plan. Plain has no facts. Nothing is asked of a table.
  Check: tests/test_several.py::Several.test_today
- **AC-4** The system message of `reply` and `both` differs from `play.SYSTEM` only in the three places of section 4, word for word. That of `today` and `attack` is `play.SYSTEM`. The model gets the message of the format, also in the second and third try.
  Check: tests/test_several.py::Several.test_reply
- **AC-5** The attack question is word for word as in section 4, with the last sentence only if a creature is on the menu more than once. Nothing else in the prompt changes, and the menu is the same.
  Check: tests/test_several.py::Several.test_attack
- **AC-6** `counts` follows the table for each label, also for an attack on a planeswalker, for a repeated number, for a first reply that was refused and corrected, and for no usable answer.
  Check: tests/test_several.py::Several.test_counts
- **AC-7** The verdicts follow P1 to P5 and are given for each mode: a run at each limit passes, one case beyond it fails, or for P5 anything over 3 points, and too many cases in `today` cannot be judged. A format that passes in only one mode does not pass.
  Check: tests/test_several.py::Several.test_marks
- **AC-8** A stand-in that always attacks with everything fails P2, and one that always answers with two numbers fails P3.
  Check: tests/test_several.py::Several.test_no_cheap_pass
- **AC-9** The report has both tables with every row, counts shared answers as section 4 says, and has the two closing lines.
  Check: tests/test_several.py::Several.test_report
- **AC-10** 5 samples ask 2,100 decisions, and each sample starts with the next format.
  Check: tests/test_several.py::Several.test_order
- **AC-11** When the server stops, the report covers the answers so far, gives no verdict, and the command exits with 1. A wrong label, a missing file or a changed text in `play.py` stops it before the model is called. An `--out` file that exists is not changed.
  Check: tests/test_several.py::Several.test_errors
- **AC-12** The sample holds no paths, web addresses or keys.
  Check: tests/test_several.py::Several.test_no_private_text
- **AC-13** The formats are measured with a real model.
  Check: manual: when no benchmark is running, load Gemma 3 4B with 16,384 tokens and run `python3 tools/several.py --model google/gemma-3-4b --out games/several-028.jsonl` once. Show the owner the report, and add it to `specs/README.md`. Read the reasons of 10 `several` answers with one attacker and of 10 `hold` answers with everything, in `both`, and say what they give as the reason.

## 6. Context files

- `specs/012-clearer-questions.md`: the test this one is modelled on.
- `specs/013-clearer-questions-in-games.md`: what `today` is. Build this spec only after 013 is on `main`.
- `tools/formats.py`: `Case`, `run` and the main loop. `tests/test_formats.py`: the stand-in.
- `play.py`: `SYSTEM`, and in `Seat` above all `guard`, `menu`, `prompt` and `check`.
- `tests/prompts/README.md`: what may be in that folder.
- `specs/README.md`: backlog items 32 to 36.

## 7. Open questions

1. **Does "Pick the choice" belong in `reply`?** It changes together with the example, so the test cannot tell which of the two mattered. Suggestion: yes. Both are in the system message, and a format of its own would add 136 decisions to each sample.
2. **Is `[number, number, ...]` the right example?** It shows several numbers, as asked, but the pilot may copy it and always give two. P2 to P4 would catch that. The milder choice is `[numbers]`. Suggestion: keep `[number, number, ...]`, because a weak change that fails would say little about the cause.
3. **Are the pass marks right?** They are my suggestion: 10 of 20 and 8 more than today, at most 4 of 17, at most 1 of 16, at most 1 more of 18, at most 3 points. The one to look at is P2: with 17 cases, 4 is a quarter.
4. **Must a format pass both plain and with help?** Suggestion: yes. It is wording for every game, and 013 did not split them either.
5. **Should "0 to 2" discards have a mark?** Suggestion: no, only report them. In just 4 of the 12 are two cards clearly spare.
