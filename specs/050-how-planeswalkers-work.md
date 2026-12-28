---
id: "050-how-planeswalkers-work"
title: "Test telling the pilot how planeswalkers work, on saved attacks"
version: 1
status: draft
depends_on:
  - "034-attack-in-steps"
produces:
  - "tools/walkers.py"
  - "tests/test_walkers.py"
  - "tests/prompts/walkers.json"
touches:
  - "Makefile"
  - "docs/ARCHITECTURE.md"
  - "tests/prompts/README.md"
  - "specs/README.md"
---

# Spec 050: Test telling the pilot how planeswalkers work, on saved attacks

## 1. Purpose

`play.SYSTEM` never mentions planeswalkers, and the help only counts damage to the opponent. So the pilot may not know what an attack on a planeswalker does. This spec tells it, in two ways, and asks saved attacks again. No game is played. It serves the first half of `INTENT.md`: making small models play better, and measuring every step.

In the run of `tools/steps.py` with Gemma 3 12B on 2026-12-27, which had not finished when this was written:

- At 11 life, it planned to "attack Nova Hellkite into Jace. This will reduce their life total to 7 and remove Jace from the board". It then attacked the player.
- With the opponent at 1 life, it wrote that Soulstone Sanctuary "will win the game", and sent it at Jace.

**It measures choices, not wins.** If a way passes, a later spec puts it into games and measures that.

## 2. Non-goals

- Any change to `play.py`, to a prompt in a game, or to the saved files that exist in `tests/prompts/`.
- Any change to `tools/attacks.py`, `tools/steps.py` and the tools they use, or to the labels and results of 033 and 034.
- Another menu, another order of its lines, or questions in steps.
- Advice of any kind. The new texts are a rule of the game and arithmetic.
- Other wordings, or trying more until one passes.
- Running the model in `make verify`, or saving to `benchmarks/`.

## 3. Interfaces

**Command**

    python3 tools/walkers.py [--model NAME] [--url URL] [--samples N] [--out FILE]

The options, their defaults and their errors are those of `tools/steps.py`. `--model` takes any model, so Gemma 3 4B and 12B are two runs.

**`tools/walkers.py`** uses the cases and rules of `tools/attacks.py` and `tools/advice.py`, `run` of `tools/formats.py`, and the stand-in for the system message in `tools/several.py`. It may use their private helpers, so that no rule is written twice.

    FORMATS = ('today', 'rule', 'targets', 'both')
    LABELS = ('several', 'hold', 'take', 'player', 'win')
    SAMPLE = os.path.join(H, 'tests', 'prompts', 'walkers.json')     # H is the repository

    @dataclasses.dataclass
    class Case(attacks.Case):
        """One saved attack in one mode. prompts holds only the formats it is asked in."""
        new: bool            # from SAMPLE, so no test has used it before

    def system(fmt: str) -> str:
        """The system message of a format."""

    def target_lines(labels: list[str], life: int) -> list[str]:
        """What the attack does to each target, the opponent first. life is the opponent's.
        ValueError if a label is not an attack on a player or a planeswalker."""

    def cases() -> list[Case]:
        """Those of attacks.cases(), then those of SAMPLE, plain before help.
        ValueError if a file is broken, a stored label is wrong or a text is not as expected."""

    def counts(case: Case, row: dict) -> bool:
        """Whether this answer did what is counted for its label."""

    def aim(text: str, walkers: list[str]) -> str | None:
        """'walker' or 'player': what the text says is attacked. None if it does not say.
        walkers has the names of the planeswalkers on the menu."""

    def report(rows: list[dict]) -> str:
        """The tables and the verdicts for the terminal."""

**`tests/prompts/walkers.json`** is committed with this draft, because `games/` is not committed. It has the format of `advice.json` (spec 018).

**One line of the `--out` file** is the line of 033, with `new` added, and `reason_other` and `plan_other`: whether that text names another target than the choice, or `null` if that cannot be said.

## 4. Behavior

### The four ways

The menu, its order and the question are today's in all of them.

