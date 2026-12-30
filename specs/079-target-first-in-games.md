---
id: "079-target-first-in-games"
title: "A trial in games: ask for the target of an attack first"
version: 1
status: draft
depends_on:
  - "029-same-deals"
  - "034-attack-in-steps"
  - "057-target-first-with-12b"
produces:
  - "tests/test_target_in_games.py"
touches:
  - "play.py"
  - "bench.py"
  - "tests/test_bench.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 079: A trial in games: ask for the target of an attack first

## 1. Purpose

With help, Gemma 4 rarely attacks a planeswalker. In 308 saved games of `red` against `control_lantern` there were 208 attacks in which one attacker had the power to kill one. In 177 of them it sent nothing at any planeswalker.

Nobody knows how often that was wrong, because the attacker may be blocked, or the opponent may be nearly dead. By the strict rule of spec 050 only 11 of these attacks were clear, and it missed all 11. So saved decisions cannot tell whether attacking planeswalkers more often wins more games. Only games can. This serves the first half of `INTENT.md`: making small models play better, and measuring every step.

**This is an exception to spec 057.** There `target` did not pass, and "nothing goes into games". With Gemma 4 it missed one mark by one case. This spec puts it into games behind a switch, for a trial. Games without the switch do not change.

## 2. Non-goals

- Any change to a game without the switch: prompts, menus, help and guardrails stay as they are, word for word.
- The switch in the app, in `app.py`, in `pilot.py` or for the coach. It is for benchmarks.
- Plain games. Without help, `target` made Gemma 4 choose worse.
- New wording. The two questions are those of `tools/steps.py`.
- A question about which creatures stay home. In 12 of those games Gemma 4 attacked with everything after the warning to keep blockers, and died in the next attack. In at most 2 of them would staying home have been enough.
- Blocks, burn, or another way to ask about an attack.

## 3. Interfaces

### `play.py`

    --target-first  with a planeswalker to attack, ask the model for the target first, then for the
                    creatures. A trial, spec 079. Needs a model, and help.

    class Seat:
        def __init__(self, port, key, name, model, show, coach=True, votes=1, target_first=False)

It exits before any game, with these sentences:

| When | What it says |
| --- | --- |
| with `--plain` | `--target-first needs help, so it cannot be used with --plain.` |
| with `--compare` | `--target-first cannot be used with --compare. Play two runs and compare them with bench.py.` |
| no `local` or `cloud` seat | `--target-first needs a model in one of the seats.` |

With a model in both seats, both are asked this way.

### A benchmark file

`schema` stays 1. With the switch, the arm gets one more field:

    "target_first": {"attacks": 130, "walker": 61, "failed": 1}

- `attacks`: how often the two questions were asked in place of one
- `walker`: in how many of them the model chose a planeswalker first
- `failed`: in how many of them one of the two questions got no usable answer

Without the switch the field is missing.

### `bench.py`

The line of an arm with the field has `, target first` after its votes, in the listing and in a comparison. The comparison itself does not change: two runs with one arm each are compared already.

## 4. Behavior

### When it asks

With the switch, for a seat with a model and help, when the question is an attack, the menu that is left after the guardrails has a planeswalker as a target, and the answer is not given automatically. In every other case the model gets today's question.

So an attack without a planeswalker is asked as today. In spec 057 `target` asked those in its own words too. Here only the attacks that the trial is about differ.

### What it asks

1. **Who to attack:** the opponent or one planeswalker, exactly one. With the lines on which attackers could each kill a planeswalker.
2. **Which creatures attack that target:** none to all of those that can.

Both prompts come from `tools/steps.py`, from today's prompt and menu, so they are the ones that spec 057 measured. `play.py` loads that file only with the switch, and before the first game, as it does with `tools/blunders.py`. If it cannot be loaded, the run exits before the first game.

- Each question is asked like any other: `--votes`, the temperature, the retries with their message, and the check of the numbers.
- The plan from last time is the same in both prompts. Afterwards the plan is the one from the second answer.
- The creatures and the target become the numbers on today's menu. The command to the table is the same as if they had been chosen there.
- If the first question gets no usable answer, the second is not asked. If either gets none, the move is today's fallback, no attack, and `failed` and `fallback` go up by 1.
- An attack counts as one decision. The calls and the unusable replies of both questions are added up.

If `tools/steps.py` cannot read a menu or a prompt, that attack is asked as today, and the decisions file has the line `   target first: not asked (REASON)`. It does not count in `attacks`.

### What is written down

The line in the decisions file is today's, with both reasons: `[target: REASON | creatures: REASON]`. With votes, each has its own count in front. The page shows the same text, where it shows reasons today.

### The trial

Two runs, one after the other, from the same commit, on list 3, which no run has used:

    python3 play.py decks/red.txt decks/control_lantern.txt --ada local:google/gemma-4-12b-qat --ben ai --games 200 --deals 3 --save --no-view
    python3 play.py decks/red.txt decks/control_lantern.txt --ada local:google/gemma-4-12b-qat --ben ai --games 200 --deals 3 --save --no-view --target-first
    python3 bench.py FIRST SECOND

