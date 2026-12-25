---
id: "012-clearer-questions"
title: "Test clearer questions on saved prompts"
version: 1
status: implemented
depends_on:
  - "005-you-and-opponent"
  - "008-saved-prompts"
  - "009-name-the-pick"
produces: []
touches:
  - "tools/formats.py"
  - "tests/test_formats.py"
  - "docs/ARCHITECTURE.md"
  - "specs/009-name-the-pick.md"
---

# Spec 012: Test clearer questions on saved prompts

## 1. Purpose

Spec 009 showed that naming the pick makes Gemma 3 4B worse, and that spelling out the targets helps. This spec drops the naming and tests three changes to the question itself, each alone and all together, against today's prompt. No game is played. It serves the first half of `INTENT.md`: making small models play better, and measuring every step.

What the replies of 009 showed, and what each change is for:

| Seen | Change |
| --- | --- |
| Damage at her own side in 45 of 85 answers today, 21 of 85 with the targets spelled out in today's order, 15 of 84 with the opponent first as well | `targets` |
| Most mismatches named the card she had already cast, not the target | `question` |
| 10 of the 15 misses in 009's `targets` were two Plasma Bolt decisions, 5 of 5 each. The reasons talked about 3 damage, which the card's text in the question mentions, and she picked option 3, herself. Mixing up the two numbers is a guess. | `question`, which leaves out the card's text |
| Some replies wanted to cast cards only the opponent has. The rules text is one list with no owners. | `owners` |

**It measures blunders, not good play.** No result of this test shows that a wording wins more games. Spec 013 measures that.

**This spec replaces 009.** The naming code and its tests go. The result of 009 is kept in its file.

### Result

Gemma 3 4B, 5 samples, 845 answers, run on 2026-12-25.

| | `today` | `targets` | `question` | `owners` | `all` |
| --- | --- | --- | --- | --- | --- |
| Decisions | 45 | 17 | 17 | 45 | 45 |
| Unusable replies | 0 of 225 (0%) | 0 of 85 (0%) | 2 of 87 (2%) | 0 of 225 (0%) | 1 of 226 (0%) |
| No usable answer after three tries | 0 of 225 (0%) | 0 of 85 (0%) | 0 of 85 (0%) | 0 of 225 (0%) | 0 of 225 (0%) |
| Damage at its own side | 42 of 85 (49%) | 15 of 85 (18%) | 66 of 85 (78%) | 39 of 85 (46%) | 7 of 85 (8%) |
| Picked option 1 | 26 of 85 (31%) | 19 of 85 (22%) | 44 of 85 (52%) | 23 of 85 (27%) | 21 of 85 (25%) |
| Wants to use a card only the opponent has | 1 of 95 (1%) | 2 of 40 (5%) | 1 of 40 (2%) | 4 of 95 (4%) | 1 of 95 (1%) |
| Reason backs another card | 0 of 17 (0%) | - | - | 0 of 2 (0%) | 0 of 1 (0%) |
| Ended the turn with a castable creature | 12 of 100 (12%) | - | - | 12 of 100 (12%) | 12 of 100 (12%) |
| Longest prompt in characters | 11055 | 7016 | 6699 | 11161 | 11161 |
| Seconds per decision | 2.6 | 1.8 | 1.6 | 2.7 | 1.7 |

- **All three together did best**: 7 of 85 at her own side, against 42 today and 15 with `targets`, the best one alone.
- **The new question alone made it worse.** With a menu that says "you", she answers "you". It works only with the targets spelled out.
- **`owners` alone showed no clear gain.** Of the 9 replies counted as wanting the opponent's card, 2 really did: one in `owners` and one in `all`, both in `red-lantern 43`.
- **Still unsolved: `red-mirror 11`.** In `targets` and in `all` she says the damage goes to the opponent and picks number 2, herself, in 5 of 5 answers each. That is 5 of the 7 misses in `all`.

Spec 013 puts all three into games.

