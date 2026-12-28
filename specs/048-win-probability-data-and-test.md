---
id: "048-win-probability-data-and-test"
title: "Win probability: the data, the split and the test"
version: 1
status: draft
depends_on:
  - "029-same-deals"
  - "047-index-of-games"
produces:
  - "training/data.py"
  - "training/evaluate.py"
  - "training/requirements.txt"
  - "tests/test_training.py"
touches:
  - "Makefile"
  - "INTENT.md"
  - "AGENT_PROTOCOL.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 048: Win probability: the data, the split and the test

## 1. Purpose

This is the first step of backlog item 41: a model that says, from what one player can see, how likely that player is to win. **The owner writes the model.** This spec builds what goes around it: loading the saved games, splitting them so that the test is honest, a simple baseline, and a report that shows for each matchup whether the stated chances come true. It all runs offline on saved games. It serves "measuring every step" in `INTENT.md`.

**This needs a change to `INTENT.md`.** It lists "Train or fine-tune models, for now" under "Not trying to do", and says that Python uses the standard library only. Section 3 has the new sentences, and open question 1 asks about them.

### Are there enough games?

Counted on 2026-12-27. **998 games are usable**: they have a winner, and neither seat was a person or a test's stand-in. In 973 Gemma 3 4B plays Ada against Forge's AI, 290 of them plain and 683 with help. In 25 Forge's AI plays both seats. No other model has played a usable game.

| Matchup, either way round | Games | Different deals | Won by Ada | In the test set |
| --- | --- | --- | --- | --- |
| Mono-Red, Dimir Control with Lanterns | 734 | 631 | 214 | 151 |
| Mono-Red mirror | 122 | 122 | 14 | held out |
| Mono-Red, Dimir Deceit | 51 | 51 | 17 | 12 |
| Dimir Control with Lanterns, Dimir Deceit | 40 | 40 | 1 | 9 |
| Dimir Control with Lanterns mirror | 25 | 25 | 2 | 4 |
| Dimir Deceit mirror | 21 | 21 | 1 | 4 |
| Mono-Red, Mono-White Auras | 5 | 5 | 3 | 0 |

- **Enough to build all of this and to judge one matchup.** For red against Lanterns, a share of wins in the test set is known to about 9 points either way. In a group that is split into bins it is more, because each bin has fewer games.
- **Enough for a rough answer on the held out matchup.** Ada won only 14 of the 122 games, so it shows whether the chances are far off, not whether they are fine.
- **Not enough for any other matchup.** With 4 to 12 test games nothing can be said about calibration, and the report says so. About 500 games of a matchup give about 100 for the test, which is 10 points either way at 50%.
- **It learns these pilots, not Magic.** Forge's AI won 76% of its games against Gemma. The chances hold for these two pilots at this strength.
- **More games are cheap without a model.** A game between two of Forge's AIs took about 10 seconds, so 500 take under two hours. A game with Gemma took about 75 seconds against Lanterns. Playing them needs no spec, and is not part of this one.

## 2. Non-goals

- **The model.** Nobody but the owner writes `training/model.py`, and the builder does not add an example of one with numpy or scikit-learn. The tests use a stand-in made of plain Python.
- Choosing or building features beyond the columns of `View`.
- A number in a live game, in a replay or in a prompt. Nothing outside `training/` changes what it does.
- The version that sees everything, with both hands and the order of the libraries.
- Playing more games, or changing what a game saves.
- Saving a trained model. A live game must not need packages, so a later spec decides how the model gets there.

## 3. Interfaces

**`training/data.py`**, standard library only. It gets its rows from `read` in `tools/games_db.py` and holds no SQL.

    HELD_OUT = ('Mono-Red', 'Mono-Red')     # the two decks, sorted

    class View(NamedTuple):                 # what one player can see at one turn. A model gets this and nothing else.
        turn: int                           # Forge's number, which counts the turns of both players
        my_turn: bool
        i_started: bool
        my_deck: str
        my_pilot: str                       # such as "google/gemma-3-4b, with help" or "Forge's AI"
        their_pilot: str
        my_life: int
        their_life: int
        my_library: int                     # from here to exile: how many
        their_library: int
        my_hand: int
        their_hand: int
        my_graveyard: int
        their_graveyard: int
        my_exile: int
        their_exile: int
        my_lands: int
        their_lands: int
        my_creatures: int
        their_creatures: int
        my_power: int
        their_power: int
        my_walkers: int
        their_walkers: int
        my_board: tuple                     # names, sorted
        their_board: tuple
        my_hand_cards: tuple

    class Example(NamedTuple):
        view: View
        won: int                            # 1 if this player won the game, 0 if not
        weight: float                       # 1 / how many examples this player has from this game
        game: str
        deal: int                           # the seed
        matchup: tuple                      # the two decks, sorted

    class Split(NamedTuple):
        train: list
        test: list
        held_out: list
        dropped: int                        # games left out because their deal is in held_out

    def load(db: str) -> list[Example]
    def split(examples: list[Example], held_out: tuple = HELD_OUT) -> Split
    def folds(examples: list[Example], k: int = 5) -> list[tuple[list, list]]     # (learn, check), k times

