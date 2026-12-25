---
id: "025-blunder-counts"
title: "Blunder counts in each benchmark"
version: 1
status: draft
depends_on:
  - "001-benchmark-records"
  - "012-clearer-questions"
  - "018-advice-on-saved-decisions"
produces:
  - "tools/blunders.py"
  - "tests/test_blunders.py"
touches:
  - "bench.py"
  - "play.py"
  - "tools/formats.py"
  - "tests/test_bench.py"
  - "Makefile"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 025: Blunder counts in each benchmark

## 1. Purpose

A benchmark says how often the pilot won, and nothing about how it played. This spec counts three blunders in each arm, from files the games already leave behind, and also for games that were played before it. It serves the first half of `INTENT.md`: making small models play better, and measuring every step. It is backlog item 18.

What it gives for the 100 rounds of `red` against `control_lantern` of the evening of 2026-12-24, worked out with a throwaway script:

| Blunder | Plain | With help |
| --- | --- | --- |
| Damage at its own side | 179 of 309 (58%) | 0 of 0 |
| Turn ended with a castable creature | 94 of 597 (16%) | 44 of 663 (7%) |
| Fanatical Firebrand sacrificed for nothing | not counted | 32 of 35 (91%) |

**The counts only describe.** They never change a win rate, a verdict or a pass mark.

## 2. Non-goals

- Picks that do not match the reason. No rule can judge that.
- New rules for what a blunder is. The rules are those of specs 012 and 018.
- Other blunders, such as attacks that ignore a planeswalker, although 018 has a rule for them.
- Any change to what the pilot sees, to its menu, or to the files in `games/`.
- Any use of the counts in `tools/measure.py` (spec 020) or in a job's mark.
- Changing benchmark files that are already saved.
- Counting for Forge's AI or for a person. Neither is the pilot being measured.

## 3. Interfaces

**In a benchmark file**, each item of `arms` gets one more field. `schema` stays 1. For the arm with help above:

    "blunders": {"games": 100, "skipped": 0, "own_side": [0, 0], "ended": [44, 663], "wasted": [32, 35]}

- Each count is `[blunders, chances]`, or `null` if it cannot be counted in this arm. `[0, 0]` means that no chance came up.
- An ended game, in this spec, is one with a winner or a draw. A void game is not, although spec 001 adds up its decisions and calls.
- `games` is how many ended games were counted. `skipped` is how many were not.
- The whole field is `null` if no game could be counted.

**`tools/blunders.py`**

    COUNTS = ('own_side', 'ended', 'wasted')

    def game(folder: str, seat: str, coach: bool) -> dict:
        """The three counts of one ended game, for 'Ada' or 'Ben'. ValueError says why it cannot be counted."""

    def arm(folders: list[str], seat: str, coach: bool) -> dict | None:
        """The `blunders` field for these ended games. Never raises for a game it cannot read."""

`coach` is true for a game with help, as in `play.Seat`.

**`bench.py`**

    def blunders(b: dict | None) -> str:
        """The counts as one line. '' if there are none, or if they cannot be read."""

**`tools/formats.py`** gets two functions, cut out of the code that builds a `Case`, which then uses them. Its results do not change.

    def own_side(seat, p: dict, m: list) -> set | None:
        """The commands that aim damage at the model's own side. None unless this is damage to one target with both sides on the menu."""

    def castable(seat, m: list) -> bool:
        """Whether the menu offers a creature to cast."""

**What `python3 bench.py` prints.** The line of spec 001 stays as it is. An arm with counts gets a second line, indented by four spaces:

    blunders in 100 games: own side 0 of 0, ended turn with castable creature 44 of 663 (7%), Firebrand wasted 32 of 35 (91%)
    blunders in 100 games: own side 179 of 309 (58%), ended turn with castable creature 94 of 597 (16%), Firebrand wasted not counted

With skipped games it starts `blunders in 97 games, 3 skipped: `.

**For saved games**

    python3 tools/blunders.py FIRST [LAST] [--games DIR]

`FIRST` and `LAST` are names of folders in `DIR`, which is `games/` of this repository if not given. It counts those two and every folder whose name sorts between them. Without `LAST` it counts one game. It starts no game, asks no model and writes no file. For last night:

    python3 tools/blunders.py 20261224-211958-1-58561 20261225-014852-100-54275

## 4. Behavior

### Where the counts come from

`game` replays the seat's transcript, `seat1.txt` for Ada and `seat2.txt` for Ben, through `play.Seat` with the `Replay` of `tools/prompts.py`. That gives the menu at each decision and what was picked. `decisions-NAME.txt` tells which moves were made for the model because no reply was usable.

A decision counts only if the model was asked and gave a usable answer, as in 012. Automatic moves and moves made for the model are neither a blunder nor a chance.

### The three counts