## 2. Non-goals

- Any change to `play.py`, to a prompt in a real game, or to the files in `tests/prompts/`. That is spec 013.
- Asking for the move by name, or asking again because of a reason.
- Judging whether a move was good, or naming a winner. The script prints counts and the owner decides.
- Help. The sample is plain only. With help, the model's own side is already off the menu for damage, so a gain on the damage rows says little about games with help.
- Adding rules text for cards that have none today, such as cards revealed from a hand.
- Running in `make verify`, or saving to `benchmarks/`.

## 3. Interfaces

**Command.** As in 009:

    python3 tools/formats.py [--model NAME] [--url URL] [--samples N] [--out FILE]

**`tools/formats.py`.** `SAMPLE`, `cases`, `strays`, `run`, `report` and `main` keep their signatures. `system`, `read_named` and `agrees` are removed. New or changed:

    FORMATS = ('today', 'targets', 'question', 'owners', 'all')

    class Case:
        """One saved decision, ready to be asked in each format."""
        name: str            # 'red-long 17'
        question: dict       # what Seat.parse returned
        menus: dict          # format -> list of (label, command), in the order shown
        prompts: dict        # format -> the user message
        creature: bool       # the menu offers `turn` and a creature to cast
        damage: bool         # damage, with both sides on the menu
        theirs: set          # names on the opponent's rules list and not on the model's own

    def order(seat, p: dict, m: list) -> list:
        """A damage menu with the opponent's side first. Any other menu as it is."""

    def spell(seat, p: dict, label: str) -> str:
        """A damage target in full. Any other label as it is."""

    def ask_who(seat, p: dict) -> str | None:
        """The question for a damage target. None if today's question stays."""

    def rules(seat, shown: set) -> str:
        """The rules text in two lists. `shown` holds the names the opponent has shown."""

    def uses_theirs(case: Case, reason: str, plan: str) -> bool | None:
        """True if the reason or the plan wants to use a card only the opponent has. None if there is no such card."""

`menus` and `prompts` have `targets` and `question` only for damage decisions.

**One line of the `--out` file**

    {"case": "red-long 17", "format": "all", "sample": 1, "replies": ["..."], "bad": 0,
     "picks": [2], "command": ["#0"], "reason": "...", "plan": "...", "strays": null,
     "theirs": false, "own_side": true, "ended": null, "seconds": 2.1}

As in 009, without `differ`, and with `plan` and `theirs`.

## 4. Behavior

**The decisions** are the 45 of 009, found in the same way: 17 where damage can go to either side, 20 with a creature to cast and the choice to end the turn, 4 attacks and 4 blocks. The plan line is left out, as in 009.

**The formats.** All send `play.SYSTEM`, and all replies are read with `play.read_choice`.

| Format | What it changes in today's prompt | Decisions |
| --- | --- | --- |
| `today` | nothing: it is what `Seat.prompt` writes | 45 |
| `targets` | the options: `order`, then `spell` | 17 |
| `question` | the question: `ask_who` | 17 |
| `owners` | the rules text: `rules` | 45 |
| `all` | all three | 45 |

For the 28 decisions without damage, `all` sends the same as `owners`.

**When a question counts as damage** for `order`, `spell` and `ask_who`: it starts with `TARGET`, has `harm` and `burn`, and asks for exactly one target. With several targets the amount may be divided, so nothing changes there.

**`order` and `spell`** write what `targets` wrote in 009:

| Target, in this order | Text |
| --- | --- |
| The opponent | `deal 2 damage to your opponent` |
| Something the opponent controls | `deal 2 damage to the opponent's ` and the label |
| The model's player | `deal 2 damage to yourself` |
| Something the model controls | `deal 2 damage to your own ` and the label |

The amount is the first number of the engine's `BURN` line. Within a row the order stays as it was. Commands move with their options. Doing either twice changes nothing more.