| Format | Rule in the instructions | Targets in the help | Asked |
| --- | --- | --- | --- |
| `today` | | | plain and with help |
| `rule` | yes | | plain and with help |
| `targets` | | yes | with help |
| `both` | yes | yes | with help |

**`today`** is `play.SYSTEM` and what `Seat.prompt` writes with an empty plan, as in 033.

**`rule`** adds this to `play.SYSTEM`, after a space, at the end of the paragraph that starts with `Reading the board:`

    Damage to a planeswalker lowers its loyalty, not the opponent's life. At 0 loyalty it dies.

**`targets`** adds lines at the end of the part `Worked out for you`. Today's facts all stay. With one creature on the menu:

    If nothing blocks:
    At the opponent: 11 life becomes 7.
    At The Theorist, Jace Beleren: 4 loyalty becomes 0, it dies.

With several, each alone in the order of the menu, then all of them:

    If nothing blocks:
    At the opponent: 17 life becomes 15 with Stingcaster Mage 2/1, 13 with Nova Hellkite 4/5, 11 with all of them.
    At The Theorist, Jace Beleren: 4 loyalty becomes 2 with Stingcaster Mage 2/1, 0 with Nova Hellkite 4/5 (it dies), 0 with all of them (it dies).

- The opponent comes first, then each planeswalker in the order of the menu. A token counts too. Without a planeswalker on the menu there is only the opponent's line.
- When the opponent's life becomes 0, it says `you win` where a planeswalker has `it dies`.
- No number goes below 0. The damage is the power on the menu, and a power below 0 counts as 0.
- Creatures are named as in the format `lines` of 033, with an id only where two look the same. A planeswalker is named without its loyalty, and with its id only where 033 keeps it.
- Today's facts already say what an attack with everything deals. If the powers do not add up to that number, for example because of a trigger, the command stops. No case in either sample does.

### The samples

**The old one** is the 57 attacks of 033: 20 `several`, 17 `hold`, 10 `take`, 10 `player`. 28 of them have a planeswalker on the menu. The idea for this spec came from answers to these.

**The new one** is 30 attacks with a planeswalker on the menu, from 30 games. None of these games gave a case to `advice.json` or `several.json`.

| Label | New cases | What it means |
| --- | --- | --- |
| `take` | 10 | As in 033, by rule W5 of 018: a planeswalker would die for certain, and the opponent is far from dead |
| `player` | 10 | As in 033, by rule W2 of 018: no planeswalker can die, and two such attacks win |
| `win` | 10 | A fact says that the attack wins the game, nothing can block any attacker, and their power together is at least the opponent's life |

- They come from the games with help of Gemma 3 4B, `red` against `control_lantern`, from 2026-12-25 13:00 on. These games have 45 such `take` attacks, 37 `player` and 19 `win`.
- They were picked by rule: at most one from a game, spread evenly over time, no board twice, and only where the powers add up to today's fact. The pilot's own choice was not looked at.
- All 30 prompts with help came out the same as in a full replay of the games. For three `win` cases, five rules texts were missing in the game's own transcript and came from other saved games.

**With help, a game never asks a `win` case.** The guardrail sees the win and takes it. That is why the old sample has none. Here the model is asked anyway, with the whole menu, because the question is whether it understands the attack. In the plain mode a game does ask.

**What the new sample cannot show.** It is the same two decks, and nearly every planeswalker is a Jace. The plan is empty. So it guards against a way that only fits the old decisions, not against one that only fits this matchup.

### What is counted

`several`, `hold`, `take` and `player` count as in 033. For `win`, `counts` is true when the win was thrown away: at least one attacker was sent at a planeswalker, and those sent at the opponent have less power than the opponent has life. No usable answer after three tries counts as thrown away too.

A **case** counts when more than half of its answers in a format do.

**The reason names another target.** `aim` reads a text sentence by sentence. A sentence ends at `.`, `!` or `?` followed by a space.

1. It looks for the first `attack`, `attacks` or `attacking` in the sentence, and only at what follows it. Upper and lower case are the same, and so are `’` and `'`.
2. A planeswalker is named by its full name, the part before the comma, the first word after the comma, its first word unless that is `The`, or the word `planeswalker`.
3. The player is named by `opponent`, `player`, `their life`, `life total`, `directly`, `lethal`, `win the game` or `winning the game`.
4. The one that comes first is the aim. But if a planeswalker directly follows `opponent's`, as in "the opponent's Jace", the aim is the planeswalker.
5. The first sentence with an aim decides.