| Count | A chance | A blunder | Rule from |
| --- | --- | --- | --- |
| `own_side` | a decision about damage to exactly one target, with both sides on the menu | the pick is on the model's own side | 012, unchanged |
| `ended` | one of the model's own turns in which it was asked, in a main phase with nothing on the stack, with a creature to cast on the menu | it picked `turn` while a creature to cast was on the menu | the blunder is that of 012, the chance is new |
| `wasted` | a decision with Fanatical Firebrand's ability on the menu that `judge` of 018 labels `waste` | the ability was picked | 018, unchanged |

**`own_side`** includes damage from an ability, such as Fanatical Firebrand's, as in 012. **With help it is always `0 of 0`**, because help takes the model's own side off the menu for damage whenever there is another target. That shows what the help does, not that the model learned to aim.

**`ended` counts turns, not decisions.** 012 counts a chance for each decision with both `turn` and a creature on the menu. In a game that does not compare the arms: with help, `turn` is not on the menu before combat, so the same turn has fewer such decisions. On last night's games, 012's chances give 94 of 1003 plain and 44 of 152 with help, and help looks three times worse. By turns it is 94 of 597 and 44 of 663. The blunders are the same ones either way. So these numbers cannot be compared with the table in 012.

A creature is castable if the engine offered it and it was on the pilot's menu. A creature in hand that costs too much is not a chance. Holding a creature can be right, for example to keep mana for a counterspell, so for a deck like `control` this count says less than for `red`.

**`wasted` is counted only with help.** Rule F7 of 018 needs the damage of a full attack, which comes from the table's `facts`, and a plain game never asks for them. Working it out in another way would be a second definition of the same blunder. So it is `null` for a plain arm.

**`wasted` is counted only where 018's rules know the cards.** They are written for Fanatical Firebrand and the burn of the red deck. It is `null` if the deck

- has no Fanatical Firebrand, or
- has any other card with `damage` in its rules text than Burst Lightning, Chandra, Torch of Defiance, Hired Claw, Lightning Strike, Nova Hellkite, Plasma Bolt and Tomik, Izzet Sparkmage.

No deck in `decks/` has another creature that costs itself and does damage. When one does, its rules come first, in `judge`, and this count follows.

### In a benchmark

`play.py --save` keeps the folder names of the ended games of each arm. When the run is over it counts them for the seat the record reports, puts the field into each arm, saves, and prints the lines of `bench.py` for the arms. Counting 200 games took about a second.

- **Void games are left out**, and are not `skipped`: a game that is stopped has no transcript.
- **Counting never costs a result.** If it fails in any way, also when its code cannot be loaded, or Ctrl+C is pressed during it, the record is saved with `null` in the field and one line says so.
- A run stopped early has counts for the games that ended.
- Without `--save` nothing is counted.

### On saved games

It prints a block for each combination of label in `summary.json`, seat, model, and plain or with help, in the order they first appear: a line with these four, then the line of `bench.py`, or `no game could be counted`. A game counts for each seat that a local model played.

- Whether a game had help is read from the end of its label, `, plain` or `, with help`. Without either, it had help if its transcript has a `facts` command.
- Then one line for each skipped game with its name and the reason, which is the text of the `ValueError` from `game`, one line with the number of void games left out, and:

      These counts describe. They do not say whether the play was good, and they change no verdict.
      With help, damage at its own side has no chances. Fanatical Firebrand is judged only with help.
      The menus are worked out with today's play.py. Compare only games played by similar code.

**A game is skipped** when a file is missing or cannot be read, when the replay needs something the transcript does not have, when the decisions in the two files do not match in number, or when a pick is not on the replayed menu. The last one means that `play.py` has changed since. Counts saved with a benchmark do not have that problem, because `play.py` loads the counting code before the first game, so the code that played also counts.

**A change can also go unseen**: if today's help would have removed an option that nobody picked, the chance is missing and nothing says so. All 200 games of last night replay without a skip, with the code on `main` and with that of 013 at commit ea8d519.

**Errors.** A `FIRST` or `LAST` that is not there, or a `LAST` that sorts before `FIRST`, gives one line and exit code 1. A range in which nothing could be counted gives the output above, then `No game could be counted.`, and exit code 1. Skipped games next to counted ones do not change the exit code.

### Old files

A benchmark file without `blunders` lists exactly as today. So does an arm whose field is `null` or broken. Last night's record in `benchmarks/` stays as it is. Its counts go into `specs/README.md`, below the results, with the command that made them.

### Other files

`Makefile` gets the new file in `SOURCES`. `README.md` says in a few words what the second line means and how to count saved games. `docs/ARCHITECTURE.md` describes the script and the field.

Expect about 170 lines of code.

## 5. Acceptance criteria