**`training/evaluate.py`**, standard library only.

    class Model(Protocol):
        def fit(self, views: list[View], won: list[int], weights: list[float]) -> None: ...
        def chances(self, views: list[View]) -> list[float]: ...      # one for each view, 0 to 1

    class Baseline:                                                   # a Model, see section 4

    class Bin(NamedTuple):
        low: float
        high: float
        deals: int
        said: float                                                   # the mean stated chance
        won: float                                                    # the share that won
        range: tuple                                                  # 95% range of won

    def predict(model: Model, train: list[Example], on: list[Example]) -> list[float]
    def brier(chances: list[float], examples: list[Example]) -> float
    def gain(chances: list[float], base: list[float], examples: list[Example]) -> tuple[float, float, float]
    def calibration(chances: list[float], examples: list[Example]) -> list[Bin]
    def report(title: str, examples: list[Example], base: list[float], chances: list[float] | None) -> list[str]

`gain` is the Brier score of `base` minus that of `chances`, with its 95% range: middle, low, high. More than 0 means that the model is better.

`Protocol` is in Python's `typing`. The files start with `from __future__ import annotations`, so they run on Python 3.9.

**`training/model.py`** is the owner's. It has one function, and `evaluate.py` imports it when it runs:

    def make() -> Model                     # a new model that has learned nothing

**The command**

    python3 training/evaluate.py [--test] [--db FILE]

**The packages**, for `training/model.py` only. `training/requirements.txt` has these two lines:

    numpy==2.5.5
    scikit-learn==1.10.0

They need Python 3.12 or newer, and bring `scipy`, `joblib`, `threadpoolctl` and `narwhals` along. They go into a folder of their own, not into the Python that plays:

    python3 -m venv build/training
    build/training/bin/pip install -r training/requirements.txt
    build/training/bin/python training/evaluate.py

**The rules that change**, word for word:

| File | Today | New |
| --- | --- | --- |
| `INTENT.md`, "Not trying to do" | Train or fine-tune models, for now. | Train or fine-tune language models, for now. A small model that estimates the chance to win may be trained offline on saved games. |
| `INTENT.md`, principle 6 | and Python uses the standard library only. | and Python uses the standard library only, except `training/model.py`, which nothing that plays may need. |
| `AGENT_PROTOCOL.md`, rule 6 | Python uses the standard library only. | Python uses the standard library only, except `training/model.py`, which may use the packages in `training/requirements.txt`. |
| `CLAUDE.md` | **Python 3.9 to 3.13, standard library only.** | **Python 3.9 to 3.13, standard library only**, except `training/model.py` (spec 048). |

ADR 0007 stays as it is: it asks for an approved spec for a package, and this is that spec.

## 4. Behavior

**Usable games.** `load` keeps a game if `winner` is Ada or Ben, `seed` and `starter` are known, and no pilot is `you` or `stand-in`. Of those it takes every turn, once for each player, but leaves out a turn where a player has 0 life or less: that picture is from after the end. The weight counts the turns that are left. So every game weighs the same for each player, however long it was.

**What the player can see.** A `View` has the public table and the player's own hand. It has no name of a card in the other hand, no deck of the opponent, no seed, no winner and no length of the game. The matchup names the opponent's deck, so it is in `Example`, for the split and the report, and `fit` and `chances` never get it. The pilots are in the `View`: both players know who sits there, and a pilot's name says nothing about cards. `my_pilot` has `, with help` or `, plain` after the name of a model, and nothing if that is not known.

**One limit.** A real player remembers. Cards of the opponent that were revealed earlier are not in a `View`, so it holds a little less than the player knows, never more.