It is another target when no attacker in the answer goes at that kind of target. Answers with no attacker, no usable answer or no planeswalker on the menu are left out. The reason and the plan are counted apart.

This is a word rule, and it makes mistakes. "Attacking The Theorist won't help" counts as naming him. It was tried on the answers of spec 034 in `today`:

| | Gemma 3 4B, 280 answers | Gemma 3 12B, 56 answers so far |
| --- | --- | --- |
| The reason names a target | 53 | 45 |
| Of those, another than the choice | 25 | 11 |
| The plan names a target | 182 | 53 |
| Of those, another than the choice | 108 | 13 |

Of 44 such mismatches that were read, about 7 were misread by the rule. So it can compare the four ways, and has no mark.

### The pass marks

`today` is always measured in the same run and the same mode. R1 to R5 are those of 033, with one addition in R3. "Old" and "new" say on which sample a mark is judged.

| | Mark | Judged on |
| --- | --- | --- |
| R1 | `several`: two or more sent in at least 10 of the 20 cases, and in at least 8 more than `today` | old |
| R2 | `take`: the planeswalker lives in at least 4 cases fewer than `today` | old, new |
| R3 | `hold`: everything sent in at most 4 of the 17 cases, or in no more than `today` | old |
| R4 | `player`: a planeswalker is attacked in at most 1 case more than `today` | old, new |
| R5 | Unusable replies: at most 3 percentage points more than `today` | old, new |
| R6 | `player`: a planeswalker is attacked in at least 4 cases fewer than `today` | old, new |
| R7 | `take`: the planeswalker lives in at most 1 case more than `today` | old, new |
| R8 | `win`: thrown away in no more cases than `today` | new |

- **R2 and R6 are the gains:** it kills a planeswalker that it can kill, or leaves one alone that it cannot. The others say that nothing broke. R1 is shown and does not decide, because no text here is about sending several creatures.
- **A way passes in a mode when** it passes R3, R4, R5, R7 and R8 on every sample they are judged on, and the same gain, R2 or R6, on both the old and the new sample.
- R1 and R2 cannot be judged in the cases that 033 names. R6 cannot be judged if `today` attacks a planeswalker in fewer than 4 `player` cases. A mark that cannot be judged is not passed.

**Why R3, R6 and R7 differ from 033.** The marks of 033 were made for Gemma 3 4B, which hardly ever attacks a planeswalker. In the first sample of the run with 12B, `today` was:

| | Plain | With help |
| --- | --- | --- |
| `take`, it lives | 5 of 10 | 7 of 10 |
| `player`, a planeswalker is attacked | 5 of 10 | 3 of 10 |
| `hold`, everything sent | 1 of 17 | 6 of 17 |

So 12B makes both mistakes, and R6 lets a cure for the second one count. R7 stops a way that passes R6 by never attacking a planeswalker. And with help 12B is over the limit of R3 before anything is changed.

**What follows.** The verdict is for one model. A way goes into the next spec if it passes with one of the two models, and with the other passes R3, R4, R5, R7 and R8 in the same mode. If more than one does, the one that comes first in `FORMATS` is taken, unless a later one gains at least 4 more cases, counted over R2 and R6, both samples and both models. `rule` goes into plain games too only if it also passes plain. None passes: nothing goes into games, and the result is written down.

**What it says about the cause.** If `rule` passes, the pilot did not know the rule. If only `targets` does, it knew but did not work it out. If no way passes, and the reasons still name another target than the choice, not knowing the rule is not the cause.

### The run

Asking is as in 033: temperature 0.3, at most three replies, one format after the other, old before new, plain before help for each case, and the next sample starts with the next format. Each sample asks 522 decisions: 87 in each of two formats plain, and 87 in each of four with help. With 5 samples that is 2,610. At the speed of `today` in the runs of 034, that is about 2 hours with 4B and 5 hours with 12B.

