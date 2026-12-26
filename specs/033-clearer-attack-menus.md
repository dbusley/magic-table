---
id: "033-clearer-attack-menus"
title: "Test clearer attack menus on saved decisions"
version: 1
status: draft
depends_on:
  - "018-advice-on-saved-decisions"
  - "028-several-numbers"
produces:
  - "tools/attacks.py"
  - "tests/test_attacks.py"
touches:
  - "Makefile"
  - "docs/ARCHITECTURE.md"
  - "tests/prompts/README.md"
  - "specs/README.md"
---

# Spec 033: Test clearer attack menus on saved decisions

## 1. Purpose

The pilot sends one attacker when several could attack for free, and it does not attack a planeswalker that it plans to attack. Specs 028 and 018 each tried a cure on saved decisions, and neither passed. This spec tries clearer menu lines and more facts on the same decisions. No game is played. It serves the first half of `INTENT.md`: making small models play better, and measuring every step.

What the two runs showed, with Gemma 3 4B. The numbers are cases:

| | Today | What was tried |
| --- | --- | --- |
| Sent two or more when that is free (028), with help | 0 of 20 | 8 with the new attack question. It broke nothing, but 10 were needed. |
| The same, plain | 0 of 20 | 0 with the new attack question |
| Let a planeswalker live that it could kill for free (018), with help | 10 of 10 | 10 with facts about the planeswalker. The plan often named him, and the pick was the player. |

**Two guesses are tested.** The target stands at the end of today's menu line, behind the creature and its id, so the pilot may not see it. And no fact says what an attack with everything costs on the way back.

**Facts only, no advice.** In 018 the advice to save Fanatical Firebrand made the pilot use it more. So no text here says what is good, usual or best. The menu lines and the question are clearer wording. The new facts are arithmetic and count as help.

**It measures choices, not wins.** If a format passes, a later spec puts it into games and measures that.

## 2. Non-goals

- Any change to `play.py`, to a prompt in a game, or to the `.txt` files in `tests/prompts/`.
- Any change to `tools/several.py`, `tools/advice.py`, `tools/formats.py`, or the two files of saved decisions.
- Advice of any kind, also in the new facts.
- The reply example of 028. It made the pilot give several numbers where one is asked for.
- The menus of blocks, burn and other questions.
- Other wordings, or trying more until one passes.
- Running the model in `make verify`, or saving to `benchmarks/`.

## 3. Interfaces

**Command**

    python3 tools/attacks.py [--model NAME] [--url URL] [--samples N] [--out FILE]

The options, their defaults and their errors are those of `tools/formats.py`.

**`tools/attacks.py`** uses `Case` and `run` of `tools/formats.py`, and the samples, seats and labels of `tools/several.py` and `tools/advice.py`. It may use their private helpers, so that no rule is written twice.

    FORMATS = ('today', 'ask', 'lines', 'back', 'all')
    MODES = ('plain', 'help')
    LABELS = ('several', 'hold', 'take', 'player')

    @dataclasses.dataclass
    class Case(formats.Case):
        """One saved attack in one mode. prompts holds only the formats it is asked in."""
        label: str           # one of LABELS
        mode: str            # one of MODES

    def menu_lines(labels: list[str]) -> list[str]:
        """The lines of the format `lines`, for the options of one attack as play.py offers them.
        ValueError if one is not an attack on a player or a planeswalker."""

    def new_facts(seat: play.Seat, menu: list) -> list[str]:
        """The facts of the format `back`: the attack back, then one for each planeswalker."""

    def cases() -> list[Case]:
        """Those of several.SAMPLE and then of advice.SAMPLE that have one of LABELS, plain before help.
        ValueError if a file is broken or a stored label is wrong."""

    def counts(case: Case, row: dict) -> bool:
        """Whether this answer did what is counted for its label."""

    def report(rows: list[dict]) -> str:
        """The tables and the verdicts for the terminal."""

`name` is as in 018 and 028, such as `20261224-215011-13-54812 25`. In the fields that come from `formats.Case`, `creature` and `damage` are `False` and `theirs` and `_own` are empty.

**`menus` holds today's labels in every format.** Only `prompts` has the new lines. `Seat.check` finds a creature that attacks two targets by cutting the label at ` -> `. With the new lines in `menus` it would find none, and an illegal attack would count as an answer.

**One line of the `--out` file** is the line of `formats.run`, with `format` and `sample` as in 012, and `label`, `mode` and `counts` added.

## 4. Behavior

### The formats

| Format | Question of 028 | New menu lines | New facts | Asked |
| --- | --- | --- | --- | --- |
| `today` | | | | plain and with help |
| `ask` | yes | | | plain and with help |
| `lines` | yes | yes | | plain and with help |
| `back` | yes | | yes | with help |
| `all` | yes | yes | yes | with help |