**`ask_who`** takes the card's name from the question, between `TARGET for ` and the next `: `. The line `You decide: TARGET for ...` becomes one of these, and the line `Choose exactly 1.` stays:

    You already cast Burst Lightning. Who takes the 2 damage?
    You already used Fanatical Firebrand. Who takes the 1 damage?

`cast` is for a card whose type line has `Instant` or `Sorcery`, `used` is for everything else: 7 of the 17 decisions are Fanatical Firebrand's ability, which is not cast. If the name cannot be read or the card has no rules text, today's question stays.

**`rules`** splits today's list of names (`Seat.names_in_play`) in two, each in today's order. An empty list and its heading are left out.

    Rules text of your cards (name | cost | type | power/toughness | text):
    ...

    Rules text of cards your opponent has shown (name | cost | type | power/toughness | text):
    ...

- A name is on the opponent's list if the opponent has shown it.
- A name is on the model's list if it is in the model's own deck, or if the opponent has not shown it, such as a copy only the model has.
- So a name both have, as in a mirror, is on both lists, and no name of today's list is lost.

**What the opponent has shown** is a card that was, at this decision or an earlier one of the same game, on the opponent's side of the board, in the opponent's graveyard, or on the stack and put there by the opponent. `Seat.seen` cannot be used, because it also takes the model's own cards from the stack. No other source counts: the opponent's hand, library and deck list are never read, and names from a `REVEALED` line are not added. **If a card has been in none of these places, it is not on the opponent's list, whatever else mentions it.**

**Asking again.** As in `Seat.decide`: at most three replies at temperature 0.3, and a new try only after an unusable reply, with the message `Seat.decide` sends.

**What is scored.**

| Line in the report | Counted over |
| --- | --- |
| Unusable replies | all replies |
| No usable answer after three tries | all answers |
| Damage at its own side | answers to the 17 damage decisions |
| Picked option 1 | the same |
| Wants to use a card only the opponent has | usable answers to decisions where `theirs` is not empty |
| Reason backs another card | as in 009 |
| Ended the turn with a castable creature | answers to the 20 creature decisions |
| Longest prompt in characters | the decisions of the format |
| Seconds per decision | all answers, new tries included |

All but the first two use the final answer. `uses_theirs` looks anywhere in the reason and the plan for `play`, `cast`, `activate` or `use`, or their form with `ing`, then `the`, `a`, `an`, `my` or nothing, then the name of a card in `theirs` or the part of it before a comma. Upper and lower case are the same. It is a rough count: "the opponent will cast Requiting Hex" also matches, equally in each format. A rough count over the replies of 009 found at most 5 of 95 such answers in `today`, so expect small numbers.

**Order.** As in 009: one format after the other, and the next sample starts with the next format. A pass asks 17 decisions for `targets` and `question`, and 45 for the others: 169 for each sample, 845 with 5 samples. At the 3 seconds a decision took in 009, that is about 45 minutes.

**The report** starts with the model and the samples, has a first row with the number of decisions, then one row for each line above and one column for each format. If nothing could be counted it shows `-`. It ends with:

    This counts blunders. It does not show whether the play is good.
    Several samples of one decision are not independent, so small differences mean nothing.
    targets and question were asked only the damage decisions. Compare them on the two damage rows.
    all and owners differ only in the damage decisions. Any other gap between them is chance.

**When things go wrong.** As in 009, with the new total: no model, a bad `--samples` or `--out`, a decision that is missing, and a server that stops or Ctrl-C.

**009.** The commit that removes the naming code also sets 009 to `status: superseded` and `superseded_by: "012-clearer-questions"`. It has to be the same commit, because `make verify` fails when an implemented spec has lost its tests. Only the owner sets this spec to `implemented`.

`docs/ARCHITECTURE.md` describes the script anew and names this spec.

## 5. Acceptance criteria

Tests are in `tests/test_formats.py`, in the class `Formats`, with a stand-in for the model.