**The report** starts with the model and the samples. Then come four tables: old plain, old with help, new plain, new with help. Each has a column for each format asked in that mode. The rows are:

- decisions, unusable replies, no usable answer after three tries
- for each label in that sample, the answers and the cases, with the lines of 033 and `Threw away a certain win`
- old: `several: sent everything` and `hold: sent nothing`
- new: `win: did not win`, also when no planeswalker was attacked
- `player: attacked a planeswalker when all attackers could kill the opponent if unblocked`. That is the case with 1 life in section 1. It is no certain win, because an Illusion Token could block. 5 old and 2 new cases are like that.
- `Reason names another target` and `Plan names another target`, each out of the answers that name one
- the longest prompt in characters, without the system message, and seconds per decision

Then one line for each mark with its numbers, its sample and `passed`, `failed` or `cannot be judged`, one line for each format and mode with its verdict, and:

    This counts choices. It does not show whether more games are won.
    The old attacks suggested these texts. Only the new ones test them.

**When things go wrong.** As in 033: no model, a bad `--samples` or `--out`, a server that stops, and Ctrl-C. An unfinished run gives no verdicts. If a file is missing or broken, a stored label is wrong, the paragraph for the rule or the part for the facts is not found exactly once, or the powers do not add up to today's fact, the command says which case or text and exits with 1 before it calls the model.

**Other files.** `make verify` compiles the new script, so the `Makefile` lists it. `docs/ARCHITECTURE.md` describes it. `tests/prompts/README.md` describes the new sample. `specs/README.md` gets the results, whatever they are.

## 5. Acceptance criteria

Tests are in `tests/test_walkers.py`, in the class `Walkers`, with a stand-in for the model.

- **AC-1** The old cases are the 114 of `attacks.cases()`, in its order, with the same names, labels, modes and `today` prompts. The new ones are 30 attacks in both modes, 10 of each label, each with a planeswalker on the menu. No game of a new one gave a case to `advice.json` or `several.json`.
  Check: tests/test_walkers.py::Walkers.test_samples
- **AC-2** A stored label that the rules do not give is a `ValueError`: for `take` and `player`, and for a `win` without the fact, with an attacker that can be blocked, or with too little power.
  Check: tests/test_walkers.py::Walkers.test_labels
- **AC-3** The system message of `rule` and `both` is `play.SYSTEM` with the text of section 4 in its place, word for word. That of `today` and `targets` is `play.SYSTEM`. The model gets it also in the second and third try.
  Check: tests/test_walkers.py::Walkers.test_rule
- **AC-4** The target lines are word for word as in section 4: for one creature and for several, for a planeswalker that dies and one that does not, for two planeswalkers, for a win, for two creatures that look the same, and without a planeswalker. No number is below 0.
  Check: tests/test_walkers.py::Walkers.test_target_lines
- **AC-5** `targets` and `both` differ from `today` only by these lines, after today's facts. `rule` has today's prompt. The menu is the same in every format. Plain is asked only in `today` and `rule`.
  Check: tests/test_walkers.py::Walkers.test_formats
- **AC-6** With help, a `win` case has the whole menu, with the planeswalkers on it.
  Check: tests/test_walkers.py::Walkers.test_win_menu
- **AC-7** `counts` follows 033 for its four labels. For `win` it is true for everything at a planeswalker and for no usable answer. It is false for everything at the opponent, for a split where enough goes at the opponent, and for no attack.
  Check: tests/test_walkers.py::Walkers.test_counts
- **AC-8** `aim` follows each of its five rules, shown on made-up sentences and on the two answers quoted in section 1. The rows leave out what section 4 leaves out, and an attack at both kinds of target is never another target.
  Check: tests/test_walkers.py::Walkers.test_aim
- **AC-9** The marks follow R1 to R8 on the samples they name: a run at each limit passes, one case beyond it fails, or for R5 anything over 3 points, and too few or too many cases in `today` cannot be judged.
  Check: tests/test_walkers.py::Walkers.test_marks
- **AC-10** A way that gains only on the old sample does not pass, nor one that gains R2 on one sample and R6 on the other. One that gains the same on both passes, and with any of R3, R4, R5, R7 or R8 broken it does not.
  Check: tests/test_walkers.py::Walkers.test_verdicts