**The split.** It goes by deal, which is stricter than by game. 101 deals were played more than once, most of them in the two baseline runs of spec 029, and those games start with the same hands. All games with one seed go to the same side.

- A deal is in the test set if the first 6 bytes, big-endian, of the SHA-256 of `048:SEED` are less than a fifth of 2 to the power of 48. So about 20% of the deals are, and a game never changes sides when more games are saved.
- Every game of the held out matchup goes to `held_out`, whichever player has which deck. A game of another matchup with one of those deals is dropped and counted. Today there is none.
- `folds` splits by deal in the same way, with `048:fold:SEED` and the remainder by `k`.

**The baseline** knows two things: who the player's pilot is, and whether the player's life is higher than, equal to or lower than the opponent's. Its chance is the weighted share of wins among the training examples that match in both, with 1 added to the wins and 2 to the total. For a pilot it has not seen it uses the life alone. A model that does not beat this has learned nothing useful.

**Two ways to run it.**

- **Without `--test`**, for working on the model. It learns on four fifths of the training set and predicts the other fifth, five times with a new model each time, and reports on all of those predictions together. It never reads out anything about the test set or the held out matchup except how many games they have.
- **With `--test`**, for the end. It learns once on the whole training set, and reports on the test set and then on the held out matchup. Each look at these numbers that leads to a change of the model makes them worth less, and the command prints that sentence first.

**The report** starts with the number of games and deals in each part. Then, for each set of predictions, there is a line for all games and one for each matchup and pilot, such as `Dimir Control with Lanterns / Mono-Red, seen by google/gemma-3-4b, with help`. Each line has the games, the deals, the Brier score of the baseline and of the model, and the gain with its range. The Brier score is the weighted mean of (chance - result) squared: 0 is perfect, and always saying 50% gives 0.25.

- Under each line for a matchup is its calibration, for the model and for the baseline: five bins of 20 points each. A bin shows its deals, the mean chance that was stated, the share that won, and its range. A bin with no examples is left out. A chance of 1 is in the last bin.
- **With fewer than 30 deals** a matchup shows its games, deals and Brier scores and then `too few deals to judge`, without a gain or bins.

**The ranges count deals, not turns.** The turns of one game all have the same result, so counting them would make everything look sure. The range of a bin is `bench.interval` for the number of deals in it. The range of the gain comes from drawing the deals again with replacement 1,000 times, with a fixed seed, and taking the middle 95%. So the same input always gives the same report.

**When things go wrong**

- No database: `There is no index of the games. Make it with: python3 tools/games_db.py`, and exit 1.
- No usable game, or none in the training set: it says so and exits with 1.
- No `training/model.py`: the report has the baseline alone, and its first line is `There is no training/model.py, so this is only the baseline.` Exit 0.
- A package is missing: it names the package and prints the two install commands of section 3. Exit 1.
- `chances` returns the wrong number of values, or one that is not a number from 0 to 1: `ValueError` that says which. Nothing is clipped or repaired.
- Any other error in the model is shown as Python shows it.

## 5. Acceptance criteria

**The data**

- **AC-1** One game gives a `View` for each player and turn, with every column on the right side. The weights of one player's examples in a game add up to 1.
  Check: tests/test_training.py::Load.test_both_sides
- **AC-2** Nothing hidden gets in. If the opponent's hand cards, the opponent's deck, the winner, the seed, the number of turns and the detail of a game change, every `View` of that player stays the same.
  Check: tests/test_training.py::Load.test_only_what_the_player_sees
- **AC-3** Void games, draws, games of a person or a stand-in, games without a seed or starter, and turns with a player at 0 life or less are left out.
  Check: tests/test_training.py::Load.test_usable_games

**The split**

- **AC-4** No deal is in two of the three parts, or on both sides of a fold. Every example is in one part or dropped, and in exactly one check side of the folds.
  Check: tests/test_training.py::Splitting.test_deals_stay_together
- **AC-5** The held out matchup is only in `held_out`, also with the decks swapped. A game of another matchup with one of its deals is dropped and counted.
  Check: tests/test_training.py::Splitting.test_held_out
- **AC-6** Adding games or changing their order moves no other game, unless its deal is new to the held out matchup. Three written out seeds go where section 4 says.
  Check: tests/test_training.py::Splitting.test_stable

**The test**

