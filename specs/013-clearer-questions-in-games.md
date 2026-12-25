---
id: "013-clearer-questions-in-games"
title: "Use the clearer questions in games"
version: 1
status: draft
depends_on:
  - "008-saved-prompts"
  - "012-clearer-questions"
produces: []
touches:
  - "play.py"
  - "tools/formats.py"
  - "tests/prompts/"
  - "specs/000-baseline.md"
  - "specs/README.md"
  - "benchmarks/"
---

# Spec 013: Use the clearer questions in games

## 1. Purpose

Spec 012 tests clearer questions on saved prompts. This spec puts the ones that won into real games, plain and with help, and measures them. It serves the first half of `INTENT.md`: making small models play better, and measuring every step.

## 2. Non-goals

- Wordings that did not win 012, or were not in it.
- New help. The changes are for plain and with help alike.
- Changing the Java side, so `runtime.zip` stays as it is.
- The questions and loops that void games. They are spec 014, which does not wait for this one.

## 3. Interfaces

**The wordings.** The functions of the winning formats move from `tools/formats.py` to `play.py` as methods of `Seat`, and write exactly what 012 describes. `tools/formats.py` calls them there and keeps no copy. Those that did not win stay where they are.

    class Seat:
        shown: set           # names the opponent has shown, as 012 defines it. Filled by notice.

        def order(self, p: dict, m: list) -> list: ...
        def spell(self, p: dict, label: str) -> str: ...
        def ask_who(self, p: dict) -> str | None: ...
        def rules(self) -> str: ...      # uses self.shown

Only the winners are built, see "Which wordings are used". `order` and `spell` belong together (`targets`). `shown` comes with `rules` (`owners`).

No new command-line options, and no change to the protocol or to saved game files.

## 4. Behavior

**Which wordings are used.** The report of 012 decides, by this rule:

- A wording is taken if it clearly lowers its own blunder and raises no other row. The blunder of `targets` and `question` is damage at its own side. The blunder of `owners` is wanting to use a card only the opponent has.
- Several are taken together only if `all` is at least as good as the best one alone. Otherwise only the best one is taken.
- If none is taken, this spec is not built.

`all` has all three changes. If two win and one does not, 012 has not tested that pair, and the note on the result says so.

**In a game**

- `menu` ends with `order`, so the options, the numbers, the log and the saved menus all have the new order.
- `prompt` uses `spell`, `ask_who` and `rules`. The labels inside `play.py` stay as they are, because `guard`, the log and the viewer read them.
- They apply to every question 012 counts as damage, also when help has taken the model's own side off the menu.
- A person sees the new order too. The question and labels a person sees do not change.
- `fallback` takes the first options. For damage that is now the opponent, not the model itself.
- **The opponent's list never shows a card the opponent has not revealed**, in a mirror too.

**`tools/formats.py`.** `today` stays what the game sends, so it now holds the winning wordings. A format whose change is already in the game sends the same as `today`. The tests of 012 keep their names. Where one expects the old wording, only that text changes.

**Saved prompts.** `python3 tools/prompts.py --write` writes them again. The owner sees the diff. It may differ only in the order of damage options, in the question, in the damage labels and in the rules text, as far as those won.

**The baseline.** In `specs/000-baseline.md`, the paragraph "Always on" gets the wordings, with this spec's number.

**The measure.** 100 rounds of `red` against `control_lantern`, plain and with help, with 1 vote, in the same way as the run of 2026-12-25:

    python3 play.py decks/red.txt decks/control_lantern.txt --ada local:google/gemma-3-4b --ben ai --compare --games 100 --save

| | To beat | About where a gain is clear |
| --- | --- | --- |
| With help | 42-58 | 56 wins |
| Plain | 8-92 | 18 wins |

Fewer wins than the last column can be chance, and the report says so. With help the model's own side is already off the menu for damage, so expect less there. The result goes into `specs/README.md` whatever it is. Whether to keep the wordings if it is not better is the owner's decision.

No other change to how the pilot plays may be merged between the start of the build and this run, or the two runs cannot be compared. Spec 014 is the exception and may come first: the red deck never gets its two questions, no saved red game repeated an answer while the board stood still, and none came near its time limit.

## 5. Acceptance criteria

Tests are in `tests/test_play.py`, in a class `Questions`, unless said otherwise.

- **AC-1** The damage menu and prompt in a game have the wordings that won 012, plain and with help. The labels in the log are as before.
  Check: tests/test_play.py::Questions.test_wordings
- **AC-2** If `owners` won: a card only the model has shown, hidden or only on a `REVEALED` line is not on the opponent's list, also when both decks are the same.
  Check: tests/test_play.py::Questions.test_owners_hides
- **AC-3** The saved prompts match, and the tests of 012 pass.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-4** The new wordings are measured.
  Check: manual: load Gemma 3 4B with 16,384 tokens and run the command under "The measure". It takes about 4 hours. Commit the file in `benchmarks/`, add a table to `specs/README.md` next to 42-58 and 8-92, and tell the owner whether each arm is a clear gain.

## 6. Context files

- `specs/012-clearer-questions.md`: the wordings, word for word, and what counts as shown.
- `play.py`: in `Seat` above all `notice`, `menu`, `guard`, `prompt`, `fallback` and `decide`.
- `tests/prompts/README.md`: when the saved prompts may change.

## 7. Open questions

1. **Which wordings won?** Nobody can say before 012 has been run. Then the rule in section 4 decides, the owner confirms it, and the answer replaces this question. Sections 3 and 4 lose what did not win, and AC-2 goes if `owners` did not win.