Tests are in `tests/test_blunders.py` unless said otherwise. They use transcripts from `tests/prompts/` and made-up ones, with a summary and decisions written by the test.

- **AC-1** Damage at the model's own side is a blunder, damage at the opponent is only a chance, and a question for two targets or with one side on the menu is neither.
  Check: tests/test_blunders.py::Counts.test_own_side
- **AC-2** With help, `own_side` is `[0, 0]` for a transcript that has damage questions.
  Check: tests/test_blunders.py::Counts.test_own_side_with_help
- **AC-3** A turn with three decisions that offer a creature is one chance. It is a blunder only if `turn` was picked with a creature on the menu. A turn in which a creature was cast and none was castable at the end is a chance and no blunder.
  Check: tests/test_blunders.py::Counts.test_ended
- **AC-4** With help, a turn in which the creature was on the menu only before combat is a chance too.
  Check: tests/test_blunders.py::Counts.test_ended_with_help
- **AC-5** `wasted` counts the decisions with Fanatical Firebrand's ability on the menu that `advice.judge` labels `waste`, and no others. `judge` is not called for any other decision.
  Check: tests/test_blunders.py::Counts.test_wasted
- **AC-6** `wasted` is `null` for a plain game, for a deck without Fanatical Firebrand, and for a deck with another card that does damage.
  Check: tests/test_blunders.py::Counts.test_wasted_not_counted
- **AC-7** Automatic moves and moves made for the model change no count.
  Check: tests/test_blunders.py::Counts.test_only_asked
- **AC-8** A model in Ben's seat is counted from `seat2.txt`, with its own side being Ben's.
  Check: tests/test_blunders.py::Counts.test_ben
- **AC-9** Each reason to skip a game skips it, `arm` still counts the others, and it gives `None` when none is left.
  Check: tests/test_blunders.py::Arm.test_skipped
- **AC-10** `--save` writes the field for each arm from the games of that arm, without void games.
  Check: tests/test_bench.py::Run.test_blunders
- **AC-11** When counting raises an error or is interrupted, the record is saved with `null` and everything else in it is as before.
  Check: tests/test_bench.py::Run.test_blunders_fail
- **AC-12** `bench.py` prints the two example lines of section 3. A record without the field, with `null` or with a broken one prints only the line of spec 001.
  Check: tests/test_bench.py::Report.test_blunders
- **AC-13** The command prints one block for each arm of a made-up folder of games, the skipped games, the number of void games and the three closing lines, and changes no file.
  Check: tests/test_blunders.py::Command.test_range
- **AC-14** Each error of section 4 gives its text and exit code 1.
  Check: tests/test_blunders.py::Command.test_errors
- **AC-15** What the pilot sees does not change.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-16** The decisions of spec 012 are found as before.
  Check: tests/test_formats.py::Formats.test_sample
- **AC-17** Last night's games give the table of section 1.
  Check: manual: run the command of section 3 for last night, with `--games` if you are in another worktree. Compare all six cells and see that no game was skipped. A cell that differs or a skipped game is a bug, or a change of `play.py` or 018 that you can name. Spec 023 would be one: it answers a few opening hands differently. Add the table to `specs/README.md`.

## 6. Context files

- `specs/012-clearer-questions.md` and `tools/formats.py`: the rules for the first two counts, and where they are in the code.
- `specs/018-advice-on-saved-decisions.md` and `tools/advice.py`: `judge` and the rules F1 to F9.
- `tools/prompts.py`: `Transcript` and `Replay`. `Replay` always names its seat Ada. Its `decide` adds a pick that is not on the menu to the menu, so look before calling it.
- `specs/001-benchmark-records.md`, `bench.py`, and in `play.py` `main` and `one_game`: how a run is saved. `play.py` runs as `__main__`, so importing a tool loads it a second time as `play`. With `--save`, import it before the first game, so that a change to the files during a long run cannot change the counts. If the import fails, the run goes on and the counts are `null`.
- `specs/020-measuring-jobs.md`: what reads a record, and must not read this field.

## 7. Open questions

1. **Should `wasted` stay uncounted in plain games?** An estimate is possible: take the power of all the model's creatures as the attack, which is the most it could be. Last night that gives 34 of 39 plain. With help it moves 2 of 35 cases out of `waste`, so it is close but not the same rule. Suggestion: leave it uncounted, because it would be a second definition.
2. **Should `ended` count turns, although 012 counts decisions?** With decisions, help looks three times worse only because it hides one option. Suggestion: count turns.
3. **Should all three counts wait for spec 018?** `wasted` needs its `judge`, and 018 is still a draft. The other two could come first as a spec of their own. Suggestion: wait. Games played until then can be counted afterwards.
4. **Should last night's counts be written into its file in `benchmarks/`?** The file does not say which games it came from, so a person would have to match them. Suggestion: no, only into `specs/README.md`.
