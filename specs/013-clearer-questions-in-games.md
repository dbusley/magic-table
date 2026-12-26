---
id: "013-clearer-questions-in-games"
title: "Use the clearer questions in games"
version: 1
status: implemented
depends_on:
  - "008-saved-prompts"
  - "012-clearer-questions"
  - "014-no-void-games"
produces: []
touches:
  - "play.py"
  - "tools/formats.py"
  - "tests/prompts/"
  - "docs/ARCHITECTURE.md"
  - "specs/000-baseline.md"
  - "specs/README.md"
  - "benchmarks/"
---

# Spec 013: Use the clearer questions in games

## 1. Purpose

Spec 012 tested three clearer wordings on saved prompts. This spec puts all three into real games, plain and with help, and measures them. It serves the first half of `INTENT.md`: making small models play better, and measuring every step.

What 012 found with Gemma 3 4B, 5 samples:

| Wording | What it changes | Damage at her own side |
| --- | --- | --- |
| today | nothing | 42 of 85 |
| `targets` | the opponent's side comes first, and each target is spelled out | 15 of 85 |
| `question` | "You already cast Burst Lightning. Who takes the 2 damage?" | 66 of 85 |
| `owners` | the rules text is split into your cards and cards your opponent has shown | 39 of 85 |
| `all` | all three | 7 of 85 |

**All three are used together**, because together they did best. That is the owner's decision.

**Still unsolved.** In `red-mirror 11` she says the damage goes to the opponent and picks number 2, herself, in 5 of 5 answers, with `all` as with `targets`. This spec does not fix that. In plain games it will still happen. With help it cannot, because the model's own side is off that menu.

## 2. Non-goals

- Using only some of the three wordings, or wordings that were not in 012.
- Fixing a pick that does not match its own reason, as in `red-mirror 11`.
- New help. The changes are for plain and with help alike.
- Changing the Java side, so `runtime.zip` stays as it is.
- The questions and loops that void games. They are spec 014, which is built first because both specs change `play.py`.

## 3. Interfaces

**The wordings.** `order`, `spell`, `ask_who` and `rules` move from `tools/formats.py` to `play.py` as methods of `Seat`. They write exactly what section 4 of 012 describes, except that `ask_who` also looks at the menu. `tools/formats.py` uses them there and keeps no copy.

    class Seat:
        shown: set           # names the opponent has shown, as 012 defines it. Filled by notice.

        def order(self, p: dict, m: list) -> list:
            """A damage menu with the opponent's side first. Any other menu as it is."""

        def spell(self, p: dict, label: str) -> str:
            """A damage target in full. Any other label as it is."""

        def ask_who(self, p: dict, m: list) -> str | None:
            """The question for a damage target. None if today's question stays, also when `spell` cannot spell out every option of m."""

        def rules(self) -> str:
            """The rules text in two lists, split by self.shown."""

On Python 3.9 these types need `from __future__ import annotations` in `play.py`, if 014 has not added it.

No new command-line options, and no change to the protocol or to saved game files.

## 4. Behavior

**The new question is never used without the spelled-out targets.** Alone it made things worse in 012: 66 of 85 answers at her own side, against 42 today. With a menu that says "you", she answers "you". So `ask_who` returns `None` unless `spell` writes every option on the menu as `deal N damage to ...`. If one option is on neither side, today's question stays. The other way round is allowed: if the card's name cannot be read or it has no rules text, today's question stands above spelled-out targets.

**In a game**

- `menu` ends with `order`, so the options, the numbers and the menus in the saved prompts all have the new order.
- `prompt` uses `spell`, `ask_who` and `rules`. The labels inside `play.py` stay as they are, because `guard`, the log and the viewer read them.
- `order`, `spell` and `ask_who` apply to every question 012 counts as damage, also when help has taken the model's own side off the menu. `rules` applies to every prompt.
- A person sees the new order too. The question and labels a person sees do not change.
- `fallback` takes the first options. For damage that is now the opponent, if the opponent can be a target, and not the model itself.
- **The opponent's list never shows a card the opponent has not shown**, in a mirror too. What counts as shown is defined in 012. A `REVEALED` line does not count.

**`tools/formats.py`.** `today` stays what the game sends, so it now has all three wordings. The other four formats stay, and send the same as `today`. So no format can send the new question without the spelled-out targets. Running the script then compares nothing, until a later spec gives it a new wording to test. The report and its closing lines stay as they are.