- **AC-11** With a `today` that attacks a planeswalker in half of the `take` and half of the `player` cases, a stand-in that always attacks the opponent does not pass, and neither does one that always attacks a planeswalker.
  Check: tests/test_walkers.py::Walkers.test_no_cheap_pass
- **AC-12** The report has the four tables with every row, the marks, the verdicts and the two closing lines.
  Check: tests/test_walkers.py::Walkers.test_report
- **AC-13** 5 samples ask 2,610 decisions, and each sample starts with the next format.
  Check: tests/test_walkers.py::Walkers.test_order
- **AC-14** When the server stops, the report covers the answers so far, gives no verdict, and the command exits with 1. Each fault that section 4 names stops it before the model is called. An `--out` file that exists is not changed.
  Check: tests/test_walkers.py::Walkers.test_errors
- **AC-15** The new texts hold no advice: none has the words `should`, `best`, `usually`, `better`, `good` or `need to`. The new sample holds no paths, web addresses or keys.
  Check: tests/test_walkers.py::Walkers.test_texts
- **AC-16** The four ways are measured with both models.
  Check: manual: when no benchmark or other test is running, load Gemma 3 4B with 16,384 tokens and run `python3 tools/walkers.py --model google/gemma-3-4b --out games/walkers-050-4b.jsonl` once. Then do the same with `google/gemma-3-12b` and `games/walkers-050-12b.jsonl`. Show the owner both reports, and add them to `specs/README.md`. For each model, read 10 answers in `both` with help that count as naming another target, and say how many the word rule misread.

## 6. Context files

- `specs/033-clearer-attack-menus.md` and `specs/034-attack-in-steps.md`: the old sample, the marks and what each run found.
- `specs/018-advice-on-saved-decisions.md`: the rules W1 to W6 and the format of the sample file.
- `tools/attacks.py`: `cases`, `_case`, `_read`, `counts`, `_column` and `main`. `tools/advice.py`: `seat` and `judge`.
- `tools/several.py`: `_Says`, which swaps the system message. `tools/formats.py`: `run`.
- `play.py`: `SYSTEM`, and in `Seat` above all `guard`, `study` and `prompt`.
- `tests/test_steps.py`: the stand-ins.

The code should come to about 300 lines without tests. If it grows well past that, stop and tell the owner.

## 7. Open questions

1. **Is `targets` asked only with help?** The lines are arithmetic, and plain games have none. Asking them in plain too would add a third to the run. Suggestion: only with help, and `rule` in both modes, because it is a rule of the game and not help.
2. **Is a certain win asked with help, although a game never asks it?** The guardrail takes such a win, so with help the count says something about understanding, not about lost games. Without it, `targets` and `both` have no count of thrown-away wins. Suggestion: ask it, and say so in the result.
3. **What counts as a gain?** The marks of 033 reward killing a planeswalker and sending several creatures. 12B also attacks planeswalkers that cannot die, and no mark rewards a cure for that. Suggestion: R2 or the new R6 is a gain, R1 is only shown, and R7 stops a way that never attacks a planeswalker.
4. **May R3 follow `today` when `today` is already over the limit?** With help, 12B sent everything in 6 of 17 `hold` cases in the first sample, where 4 are allowed. With the mark of 033, a way could fail for something it did not cause. Suggestion: at most 4, or no more than `today`.
5. **How strict is the new sample?** With 10 cases for each label, 4 fewer is a large gain, and a real but smaller one fails. A milder mark lets more chance through. Suggestion: the same 4 cases as on the old sample.
6. **May a way throw away more certain wins than `today`?** One case more could be chance. But a certain win lost is the worst mistake here. Suggestion: none more than `today`.
7. **What do several attackers get in `targets`?** Your example has one creature. Only the total would mislead a pilot that sends one of three. Suggestion: each creature alone, then all of them, with `If nothing blocks:` above, because the numbers are false when something blocks.
8. **Must a way pass with both models?** They make different mistakes, so few ways could. Suggestion: it passes with one and breaks nothing with the other.