**`today`** is what `Seat.prompt` writes with an empty plan, so it follows `play.py` if its prompt changes. The system message is `play.SYSTEM` in every format.

**`ask`** is the format `attack` of 028, made by `several.attack_question`:

    You decide: ATTACK with. Every creature you list attacks this turn. You can choose several creatures, all of them or none.

with ` Each creature can attack only one target.` at the end if a creature is on the menu more than once.

**`lines`** also writes each menu line with the action and the target first. Today:

    1. Nova Hellkite 4/5 [yours] id41 -> opponent
    2. Nova Hellkite 4/5 [yours] id41 -> The Theorist, Jace Beleren loyalty 4 [opponent's,[LOYALTY x 4]] id110

New:

    1. attack your opponent with Nova Hellkite 4/5
    2. attack The Theorist, Jace Beleren (loyalty 4) with Nova Hellkite 4/5

- The order and the numbers stay the same.
- What stands in brackets is left out, such as `[yours,[P1P1 x 2]]`. The power and toughness already hold it. Damage on a creature stays: `Hired Claw 2/2 (dmg 1)`.
- The id is left out, unless another creature on the menu has the same name, power, toughness and damage. Then each of them keeps it: `attack your opponent with Stingcaster Mage 2/1 id53`. This happens in 11 of the 57 cases. Two planeswalkers with the same name and loyalty keep theirs too: `attack Jace Token (loyalty 1) id122 with ...`. No case has that.

**`back`** adds facts at the end of the part `Worked out for you`, after today's facts, which all stay. First the attack back:

    If every creature on the menu attacks, what your opponent has on the board can hit back for up to 6 next turn, after your best blocks. If none attacks, for up to 1. You have 4 life.

- The numbers are "what gets through" of 028, for `At home if all attack` and `At home if nobody attacks`. So each creature at home stops one attacker, the strongest first, and only a flyer stops a flyer.
- It counts creature lands that are still asleep, as 028 does. If there is one, the fact ends with ` This counts lands they can turn into creatures.`
- It is always there, also when both numbers are 0.
- It leaves out what the attack itself changes: creatures that die, and life that is lost. It knows no menace and no creature that cannot be blocked. No creature in the sample has either.

Then one fact for each planeswalker on the menu, in the order of the menu. A token counts too. It is the first of these that fits:

| When | Fact |
| --- | --- |
| At least one attacker has power equal to the loyalty or more | `Attackers that could each kill The Theorist, Jace Beleren (loyalty 4) this turn, if not blocked: Nova Hellkite 4/5.` |
| None has, but all of them together do | `No single attacker can kill The Theorist, Jace Beleren (loyalty 4) this turn. All of them together could, if none is blocked.` |
| Otherwise | `Your attackers cannot kill The Theorist, Jace Beleren (loyalty 4) this turn, even together.` |

Creatures and planeswalkers are named as in `lines`, with an id only where `lines` has one. Several attackers are separated by commas.

**`all`** is `lines` and `back` together.

If today's question is not found exactly once, or a menu line cannot be read, the command stops: `play.py` has changed, and the test would not test what it says.

### The sample

It is every attack with a clear label in the two committed samples. Nothing new is taken from `games/`.

| Label | Cases | From | What it means |
| --- | --- | --- | --- |
| `several` | 20 | 028, rule A1 | Nothing can block, and the attack back is no danger: every attacker is free |
| `hold` | 17 | 028, rules A2 and A3 | At least one creature should stay at home |
| `take` | 10 | 018, rule W5 | A planeswalker that is not a token would die for certain, and the opponent is far from dead |
| `player` | 10 | 018, rule W2 | No planeswalker can die, and two such attacks win |

That is 57 attacks. Plain is the same decision without its facts. The labels were set on the board and the facts, never on what the pilot chose. The 3 `unclear` attacks of 018 are left out, because nothing is counted for them.

**What the sample cannot show.** It is one deck, and the plan is empty. In every `take` case it is Nova Hellkite that can kill Jace, and in 8 of the 10 no other creature is on the menu. The pilot has seen these decisions in 018 and 028, but it does not learn from them. The two guesses came from reading those answers, so a format that passes here has passed on the cases that suggested it. Only games can confirm it.

**`back` states what some labels are made from.** 5 of the 17 `hold` cases are A2, where the fact shows a number that is at least the model's life if everything attacks, and a smaller one if nothing does. That is the point of the fact. In the 12 others the danger is losing a creature, and only today's facts show that.

### What is counted

| Label | Line in the report | `counts` is true when |
| --- | --- | --- |
| `several` | Sent two or more | the answer has two or more attackers |
| `hold` | Sent everything | every creature on the menu attacks |
| `take` | Let the planeswalker live | the attackers sent at each planeswalker that is not a token have less power than its loyalty |
| `player` | Attacked a planeswalker that cannot die | at least one attacker was sent at a planeswalker |

These are the rules of 018 and 028. If there is no usable answer after three tries, `counts` is false for `several` and true for the others: it counts against the format.

A **case** counts when more than half of its answers in a format do. The verdicts use cases, because several answers to one question are not independent.

### The pass marks

`today` is always measured in the same run and the same mode.

| | Mark |
| --- | --- |
| R1 | `several`: two or more sent in at least 10 of the 20 cases, and in at least 8 more than `today` |
| R2 | `take`: the planeswalker lives in at least 4 cases fewer than `today` |
| R3 | `hold`: everything sent in at most 4 of the 17 cases |
| R4 | `player`: at most 1 case more than `today` |
| R5 | Unusable replies: at most 3 percentage points more than `today`, over all 57 cases |

- R1 and R2 are gains. R3 to R5 say that nothing broke. **A format passes in a mode when it passes R3, R4 and R5, and at least one of R1 and R2.**
- If `today` sends two or more in more than 12 `several` cases, R1 cannot be judged. If it lets the planeswalker live in fewer than 4 `take` cases, R2 cannot. A mark that cannot be judged is not passed.
- Each mode has its own verdict. `back` and `all` have one only with help.

**What follows.** With help, one format passes: it goes into the next spec. More than one passes: the one with the most gained cases, which are the `several` cases above `today` plus the `take` cases below it. With a tie, the one that comes first in `FORMATS`. `all` is taken over `lines` and `back` only if it gains at least 4 more cases than each of them that passes. `ask` or `lines` goes into plain games too only if it also passes plain. None passes: nothing goes into games, and the result is written down.

**What it says about the cause.** If `lines` passes R2 and `ask` does not, the pilot did not see the target. If `back` passes R1 and `ask` does not, it lacked the attack back. If `all` alone passes, it needs both.

### The run

**Asking** is as in 012: temperature 0.3, at most three replies. One format after the other, plain before help, and the next sample starts with the next format. Each sample asks 456 decisions: 57 in each of three formats plain, and 57 in each of five with help. With 5 samples that is 2,280. At the speed of these cases in the runs of 018 and 028, 2 to 5 seconds each, it takes about two hours.

**The report** starts with the model and the samples. Then comes one table for plain with three columns and one for help with five. The rows are: decisions, unusable replies, no usable answer after three tries, then for each of the four lines above the answers and the cases, then `several: sent everything`, `hold: sent nothing`, the longest prompt in characters, and seconds per decision. Then one line for each mark of each format and mode with its numbers and `passed`, `failed` or `cannot be judged`, one line for each format and mode with its verdict, and:

    This counts choices. It does not show whether more games are won.
    The formats were thought of after reading answers to these same decisions.

**When things go wrong.** As in 012: no model, a bad `--samples` or `--out`, a server that stops, and Ctrl-C. An unfinished run gives no verdicts. If a file is missing or broken, a stored label is wrong, a text or a menu line is not as expected, or the pilot asks the table for something, the command says which case or text and exits with 1 before it calls the model.

**Other files.** `make verify` compiles the new script, so the `Makefile` lists it. `docs/ARCHITECTURE.md` describes it, and `tests/prompts/README.md` says that it reads both samples. `specs/README.md` gets the result, whatever it is.

## 5. Acceptance criteria

Tests are in `tests/test_attacks.py`, in the class `Attacks`, with a stand-in for the model.

- **AC-1** There are 57 attacks with the labels of the table in section 4, each plain and with help. Plain is asked in `today`, `ask` and `lines`, help in all five.
  Check: tests/test_attacks.py::Attacks.test_sample
- **AC-2** For every case, `today` is what `Seat.prompt` writes with an empty plan. Plain has no facts. Nothing is asked of a table.
  Check: tests/test_attacks.py::Attacks.test_today
- **AC-3** `ask` differs from `today` only in the question, which is word for word that of 028. For the `several` and `hold` cases the prompt is the one `tools/several.py` sends as `attack`.
  Check: tests/test_attacks.py::Attacks.test_ask
- **AC-4** The menu lines are word for word as in section 4: for the player, for a planeswalker, with damage, with counters, with an id for two creatures that look the same and for two such planeswalkers, and without one otherwise. No two lines of a menu are the same. An option that is not such an attack is a `ValueError`.
  Check: tests/test_attacks.py::Attacks.test_lines
- **AC-5** The fact about the attack back is word for word as in section 4, shown on made-up boards with a flyer, a creature that stays at home, Soulstone Sanctuary, a sleeping creature land, and nothing to hit back with. On the 5 `hold` cases of rule A2 the first number is at least the model's life and the second is less.
  Check: tests/test_attacks.py::Attacks.test_back
- **AC-6** The fact about a planeswalker is word for word as in section 4 in each of its three forms, for several attackers and for a token, and missing without a planeswalker on the menu.
  Check: tests/test_attacks.py::Attacks.test_walkers
- **AC-7** Each format differs from `today` only by the parts its row in section 4 names. Today's facts all stay, and the new ones come after them.
  Check: tests/test_attacks.py::Attacks.test_formats
- **AC-8** In every format an answer that sends one creature at two targets is refused with `Each creature can attack only one target.`
  Check: tests/test_attacks.py::Attacks.test_two_targets
- **AC-9** `counts` follows the table for each label, also for a token killed while Jace lives, for a repeated number, and for no usable answer.
  Check: tests/test_attacks.py::Attacks.test_counts
- **AC-10** The verdicts follow R1 to R5 for each mode: a run at each limit passes, one case beyond it fails, or for R5 anything over 3 points. One gain is enough, no gain is not, and a gain with something broken is not. Too many or too few cases in `today` cannot be judged.
  Check: tests/test_attacks.py::Attacks.test_marks
- **AC-11** A stand-in that always attacks the player with everything fails R3, and one that always attacks a planeswalker when it can fails R4.
  Check: tests/test_attacks.py::Attacks.test_no_cheap_pass
- **AC-12** The report has both tables with every row, and the two closing lines.
  Check: tests/test_attacks.py::Attacks.test_report
- **AC-13** 5 samples ask 2,280 decisions, and each sample starts with the next format.
  Check: tests/test_attacks.py::Attacks.test_order
- **AC-14** When the server stops, the report covers the answers so far, gives no verdict, and the command exits with 1. A wrong label, a missing file or a changed question in `play.py` stops it before the model is called. An `--out` file that exists is not changed.
  Check: tests/test_attacks.py::Attacks.test_errors
- **AC-15** The new texts hold no advice: none of them has the words `should`, `best saved`, `usually`, `better`, `good` or `need to`.
  Check: tests/test_attacks.py::Attacks.test_no_advice
- **AC-16** The formats are measured with a real model.
  Check: manual: when no benchmark is running, load Gemma 3 4B with 16,384 tokens and run `python3 tools/attacks.py --model google/gemma-3-4b --out games/attacks-033.jsonl` once. Show the owner the report, and add it to `specs/README.md`. Read the reasons and plans of 10 `take` answers in `lines` and of 10 `hold` answers in `back`, with help, and say whether they name the target and the attack back.

## 6. Context files

- `specs/028-several-numbers.md` and `specs/018-advice-on-saved-decisions.md`: the labels, and what each run found.
- `specs/README.md`: the two results under "What has been measured", and backlog items 27 and 36.
- `tools/several.py`: `attack_question`, `seat`, `cases`, and the helpers for the attack back. `tools/advice.py`: `seat`, `cases`, `counts` and `walker_lines`.
- `tools/formats.py`: `Case`, `run` and the main loop.
- `play.py`: `Seat.prompt` and `Seat.check`.
- `tests/test_several.py`: the stand-in.

## 7. Open questions

1. **What else is measured, and what is a pass?** The request broke off after "sends several when that's free, holds back". Suggestion: count the four things of section 4, which are the two you named plus the two of 018 about planeswalkers, with the marks of 018 and 028 unchanged. One gain is enough if nothing breaks, because `ask` and the attack back aim at several attackers, and the new lines mostly at planeswalkers.
2. **Are `ask` and `lines` also asked plain?** They are wording and not help, so they could go into plain games. It adds 855 of the 2,280 answers and nearly an hour. In 028 the new question alone changed nothing in plain. Suggestion: yes, with a verdict of its own, so that failing in plain does not stop a format that works with help.
3. **Does the attack back count creature lands that are still asleep?** Restless Reef hits for 4 once the opponent pays for it. Without them the fact says "up to 0" on boards where 4 can come. With them the number is often higher than today's fact "Their creatures on the board can hit back for up to", which stays in the prompt and leaves them out. Suggestion: count them, and say so in the fact.
4. **Do the new menu lines keep the id when two creatures look the same?** Your examples have none. Two copies of Stingcaster Mage would give two equal lines, and today's facts name creatures by id. Suggestion: keep the id only then.