**The tests of 012** keep their names. They call the methods of `Seat`. Checks of the wordings themselves stay: the order, the words, and which card is on which list. Only where a test expects a format to differ from `today`, or expects the old wording, does it now expect the new prompt in every format. Where 012 says that a format differs from `today`, or that these four functions are in `tools/formats.py`, this spec replaces it.

**Saved prompts.** `python3 tools/prompts.py --write` writes them again. The owner sees the diff. It may differ only in:

- the order of damage options, and the numbers that follow from it, also in the `chosen` lines
- the question and the labels of damage decisions in the prompt
- the rules text and its headings

**Other files.** In `specs/000-baseline.md`, the paragraph "Always on" gets the three wordings, with this spec's number. `docs/ARCHITECTURE.md` says that the wordings are in `play.py` and what `tools/formats.py` still does.

**The measure.** 100 rounds of `red` against `control_lantern`, plain and with help, with 1 vote, in the same way as the run in `benchmarks/20261225-094955-google-gemma-3-4b.json`:

    python3 play.py decks/red.txt decks/control_lantern.txt --ada local:google/gemma-3-4b --ben ai --compare --games 100 --save

| | To beat | About where a gain is clear |
| --- | --- | --- |
| With help | 42-58 | 56 wins |
| Plain | 8-92 | 18 wins |

Fewer wins than the last column can be chance, and the report says so. With help the model's own side is already off the menu for damage, so expect less there. The result goes into `specs/README.md` whatever it is. Whether to keep the wordings if it is not better is the owner's decision.

Between that run and this one, only specs 013 and 014 may change how the pilot plays, or the two runs cannot be compared. Spec 014 does not disturb the comparison: the red deck never gets its two questions, no saved red game repeated an answer while the board stood still, and none came near its time limit.

## 5. Acceptance criteria

Tests are in `tests/test_play.py`, in a class `Questions`, unless said otherwise.

- **AC-1** The damage menu and prompt in a game have all three wordings, plain and with help: the opponent's side first, every target spelled out, the new question, and the rules text in two lists. The labels in the log are as before.
  Check: tests/test_play.py::Questions.test_wordings
- **AC-2** The new question never appears without the spelled-out targets. In every saved prompt, plain and with help, each option under a line that ends in `Who takes the N damage?` starts with `deal N damage to `. With an option that is on neither side, the prompt keeps today's question. No format of `tools/formats.py` sends the new question above an option that is not spelled out.
  Check: tests/test_play.py::Questions.test_question_needs_targets
- **AC-3** For a card without rules text, today's question stands above spelled-out targets.
  Check: tests/test_play.py::Questions.test_targets_without_question
- **AC-4** A card that only the model has shown, that is hidden, or that is only on a `REVEALED` line is not on the opponent's list, also when both decks are the same.
  Check: tests/test_play.py::Questions.test_owners_hides
- **AC-5** A person sees the damage options in the new order, with today's question and labels.
  Check: tests/test_play.py::Questions.test_person
- **AC-6** When no reply to a damage question is usable and the opponent can be a target, `fallback` picks the opponent.
  Check: tests/test_play.py::Questions.test_fallback
- **AC-7** The saved prompts match what the pilot writes.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-8** Every format of `tools/formats.py` sends the prompt and the menu of `today`. The other tests of 012 pass, changed only as section 4 says.
  Check: tests/test_formats.py::Formats.test_all
- **AC-9** The new wordings are measured.
  Check: manual: load Gemma 3 4B with 16,384 tokens and run the command under "The measure". It takes about 4 hours. Commit the file in `benchmarks/`, add a table to `specs/README.md` that also shows 42-58 and 8-92, and tell the owner whether each arm is a clear gain.

## 6. Context files

- `specs/012-clearer-questions.md`: the wordings, word for word, what counts as shown, and the result.
- `specs/014-no-void-games.md`: what it changes in `play.py` before this spec is built.
- `tools/formats.py` and `tests/test_formats.py`: the functions that move, and their tests.
- `play.py`: in `Seat` above all `notice`, `menu`, `guard`, `prompt`, `fallback` and `decide`.
- `tests/prompts/README.md`: when the saved prompts may change.

## 7. Open questions

None