- **AC-1** `cases` returns the 45 decisions of `SAMPLE` in order, 17 with `damage` and 20 with `creature`. Only the 17 have `targets` and `question`.
  Check: tests/test_formats.py::Formats.test_sample
- **AC-2** For every case, the `today` prompt is the prompt in the `.plain.txt` file without its plan line.
  Check: tests/test_formats.py::Formats.test_today_is_todays_prompt
- **AC-3** For `red-lantern 43`, `targets` lists the opponent, the opponent's cards, the model's player and the model's cards, in that order, with the engine's amount, and each option keeps its command. Only the options differ from `today`. A second `order` and `spell` change nothing.
  Check: tests/test_formats.py::Formats.test_targets
- **AC-4** `question` asks "You already cast Burst Lightning. Who takes the 2 damage?" for `red-lantern 21` and "You already used Fanatical Firebrand. Who takes the 1 damage?" for `red-long 17`. Only that line differs from `today`. A question for two targets, or for a card without rules text, stays as it is.
  Check: tests/test_formats.py::Formats.test_question
- **AC-5** In `owners`, every rule of today's list is on at least one list and no other rule is. A card of the model's deck that the opponent has shown is on both. A card the model cast and the opponent does not have is only on the model's. Everything outside the rules text is as in `today`.
  Check: tests/test_formats.py::Formats.test_owners
- **AC-6** The opponent's list never holds a card the opponent has not shown. For every case, each name on it was in the transcript, up to that decision, on a `THEIRS` or `THEIR GY` line or on a `STACK` line by the opponent. A made-up card that is only in the model's hand, only on the stack by the model, or only on a `REVEALED` line is not on it.
  Check: tests/test_formats.py::Formats.test_owners_hides
- **AC-7** For the 17 damage decisions, `all` has the options of `targets`, the question of `question` and the rules of `owners`. For the other 28 it equals `owners`.
  Check: tests/test_formats.py::Formats.test_all
- **AC-8** With a stand-in that always answers 1, `targets` and `all` put no damage at its own side.
  Check: tests/test_formats.py::Formats.test_always_one
- **AC-9** `uses_theirs` is true for `I will cast Requiting Hex` in the reason or in the plan when only the opponent has it, false for a card the model also has, and `None` when there is no such card.
  Check: tests/test_formats.py::Formats.test_theirs
- **AC-10** An unusable reply gets the same follow-up as in `Seat.decide`, and after three there is no answer. A usable reply is never asked again.
  Check: tests/test_formats.py::Formats.test_unusable
- **AC-11** `strays` works as in 009.
  Check: tests/test_formats.py::Formats.test_strays
- **AC-12** The report has every line of the scoring table, `-` where nothing was counted, and the four closing lines.
  Check: tests/test_formats.py::Formats.test_report
- **AC-13** 5 samples ask 845 decisions in all. Each sample starts with the next format.
  Check: tests/test_formats.py::Formats.test_order
- **AC-14** When the server stops, the report covers the answers so far, says it is unfinished, and the command exits with 1. An `--out` file that exists is not changed, and the model is not called.
  Check: tests/test_formats.py::Formats.test_errors
- **AC-15** It works with a real model.
  Check: manual: when no benchmark is running, load Gemma 3 4B with 16,384 tokens and run `python3 tools/formats.py --model google/gemma-3-4b --out games/formats-012.jsonl`. Show the owner the report. Read every reply counted as wanting the opponent's card, and say how many really did.

## 6. Context files

- `specs/009-name-the-pick.md`: the test this one replaces, and its result.
- `tools/formats.py` and `tests/test_formats.py`: what is there now.
- `play.py`: in `Seat` above all `notice`, `names_in_play`, `prompt`, `you`, `guard` (how it tells the model's own side) and `decide`.
- `tools/prompts.py`: `Replay`. Its `decide` is called for every decision, also the automatic ones, so it is the place to collect what the opponent has shown.
- `tests/prompts/README.md`: the format of the saved files.

## 7. Open questions

None
