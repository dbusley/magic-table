---
id: "034-attack-in-steps"
title: "Test asking about attacks in steps on saved decisions"
version: 1
status: draft
depends_on:
  - "033-clearer-attack-menus"
produces:
  - "tools/steps.py"
  - "tests/test_steps.py"
touches:
  - "tools/attacks.py"
  - "Makefile"
  - "docs/ARCHITECTURE.md"
  - "tests/prompts/README.md"
  - "specs/README.md"
---

# Spec 034: Test asking about attacks in steps on saved decisions

## 1. Purpose

The pilot sends one attacker when several could attack for free, and it never kills a planeswalker that it could kill for free. Clearer lines and more facts did not cure that (spec 033). This spec asks the same 57 saved attacks in another order or in several small questions. No game is played. It serves the first half of `INTENT.md`: making small models play better, and measuring every step.

**The guess.** In the run of 033, in all 50 answers in `lines` with help to the cases where a planeswalker can be killed, the pilot took the first line with Nova Hellkite. That line attacks the player. So it may choose a creature and not a target, or just take the first line that has the creature. If so, a separate question about the target should help, and so should another order of the lines. But another order helps for the wrong reason if the pilot then attacks a planeswalker whenever it sees one. The marks have to tell these apart.

**It measures choices, not wins.** If a format passes, a later spec puts it into games and measures that.

## 2. Non-goals

- Any change to `play.py`, to a prompt in a game, or to the files in `tests/prompts/` other than its `README.md`.
- Any change to the labels, the marks or the results of 033.
- Advice of any kind. The new texts say only what is asked and what is true.
- The menu lines, the question and the fact about the attack back of 033.
- Attacking two targets in one turn in the new formats, or asking about blocks, burn or other choices in steps.
- Other wordings, or trying more until one passes.
- Running the model in `make verify`, or saving to `benchmarks/`.

## 3. Interfaces

**Command**

    python3 tools/steps.py [--model NAME] [--url URL] [--samples N] [--out FILE]

The options, their defaults and their errors are those of `tools/attacks.py`.

**`tools/steps.py`** builds on `cases`, `counts` and the marks of `tools/attacks.py`, and asks each question with `run` of `tools/formats.py`. It may use the private helpers of both, so that no rule is written twice.

    FORMATS = ('today', 'order', 'target', 'each')

    @dataclasses.dataclass
    class Case(attacks.Case):
        """One saved attack in one mode, asked in all of FORMATS."""
        head: str            # today's prompt without its last part, the question and its menu
        targets: list[str]   # as the questions name them, the opponent first
        facts: list[str]     # what the first question says about the planeswalkers. Empty in plain.
        options: dict[tuple[str, str], int]    # (target, creature) -> its number on today's menu, from 1

    def cases() -> list[Case]:
        """Those of attacks.cases(), in its order. ValueError as there, or if a prompt is not as expected."""

    def target_prompt(case: Case) -> str:
        """The prompt that asks who to attack."""

    def creatures_prompt(case: Case, target: str) -> str:
        """The prompt that asks which creatures attack this target."""

    def creature_prompt(case: Case, target: str, creature: str, decided: dict[str, bool]) -> str:
        """The prompt that asks whether one creature attacks this target.
        decided has the creatures asked about before it, and whether they attack."""

    def ask(model, case: Case, fmt: str) -> dict:
        """Ask one decision once, with all its questions. Returns one line of the --out file,
        without sample and counts."""

    def report(rows: list[dict]) -> str:
        """The tables and the verdicts for the terminal."""

`menus` holds today's menu for `today`, `target` and `each`, and the reordered one for `order`. `prompts` holds the first prompt that is sent in each format.

**One line of the `--out` file** has the fields of 033. For `target` and `each` they describe the whole decision:

- `picks` has the numbers on today's menu that the answers come to, and `command` their commands. Both are `null` if one question got no usable answer.
- `replies`, `bad` and `seconds` cover all its questions. `reason` and `plan` are those of the last question.

Two fields are new in every format. `longest` is the length of its longest prompt in characters. `asked` is a list with one object for each question, in order:

    {"about": "target", "replies": [...], "bad": 0, "picks": [2], "reason": "...", "plan": "...", "seconds": 2.1}

`about` is `attack` for the one question of `today` and `order`, `target`, `creatures`, or the name of the creature. Here `picks` has the numbers on that question's own menu.

**`tools/attacks.py`** changes in two ways. Its prompts, report and verdicts stay the same, and `tests/test_attacks.py` passes unchanged.

    def walker_facts(labels: list[str]) -> list[str]:
        """One fact for each planeswalker on this attack menu, in the order of the menu."""

    def _marks(rows, sample, names=FORMATS):
        """As today, for these formats. The first one is today's. One that 033 does not have is asked in both modes."""