At the speed of Gemma 4 so far, 65 minutes for 100 games, that is about four and a half hours. Nothing else uses the model or much of the computer meanwhile. No run is stopped because of its numbers.

**The pass mark, set before the first game:**

| | Mark |
| --- | --- |
| T1 | At least 190 of the 200 deals count |
| T2 | The run with the switch wins more deals than the one without, and `bench.py` says `More than chance` |

- Without T1 there is no verdict.
- **How much it can see.** In two earlier runs on the same 100 deals, 21 deals had another winner. If it is 42 of 200 here, T2 needs 28 against 14, which is 7 points more wins. A true gain of 7 points passes only about half the time, and a smaller one mostly does not. So "does not pass" means "not shown", and not "no gain".
- More attacks at planeswalkers alone are no pass. `walker` only says whether the switch did anything.

**What follows.** If it passes, the next spec makes it part of the help for this model. If it does not, nothing changes in normal games, and a later spec takes the switch out. The result is written down in either case.

### Other files

`README.md`: the option, and that it is a trial. `docs/ARCHITECTURE.md`: the option, the field, and that `play.py` loads `tools/steps.py` with it. `specs/README.md`: the counts of section 1, and the result.

## 5. Acceptance criteria

With a stand-in for the model and the table, but for the last one.

- **AC-1** For each attack with help and a planeswalker of `tools/target_first.py`, the two prompts that a seat with the switch sends are those of `tools/steps.py`, word for word, for the opponent and for each planeswalker as the target.
  Check: tests/test_target_in_games.py::TargetInGames.test_questions
- **AC-2** Without the switch, a seat sends the same prompts and commands as before, for the same attacks. With it, so does every question that is not an attack, every attack without a planeswalker on the menu, a sure win, and a seat without help.
  Check: tests/test_target_in_games.py::TargetInGames.test_all_else_as_today
- **AC-3** The answers become the right command: the opponent, one of two planeswalkers, some of the creatures, one that cannot attack that target, and none.
  Check: tests/test_target_in_games.py::TargetInGames.test_commands
- **AC-4** With 3 votes each question is voted on by itself. A reply that cannot be used is asked again with today's message. Without a usable answer to the first question the second is not asked. Without one to either, no creature attacks.
  Check: tests/test_target_in_games.py::TargetInGames.test_votes_and_failures
- **AC-5** The plan is the same in both prompts, and the second answer's afterwards. One attack is one decision, with the calls and unusable replies of both questions. The decisions file has both reasons.
  Check: tests/test_target_in_games.py::TargetInGames.test_counts_and_log
- **AC-6** A menu or prompt that `tools/steps.py` cannot read is asked as today, with the line in the decisions file. If the file cannot be loaded, no game starts.
  Check: tests/test_target_in_games.py::TargetInGames.test_cannot_read
- **AC-7** The three refusals of section 3 come before any game, with their sentences.
  Check: tests/test_target_in_games.py::TargetInGames.test_refusals
- **AC-8** A saved run has the field with the right numbers, added up over its games, and none without the switch.
  Check: tests/test_target_in_games.py::TargetInGames.test_record
- **AC-9** `bench.py` shows `, target first` in the listing and in a comparison, and compares a run without the switch with one that has it. Old files list as before.
  Check: tests/test_bench.py::Compare.test_target_first
- **AC-10** The trial of section 4 is played once, and its verdict is written down.
  Check: manual: with the owner's yes to the time, load `google/gemma-4-12b-qat` with 16,384 tokens and thinking off, play the two runs, and compare them. Show the owner the comparison and the marks, and add them to `specs/README.md`. Read 20 attacks with the switch in which the model chose a planeswalker, and say in how many the attack killed it.

## 6. Context files

- `play.py`: `Seat.decide`, `prompt`, `check`, `fallback`, `study`, `guard`, `one_game`, `_counter` and `main`.
- `tools/steps.py`: `_case`, `target_prompt`, `creatures_prompt` and `ask`.
- `tools/attacks.py`: `Case`, `walker_facts`.
- `bench.py`: `_arm`, `_line`, `pairs`, `chance` and `compare`.
- `specs/057-target-first-with-12b.md`, and its results in `specs/README.md`.
- `tests/prompts/README.md`: what the saved prompts guard. None of them may change.

About 130 lines of code are expected, in `play.py` and `bench.py`.

## 7. Open questions

1. **May `target` go into games for a trial, although it did not pass its test?** Spec 057 says that nothing goes into games then. Suggestion: yes, only behind the switch, because saved decisions cannot answer the question and games can.
2. **Is a gain that chance cannot explain the right mark, with 200 deals?** It finds a gain of about 7 points half the time. 400 deals would find about 5 points, and take nine hours. Suggestion: 200 deals, one night.
3. **Should attacks without a planeswalker stay as they are today?** In the test, the new wording also made Gemma 4 send everything a little less often there. Suggestion: yes, leave them, so that the result is about one thing only.
4. **What happens to the switch if the trial does not pass?** Suggestion: a later spec takes it out, so that no dead option stays in `play.py`.