- **AC-7** The baseline gives the shares worked out by hand, and uses the life alone for a new pilot.
  Check: tests/test_training.py::Judging.test_baseline
- **AC-8** `brier`, `gain` and `calibration` match numbers worked out by hand, with games of different lengths and a chance of exactly 1. A game with ten times the turns weighs the same.
  Check: tests/test_training.py::Judging.test_scores
- **AC-9** Playing the same deals twice does not make a range of `calibration` narrower. The same input gives the same `gain`.
  Check: tests/test_training.py::Judging.test_ranges_count_deals
- **AC-10** A matchup with 29 deals says `too few deals to judge`, and one with 30 has bins.
  Check: tests/test_training.py::Judging.test_too_few
- **AC-11** `fit` and `chances` get only `View`s, results and weights, and a new model is made for each fold. Without `--test` no model gets an example of the test set or the held out matchup, and no score of them is printed.
  Check: tests/test_training.py::Command.test_what_the_model_gets
- **AC-12** Each case under "When things go wrong" gives its text and exit code.
  Check: tests/test_training.py::Command.test_faults

**Playing does not need it**

- **AC-13** No Python file that git tracks outside `training/` and `tests/` imports anything from `training/`, and `data.py` and `evaluate.py` import only the standard library and this repository. `make verify` passes without the packages.
  Check: tests/test_training.py::Command.test_packages_stay_out
- **AC-14** The real games give a sensible report.
  Check: manual: run `python3 tools/games_db.py`, then `python3 training/evaluate.py` and `python3 training/evaluate.py --test`, without a `model.py`. The games in each part match the table in section 1, give or take games saved since. Put both reports in the pull request, and say that they are the baseline and not a model.
- **AC-15** The packages install, and the rules say what section 3 says.
  Check: manual: run the first two install commands on Python 3.12 or newer, and `build/training/bin/python -c "import numpy, sklearn"`. Compare the four sentences with the table.

## 6. Context files

- `specs/047-index-of-games.md` and `tools/games_db.py`: the rows, and which columns are hidden.
- `bench.py`: `interval`, and `seed` for why deals repeat.
- `docs/adr/0007-models-stay-in-python.md`: why this is Python, and the rule on packages.
- `INTENT.md`: principles 1 and 6.

**Tried on 2026-12-27** with a throwaway script and the split of section 4: 696 games to learn from, 180 to test and 122 held out, 16,793 turns in all, and 196 turns left out because someone was at 0 life or less.

- The baseline has a Brier score of 0.180 on the test set and 0.100 on the held out matchup. Always saying 50% has 0.25. The held out score is lower because those games are one-sided, not because the baseline understands them.
- Already the baseline fails where the pilots differ from their average. In red against Dimir Deceit, Gemma won 17 of 51 games: 16 of 25 with red, and 1 of 26 with Deceit. One number for the whole training set would hide that, which is why the report goes by matchup and pilot.
- PyPI had numpy 2.5.5 and scikit-learn 1.10.0 as the newest versions, both for Python 3.12 or newer. They were not installed.

## 7. Open questions

1. **May `INTENT.md` and the rules change as in section 3?** They forbid training and packages today. The first was probably meant for language models, but it does not say so. Suggestion: yes, with exactly those sentences. Only `training/model.py` may use a package.
2. **Which packages?** Suggestion: numpy and scikit-learn. They cover logistic regression and boosted trees, which suit about 1,000 games. A neural network would need far more games. If you want another library, name it before approving, because each one needs a spec.
3. **Which matchup is held out?** Suggestion: the red mirror. It has 122 games, the most after red against Lanterns, and that one is needed for training. It tests a new pairing of a known deck, not a new deck. Its weakness is that Ada won only 14. Red against Dimir Deceit is more even, but has 51 games.
4. **May the model know the pilots?** Without them it cannot tell Gemma, who wins 24% of its games against Forge's AI, from Forge's AI, who wins 76% of them. With them the chances only hold for pilots it has seen. Suggestion: yes, with plain and with help apart. A live game knows its pilots too.
5. **Does every game weigh the same?** A 40-turn game has eight times the rows of a 5-turn game. Suggestion: yes, through `weight`. Otherwise long control games decide how the model is judged.
6. **Is one score enough?** Suggestion: yes, the Brier score, with the calibration next to it. Log loss punishes one confident mistake so hard that a single odd game can decide a comparison with this few games.