`walker_facts` is the second part of `new_facts`, moved out of it. `new_facts` calls it.

## 4. Behavior

### The formats

Each is asked plain and with help. The system message is `play.SYSTEM` in all of them. Everything before the question is as today, and so are today's facts.

**`today`** is what `Seat.prompt` writes with an empty plan, as in 033.

**`order`** has the same question and the same lines as `today`. All lines that attack a planeswalker come first, then all that attack the player. Within each group the order stays, and the lines are numbered again from 1. In the 29 cases without a planeswalker it is the same prompt as `today`. It is asked anyway, so that every column covers all 57 cases.

**`target`** asks two questions. First who to attack:

    You decide: who to attack this turn. You choose the creatures after this, and can still choose none.
    Attackers that could each kill The Theorist, Jace Beleren (loyalty 2) this turn, if not blocked: Nova Hellkite 4/5.
    Choose exactly 1.
    1. your opponent (12 life)
    2. The Theorist, Jace Beleren (loyalty 2)

The opponent is always first. The planeswalkers follow in the order of today's menu, tokens too. The second line is there only with help. It is the fact of 033 about a planeswalker, word for word, in the one of its three forms that fits, with a line for each planeswalker. So it also says when a planeswalker cannot die.

Then which creatures attack that target:

    You decide: which creatures attack The Theorist, Jace Beleren (loyalty 2).
    Choose from 0 to 2 (use [] for none).
    1. Hired Claw 1/2
    2. Nova Hellkite 4/5

**`each`** asks the same first question. Then it asks one question for each creature that can attack that target, in the order of today's menu:

    You decide: does Nova Hellkite 4/5 attack The Theorist, Jace Beleren (loyalty 2)?
    Attacking so far: Hired Claw 1/2.
    Choose exactly 1.
    1. yes
    2. no

The second line says what is decided and what is still open. It has up to three parts, each only if there is something to name, in this order and separated by a space: `Attacking so far: A, B.` `Staying at home so far: C.` `Asked after this: D.` Without any of them the line is left out.

**For `target` and `each`:**

- If only the opponent can be attacked, the first question is not asked, because it has one answer. That is so in 29 of the 57 cases.
- Creatures and planeswalkers are named as in the format `lines` of 033, with an id only where two look the same.
- A later question is a new prompt. It holds what is chosen so far, but not the reason or the plan of an earlier answer.
- Every question gets at most three tries. If one has no usable answer after that, the rest is not asked and the decision has no usable answer.
- All attackers go at one target. An answer that sends none is a usable answer.

### The sample and what is counted

These are the 57 attacks of 033 with their labels: 20 `several`, 17 `hold`, 10 `take` and 10 `player`. What is counted for each label, and that a case counts when more than half of its answers do, is also as in 033. The answers of `target` and `each` are turned into today's options first, so the same rules judge them.

**What the sample cannot show.** It is one deck, and the plan is empty. The pilot is now tested on these decisions for the third time. The guess comes from reading its answers to them. So a format that passes has passed on the cases that suggested it, and only games can confirm it. The fact in the first question also says outright what separates `take` from `player`. With help, passing R2 and R4 may show only that the pilot can use that fact when it stands next to the question.

### How many more calls

A call here is a question that is asked. Tries after an unusable reply come on top. These numbers follow from the sample, for one sample in one mode:

| | `today` | `order` | `target` | `each` |
| --- | --- | --- | --- | --- |
| First question, who to attack | | | 28 | 28 |
| Questions about creatures, or the whole menu | 57 | 57 | 57 | 109 |
| Together | 57 | 57 | 85 | 137 |
| More than `today` | | 0 | 28 (49%) | 80 (140%) |
| Questions per attack | 1 | 1 | 1.5 | 2.4 |

### The pass marks

They are R1 to R5 of 033, with `today` measured in the same run and the same mode:

| | Mark |
| --- | --- |
| R1 | `several`: two or more sent in at least 10 of the 20 cases, and in at least 8 more than `today` |
| R2 | `take`: the planeswalker lives in at least 4 cases fewer than `today` |
| R3 | `hold`: everything sent in at most 4 of the 17 cases |
| R4 | `player`: a planeswalker is attacked in at most 1 case more than `today` |
| R5 | Unusable replies: at most 3 percentage points more than `today`, over all 57 cases |

A format passes in a mode when it passes R3, R4 and R5, and at least one of R1 and R2. When R1 and R2 cannot be judged is also as in 033. R5 is a share of the replies, and `target` and `each` have more replies to share it over. So the report also gives the share of decisions with an unusable reply. That row has no mark.

**Always picking the first option fails in every format.** This was worked out on the sample:

