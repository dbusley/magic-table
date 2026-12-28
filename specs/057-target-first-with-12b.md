---
id: "057-target-first-with-12b"
title: "Test asking for the target of an attack first, with Gemma 3 12B"
version: 1
status: draft
depends_on:
  - "034-attack-in-steps"
  - "050-how-planeswalkers-work"
produces:
  - "tools/target_first.py"
  - "tests/test_target_first.py"
touches:
  - "Makefile"
  - "tools/walkers.py"
  - "tools/jobs.py"
  - "tests/test_jobs.py"
  - "docs/ARCHITECTURE.md"
  - "tests/prompts/README.md"
  - "specs/README.md"
---

# Spec 057: Test asking for the target of an attack first, with Gemma 3 12B

## 1. Purpose

Spec 034 tried `target`: the pilot first says who to attack, then with which creatures. It did not pass, but only Gemma 3 4B was asked, and only the 57 old attacks.

Spec 050 then showed that Gemma 3 12B is a different case. It does attack planeswalkers, but often the wrong target. With help it was wrong in 10 of 20 old and 11 of 20 new cases. When it was told what the attack does to each target, its words and its choice agreed, but it attacked planeswalkers that cannot die instead. So the choice of the target itself may be what goes wrong, and `target` asks for exactly that, alone.

This test asks 12B the 57 old attacks and the 30 new ones in `target`, and in `today` in the same run, with the marks of spec 050. It serves the first half of `INTENT.md`: making small models play better, and measuring every step.

**It measures choices, not wins.** No prompt of a game changes.

## 2. Non-goals

- Any change to `play.py`, `pilot.py` or what a pilot reads in a game.
- New wording. Both ways ask what they asked in 034 and 050, word for word.
- The ways `order` and `each` of 034, and `rule`, `targets` and `both` of 050, or `target` together with one of them.
- A run with Gemma 3 4B. See question 1.
- Cloud models. `tools/walkers.py` has none either.
- New saved attacks, or new marks.

## 3. Interfaces

    python3 tools/target_first.py [--model MODEL] [--url URL] [--samples 5] [--out FILE]

The options are those of `tools/walkers.py`. `tools/target_first.py` has:

    FORMATS = ('today', 'target')

    @dataclasses.dataclass
    class Case:
        steps: steps.Case      # what steps.ask needs
        new: bool              # one of the 30 of spec 050

    def cases() -> list[Case]:
        """Those of walkers.cases(), in its order. ValueError as there, or if a prompt is not as
        steps expects it."""

    def ask(model, case: Case, fmt: str) -> dict:
        """Ask one decision once, with all its questions. Returns one line of the --out file,
        without sample."""

    def report(rows: list[dict]) -> str:
        """The tables and the verdicts for the terminal."""

**In `tools/walkers.py`**, the private `_table` and `_marks` get a last argument for the formats and the modes each is asked in. Without it they do what they do today. Its command, prompts and report do not change.

**One line of the `--out` file** is the line of 034, with `new`, `reason_other` and `plan_other` as in 050.

## 4. Behavior

### The two ways

| Format | What it asks |
| --- | --- |
| `today` | Today's question, with the whole menu |
| `target` | With a planeswalker on the menu, who to attack: the opponent or one planeswalker. Then which creatures attack that target, none to all. Without a planeswalker, only the second question. |

Both are asked plain and with help, and come from `steps._case` and `steps.ask`. With help, the first question of `target` has the lines of 034 on which attackers could each kill a planeswalker. The rest is the same as today.

**Tried on 2026-12-28, without a model:** `steps._case` works on all 174 cases, that is 87 attacks in both modes. The longest first prompt has 10,589 characters.

### What is counted

As in 050: `walkers.counts` for each label, more than half of the answers for a case, and `aim` for a reason or a plan that names another target than the choice.

In `target` there are two answers with a reason and a plan. The first one counts for `reason_other` and `plan_other`, because the target is chosen there. The second question already names the target.

### The marks

They are R1 to R8 of spec 050, with its limits, and `today` is the `today` of this run. `target` passes in a mode if it passes R3 to R8 on every sample they are judged on. R1 and R2 are shown only.

| | Mark | Judged on |
| --- | --- | --- |
| R3 | `hold`: everything sent in at most 4 of the 17 cases, or in no more than `today` | old |
| R4 | `player`: a planeswalker is attacked in at most 1 case more than `today` | old, new |
| R5 | Unusable replies: at most 3 percentage points more than `today` | old, new |
| R6 | `take` and `player` together, 20 cases in each sample: the wrong target in at least 4 cases fewer than `today` | old, new |
| R7 | `take`: the planeswalker lives in at most 1 case more than `today` | old, new |
| R8 | `win`: thrown away in no more cases than `today` | new |

In 050, 12B threw away none of the 10 wins with help in `today`. If that happens again, a single one in `target` fails R8.

### Can it pass without choosing well?

Worked out over the saved cases with help, without a model:

| A pilot that always | Wrong target, old and new, of 20 each | Wins thrown away, of 10 | Everything sent in `hold`, of 17 |
| --- | --- | --- | --- |
| takes the first option: the opponent, one creature | 10 and 10 | 0 | 0 |
| attacks the opponent with everything | 10 and 10 | 0 | 17 |
| attacks the last target with everything | 10 and 11 | 10 | 17 |
| attacks a planeswalker if the fact says that it can be killed, with everything | 1 and 1 | 8 | 17 |

- The first three gain nothing if `today` is as in 050.
- **With help, the fact gives away which target is right in `take` and `player`.** A pilot that only follows it passes R6, but R8 stops it, because in 8 of the 10 wins a planeswalker could be killed too. So R6 with help shows that the pilot uses the fact, not that it worked it out. That is what help is for. In plain it has to work it out.