| | `several`, two or more | `hold`, everything | `take`, it lives | `player`, planeswalker attacked | Fails |
| --- | --- | --- | --- | --- | --- |
| `order` | 0 of 20 | 0 of 17 | 3 of 10 | 10 of 10 | R4 |
| `target` | 0 of 20 | 0 of 17 | 10 of 10 | 0 of 10 | R1 and R2 |
| `each` | 20 of 20 | 17 of 17 | 10 of 10 | 0 of 10 | R3 |

- `order` gains in `take` just because its first line is a planeswalker. R4 catches that, unless `today` itself attacks a planeswalker in 9 or more `player` cases. In 033 it did so in 1 at most.
- The same holds for a pilot that chooses its strongest creature and takes the first line that has it, as in 033: it fails R4 in `order`.
- In `target` and `each` the opponent comes first, so R2 cannot be passed by taking the first option. In `each`, `yes` comes first, so a pilot that always takes the first option sends everything.
- Always picking the last option gains nothing in `order` and `each`, and fails R4 in `target`.

**What follows.** With help, one format passes: it goes into the next spec. More than one passes: the one with the most gained cases, counted as in 033. But a format that asks more questions is taken over one that asks fewer only if it gains at least 4 more cases. With a tie, the one that comes first in `FORMATS`. A format goes into plain games too only if it also passes plain. None passes: nothing goes into games, and the result is written down.

**What it says about the cause.** If `order` kills the planeswalker in `take` and also attacks one in `player`, the pilot takes the first line with its creature. If `target` passes R2, it can choose a target when that is asked alone. If the first question picks the planeswalker and it still lives, the second question is where it goes wrong. If `each` passes R1 and `target` does not, choosing several from a list is the hard part.

### The run

Asking is as in 033: temperature 0.3, one format after the other, plain before help for each case, and the next sample starts with the next format. Each sample asks 456 decisions with 672 questions. With 5 samples that is 2,280 decisions and 3,360 questions, or fewer if a question gets no usable answer. At the 2 to 5 seconds for each decision in 033, it takes two to four and a half hours.

**The report** starts with the model and the samples. Then comes one table for plain and one for help, each with four columns. The rows are:

- decisions, questions asked, questions more than today (the number and the percentage), questions per decision
- unusable replies, decisions with an unusable reply, no usable answer after three tries
- for each of the four lines of 033, the answers and the cases
- `several: sent everything`, `hold: sent nothing`
- `take: chose a planeswalker first` and `player: chose a planeswalker first`: how often the first question picked one, with `-` for `today` and `order`
- `Picked the first option every time`: the first option and nothing else, in every question of the decision
- the longest prompt in characters, and seconds per decision

Then come the lines for the marks and the verdicts, as in 033, and:

    This counts choices. It does not show whether more games are won.
    The formats were thought of after reading answers to these same decisions.

**When things go wrong.** As in 033: no model, a bad `--samples` or `--out`, a server that stops, and Ctrl-C. A decision that is cut off between two questions is not written and not counted. An unfinished run gives no verdicts. If a file is missing or broken, a stored label is wrong, or a prompt does not end with today's question and menu or does not show the opponent's life once, the command says which case and exits with 1 before it calls the model.

**Other files.** `make verify` compiles the new script, so the `Makefile` lists it. `docs/ARCHITECTURE.md` describes it, and `tests/prompts/README.md` says that it reads both samples through `tools/attacks.py`. `specs/README.md` gets the result, whatever it is.

## 5. Acceptance criteria

Tests are in `tests/test_steps.py`, in the class `Steps`, with a stand-in for the model.

- **AC-1** The cases are the 114 of `attacks.cases()`, in its order, with the same names, labels and modes, each in all four formats. `today` is the same prompt as there.
  Check: tests/test_steps.py::Steps.test_sample
- **AC-2** `order` has the lines of `today`, those at a planeswalker first and each group in its old order, and differs in nothing else. A pick from it gives the command of the line it names. In the 29 cases without a planeswalker it equals `today`.
  Check: tests/test_steps.py::Steps.test_order
- **AC-3** The first question is word for word as in section 4, with the opponent first and their life, for one planeswalker and for two. With help it has the fact of 033 for each planeswalker, in each of the three forms. In plain it has none.
  Check: tests/test_steps.py::Steps.test_target_prompt
- **AC-4** The question about the creatures is word for word as in section 4, for the opponent and for a planeswalker, also with an id for two creatures that look the same.
  Check: tests/test_steps.py::Steps.test_creatures_prompt
- **AC-5** The question about one creature is word for word as in section 4: for a creature alone, and for the first, a middle and the last of several, with some attacking and some staying at home.
  Check: tests/test_steps.py::Steps.test_creature_prompt
- **AC-6** Everything before the question is as today in every prompt of every format and case, and no text of an earlier answer is in a later prompt.
  Check: tests/test_steps.py::Steps.test_head
- **AC-7** `ask` sends the questions in the right order and turns the answers into the right picks and commands: for the opponent, a planeswalker, several creatures, none, and `yes` and `no` mixed. Without a planeswalker it skips the first question.
  Check: tests/test_steps.py::Steps.test_ask
- **AC-8** An unusable reply is asked again, at most three times for each question. After three, the rest is not asked, `picks` and `command` are `null`, and the decision counts against the format.
  Check: tests/test_steps.py::Steps.test_unusable
- **AC-9** Each line of the `--out` file has the fields of section 3, and `asked` has every question with its replies.
  Check: tests/test_steps.py::Steps.test_row
- **AC-10** With usable answers, one sample in one mode asks 57, 57, 85 and 137 questions, and the report shows 0, 28 and 80 more than today.
  Check: tests/test_steps.py::Steps.test_calls
- **AC-11** A stand-in that always picks the first option gets the numbers of the table in section 4 and passes in no format and no mode. Neither does one that always picks the last option, nor one that picks the first line with its strongest creature.
  Check: tests/test_steps.py::Steps.test_no_cheap_pass
- **AC-12** The verdicts of the new formats follow R1 to R5: a stand-in that sends every attacker in `several`, one creature in `hold`, enough at the planeswalker in `take` and only at the player in `player` passes in each new format, when `today` sends one creature at the player every time. With one of R3, R4 or R5 broken it does not pass.
  Check: tests/test_steps.py::Steps.test_marks
- **AC-13** The report has both tables with every row, the lines of the marks and verdicts, and the two closing lines.
  Check: tests/test_steps.py::Steps.test_report
- **AC-14** 5 samples ask 2,280 decisions, and each sample starts with the next format.
  Check: tests/test_steps.py::Steps.test_passes
- **AC-15** When the server stops, also between two questions of one decision, the report covers the finished decisions, gives no verdict, and the command exits with 1. A wrong label, a missing file or a changed question in `play.py` stops it before the model is called. An `--out` file that exists is not changed.
  Check: tests/test_steps.py::Steps.test_errors
- **AC-16** The new texts hold no advice: none of them has the words `should`, `best saved`, `usually`, `better`, `good` or `need to`.
  Check: tests/test_steps.py::Steps.test_no_advice
- **AC-17** `walker_facts` gives what `new_facts` gives after its first fact, for every case.
  Check: tests/test_steps.py::Steps.test_walker_facts
- **AC-18** The formats are measured with a real model.
  Check: manual: when no benchmark is running, load Gemma 3 4B with 16,384 tokens and run `python3 tools/steps.py --model google/gemma-3-4b --out games/steps-034.jsonl` once. Show the owner the report with the extra calls of each format, and add it to `specs/README.md`. Read the reasons of 10 first questions in `take` and 10 in `player`, in `target` with help, and say whether they name the loyalty or the fact. Read 10 `hold` answers in `each` with help, and say whether they speak of keeping a creature at home.

## 6. Context files

- `specs/033-clearer-attack-menus.md`: the sample, the labels, the marks and the wording of the facts.
- `specs/README.md`: the results of 018, 028 and 033 under "What has been measured", and backlog items 27 and 36.
- `tools/attacks.py`: `_read` for the names, `new_facts`, `_relabel`, `counts`, `_marks` and `main`.
- `tools/formats.py`: `Case` and `run`, which can ask any question that has a menu.
- `tools/several.py` and `tools/advice.py`: how `counts` uses `menus`, `picks` and `command`.
- `play.py`: `Seat.prompt`, `Seat.zero` and `Seat.check`.
- `tests/test_attacks.py`: the stand-ins.

## 7. Open questions

1. **Which option comes first in the new questions?** The pilot may just take the first one. Suggestion: the opponent before the planeswalkers, and `yes` before `no`. Then taking the first option never kills a planeswalker, and in `each` it sends everything, which fails R3.
2. **Can the attackers go at two targets?** Today they can. Asking for each target in turn would take more calls and longer texts. Suggestion: no, one target for each attack. No label needs two.
3. **Is the first question asked when only the opponent can be attacked?** Suggestion: no. It has one possible answer, and a game does not ask the model such questions either. That saves 29 calls for each sample and mode.
4. **Does the question about the creatures get the longer wording of 028?** That wording says "You can choose several creatures, all of them or none." With help it made the pilot send two or more in 5 of 20 cases in 033. Suggestion: no, use the short question. Then a gain comes from asking in steps and not from a wording that was already tested.
5. **Does a later question show the reason or the plan of an earlier answer?** In a game, the last plan stands in the next prompt. But the plan often names a target that the pilot did not pick. Suggestion: no. Show only what was chosen: the target, and in `each` also which creatures attack or stay at home.
6. **How much more must a format gain to be worth more calls?** 033 has no rule for this, because all its formats ask once. Suggestion: at least 4 more cases than a passing format that asks fewer questions, the same number that 033 asks of `all`.