### The run

As in 050: temperature 0.3, at most three replies to a question, one format after the other, old before new, and the next sample starts with the other format. If a question gets no usable answer, the decision has none.

One sample is 174 decisions in each format: 174 questions in `today` and 290 in `target`. With 5 samples that is **1,740 decisions with 2,320 questions**. At the speed of 12B in 050 that is about 4 to 5 hours.

**The report** starts with the model and the samples. Then come the four tables of 050 with these two columns, and one more table with a row for each of these, for each sample and mode:

- questions asked, and questions per decision
- `take`, `player` and `win`: chose a planeswalker first
- `take` and `player`: the right kind of target first, but nothing sent

Then the lines for the marks and verdicts as in 050, and:

    This counts choices. It does not show whether more games are won.
    With help, the question for the target says which planeswalker can be killed.

**When things go wrong.** As in 050: no model, a bad `--samples` or `--out`, a server that stops, Ctrl-C, or a saved case that is not as expected. An unfinished run gives no verdicts.

**What follows.** If `target` passes with help, the next spec may put it into games with help for 12B, and measure whether more games are won. If it passes only plain, only plain games may get it. If it does not pass, nothing goes into games, and the result is written down.

**Other files.** `Makefile`: the new script. `tools/jobs.py`: `_TOOLS` names it, so that no benchmark starts beside it. `docs/ARCHITECTURE.md`, `tests/prompts/README.md`: what it does and reads. `specs/README.md`: the result, whatever it is.

About 200 lines without tests, in three code files and the `Makefile`.

## 5. Acceptance criteria

With a stand-in for the model, but for the last one.

- **AC-1** There are 174 cases, in the order of `walkers.cases()`, with its names, labels, modes and `new`. 60 are new. The prompt and menu of `today` are the same as there, word for word.
  Check: tests/test_target_first.py::TargetFirst.test_samples
- **AC-2** For the 114 old cases, all questions of `target` are those of `tools/steps.py`, word for word. For the new ones, the first question lists the opponent and each planeswalker on the menu, with the facts of 034 only with help.
  Check: tests/test_target_first.py::TargetFirst.test_questions
- **AC-3** The two answers of `target` become the right attack: for one planeswalker, for two, for the opponent and for no creature. If one question has no usable answer, there is no attack, and for `win` that counts as thrown away.
  Check: tests/test_target_first.py::TargetFirst.test_answers
- **AC-4** The reason and the plan that count for another target are those of the first question in `target`, and of the only one in `today`.
  Check: tests/test_target_first.py::TargetFirst.test_other_target
- **AC-5** The marks and verdicts are those of 050: `target` passes with exactly 4 cases gained in each sample. It fails with 3 in one of them, and with any one of R3, R4, R5, R7 or R8 broken. With fewer than 4 wrong in `today`, R6 cannot be judged and `target` does not pass.
  Check: tests/test_target_first.py::TargetFirst.test_verdicts
- **AC-6** The four stand-ins of the table in section 4 give its numbers, and none of them passes when `today` is wrong in 10 of 20 and throws away no win.
  Check: tests/test_target_first.py::TargetFirst.test_no_cheap_pass
- **AC-7** The report has the four tables, the table of the questions, the marks, the verdicts and the two closing lines.
  Check: tests/test_target_first.py::TargetFirst.test_report
- **AC-8** 5 samples are 1,740 decisions and 2,320 questions, and each sample starts with the other format.
  Check: tests/test_target_first.py::TargetFirst.test_order
- **AC-9** When the server stops, the report covers the answers so far, gives no verdict, and the command exits with 1. A broken case stops it before the model is called. An `--out` file that exists is not changed.
  Check: tests/test_target_first.py::TargetFirst.test_errors
- **AC-10** For the same rows, `tools/walkers.py` gives the same report as before this spec.
  Check: tests/test_walkers.py::Walkers.test_report
- **AC-11** A run of the new tool holds back a benchmark, as the other tools do.
  Check: tests/test_jobs.py::Games.test_processes
- **AC-12** Both ways are measured with 12B.
  Check: manual: when no benchmark or other test is running, load Gemma 3 12B with 16,384 tokens and run `python3 tools/target_first.py --model google/gemma-3-12b --out games/target-057-12b.jsonl` once. Show the owner the report and add it to `specs/README.md`. Read the first answers of `target` with help for the 20 `take` and 20 `player` cases in sample 1, and say how many name the fact and how many follow it.

## 6. Context files

- `tools/steps.py`: `_case`, `target_prompt`, `creatures_prompt` and `ask`.
- `tools/walkers.py`: `cases`, `counts`, `_others`, `_table`, `_sample_marks`, `_marks` and `main`.
- `specs/050-how-planeswalkers-work.md`: the samples, the marks and why they are as they are.
- `specs/README.md`: the results of 034 and 050.
- `tests/test_walkers.py` and `tests/test_steps.py`: the stand-ins.

## 7. Open questions

1. **Is a pass with 12B enough?** In 050 a way needed one of the two models to pass and the other not to get worse. Here only 12B is asked. In 034, `target` with help broke nothing with 4B and gained too little, on the old attacks. Suggestion: yes, but only for 12B. A spec that puts it into games for every model needs a run with 4B first.
2. **Should both modes be asked?** Without plain, the run takes half the time. But only plain shows whether 12B finds the right target without the fact. Suggestion: both, as in 050.
3. **Which reason counts for "names another target" in `target`?** The first belongs to the choice of the target. The second is written after that is settled, so it would nearly always agree. Suggestion: the first. It decides no mark.
