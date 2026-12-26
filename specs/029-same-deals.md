---
id: "029-same-deals"
title: "Benchmarks on the same deals"
version: 1
status: draft
depends_on:
  - "001-benchmark-records"
  - "013-clearer-questions-in-games"
  - "016-java-tests"
  - "027-count-the-attack-right"
produces: []
touches:
  - "play.py"
  - "bench.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/000-baseline.md"
  - "specs/README.md"
---

# Spec 029: Benchmarks on the same deals

## 1. Purpose

Every game is dealt at random, so part of the difference between two arms is who drew better. This spec plays both arms, and every later run, on the same deals, and compares them deal by deal. It serves "measuring every step" in `INTENT.md`.

**What a seed fixes.** Who begins, both opening hands and the order of both decks. Checked on 2026-12-25 with a throwaway copy of `Duel.java`, `red` against `control_lantern`, stopped at the first question: the same seed gave the same deal each time, card by card, also with another kind of pilot in Ben's seat. Eight seeds gave eight deals, and Ada began in 3 of them. No full game was played.

**What a seed cannot fix.**

- Forge's AI works against a clock. On a busier computer it can choose differently.
- The model's answers vary, even to the same prompt.
- Games drift apart after the first different choice. The AI's thinking may also use up random numbers, so a later shuffle, a mulligan included, can come out differently.

So this is the same deal, not the same game. **How much it helps is not known.** AC-13 measures it.

## 2. Non-goals

- Making a game repeat move by move, or slowing or changing Forge's AI.
- Changing prompts, menus or help.
- A seed for `app.py`, `table.py` or `seat.py`. A Claude agent could read it in the process list and work out the opponent's hand.
- Adding seeds to old benchmark files, or saving runs without a model.
- Swapping seats on the same deal.

## 3. Interfaces

### Java, built by spec 027

`runtime.zip` is about 30 MB, and must be rebuilt only once for 027 and this spec. So 027 carries this change to `Duel.java`, and its one rebuild covers both. **This spec changes no Java and does not rebuild.** Question 1 has the text 027 needs.

    /** The seed from -Dseed, or a random one without it. */
    static long seed()

`main` uses it in place of `System.nanoTime()`. A value that is not a `long` throws, so the table does not start. `result.txt` keeps its `seed N` line.

### `play.py`

    --seed N     deal from this seed, 0 to 9223372036854775807. Only with --games 1. result.txt has the seed of a finished game.
    --deals N    deal from list N, 1 or more. With --save the default is 1.

    def one_game(a, k, models, show, label='', seed=None)

With a seed, `one_game` adds `-Dseed=N` to the Java command. `app.py` passes none and does not change.

### `bench.py`

    def seed(deals: int, k: int) -> int:
        """The seed of round k in a list: the first 6 bytes, big-endian, of the SHA-256 of f'{deals}:{k}'."""

    def pairs(first: dict, second: dict) -> dict:
        """Two arms, matched by seed: both, neither, first, second, dropped, same."""

    def chance(first: int, second: int) -> float:
        """The exact two-sided sign test (McNemar): how likely a split at least this uneven is by chance. 1.0 for 0 and 0."""

    def compare(a: dict, b: dict | None = None) -> list[str]:
        """The lines to print for one run, or for two. ValueError says why they cannot be compared."""

`seed(1, 1)` is 236075316168197, `seed(1, 2)` is 113502810311931 and `seed(2, 1)` is 123847488542511. The hash is there because Java's `Random` starts out alike for seeds that are close together, such as 1, 2, 3.

**In a benchmark file**, `schema` stays 1. The record gets `"deals": 1`. Each arm gets its games in the order played, void ones included:

    "games": [{"seed": 236075316168197, "winner": "Ben"}, {"seed": 113502810311931, "winner": "void"}]

**Commands**

    python3 bench.py                  # lists every run, as now
    python3 bench.py FILE             # plain against with help, in one run
    python3 bench.py FILE FILE        # the first run against the second

For each comparison it prints, with made-up numbers:

    First:  2026-12-27 20:10  1a2b3c4  google/gemma-3-4b (Ada)  plain, votes 1
    Second: 2026-12-27 20:10  1a2b3c4  google/gemma-3-4b (Ada)  with help, votes 1
    98 deals. Won by both 12, by neither 42, only by the first 14, only by the second 30. 2 left out.
    More than chance: a split this uneven comes up 2% of the time by chance.
    Same winner in 54 of 98 deals. Unrelated deals would give about 52.

## 4. Behavior

**Playing**

- With `--save` or `--deals`, round k uses `bench.seed(deals, k)`, in every arm. So the same list gives the same seeds in every run, and a shorter run plays the start of a longer one.
- Without `--save`, `--deals` and `--seed`, no seed is passed and games are random, as now.
- `--deals` works without `--save`, so the yardstick (Forge's AI in both seats) can play the same deals.
- `--seed` with `--compare` plays both arms on that seed. `--seed` with `--save`, with `--deals`, or with more than one game is refused, as is a number out of range. Each exits before any game and says which option is wrong.
- A seed is never shown in the prompt, the viewer, the feed or what `play.py` prints.

**Listing.** A run with `deals` ends its line with `, deals N`, before `, unfinished`. Old files list exactly as before.

**Comparing**

- A deal counts when both arms have its seed. "Won" means won by the arm's `seat`.
- If either game of a deal is void or a draw, the whole deal is left out, and counted in `dropped`. Seeds that only one arm has are ignored.
- `same` counts deals with the same winner: `both` plus `neither`.
- Below 5%, the verdict is `More than chance: a split this uneven comes up P of the time by chance.` Otherwise it is `Could be chance: ...` with the same ending. P is a whole percentage, or `less than 1%`. The test looks only at the deals that one side won. With fewer than six of those it can never say "more than chance".
- "Unrelated deals" is worked out from the two win rates p and q over the same deals: n × (pq + (1 − p)(1 − q)), rounded.
- Two runs are matched by `help`: plain with plain, with help with with help. If each has only one arm, those two are compared whatever their help.
- It refuses, with one sentence on stderr and exit code 1: a file it cannot read, an arm without `games`, one run with a single arm, two runs with different decks, seats or opponents, nothing to match, and no deal left to compare. Different models, votes and commits are allowed, since those are what one compares. The two header lines show them, with the `+` and `, unfinished` of the listing.

**Using it.** `README.md` says:

- A change tuned on list 1 may only fit those 100 deals. Before claiming that it helps, play a list that was not used while tuning.
- At least 100 deals per arm, as now. Do not stop a run when the numbers look good.
- Do not use the computer for other heavy work during a run, because of the AI's clock.
- What a seed cannot fix, as in section 1.

`docs/ARCHITECTURE.md` gets the new fields, and debt 5 becomes: the deal can be repeated, the game cannot. `specs/000-baseline.md` gets the two options.

## 5. Acceptance criteria

- **AC-1** `seed` gives the three numbers in section 3, and 1,000 rounds of lists 1 and 2 give 2,000 different seeds.
  Check: tests/test_bench.py::Deals.test_seeds
- **AC-2** With `--compare --save`, both arms of a round get the same seed, and a second run gets the same seeds. `--deals 2` gives others.
  Check: tests/test_bench.py::Deals.test_same_list_in_every_run
- **AC-3** Without the three options, `one_game` gets no seed and the Java command has no `-Dseed`. With a seed it has `-Dseed=N`.
  Check: tests/test_bench.py::Deals.test_random_without_options
- **AC-4** Each refused combination and number in section 4 exits before any game.
  Check: tests/test_bench.py::Deals.test_refused_options
- **AC-5** A saved run has `deals` and each game's seed and winner, void games included, also after Ctrl+C.
  Check: tests/test_bench.py::Deals.test_file_keeps_games
- **AC-6** Every file now in `benchmarks/` lists as the same line as before. A new one ends in `, deals 1`.
  Check: tests/test_bench.py::Deals.test_old_files_list_the_same
- **AC-7** `pairs` counts the four groups for a model in either seat, matches by seed and not by order, and leaves out a deal that is void or drawn on one side.
  Check: tests/test_bench.py::Pairs.test_groups
- **AC-8** `chance` gives 1.0 for 0 and 0, 0.0625 for 0 and 5, 0.031 for 0 and 6, 0.041 for 5 and 15, and 0.115 for 6 and 14, rounded.
  Check: tests/test_bench.py::Pairs.test_chance
- **AC-9** `python3 bench.py` with one file and with two prints the lines in section 3, for both verdicts.
  Check: tests/test_bench.py::Pairs.test_printed
- **AC-10** Each refusal under Comparing gives its sentence and exit code 1.
  Check: tests/test_bench.py::Pairs.test_refused
- **AC-11** The shipped archive deals from the seed.
  Check: manual: run `python3 play.py decks/red.txt decks/control_lantern.txt --ada local --ben ai --compare --seed 7` twice. In all four games, the first `KEEP?` line in `seat1.txt` is the same, and `result.txt` says `seed 7`.
- **AC-12** `runtime.zip` was not rebuilt here.
  Check: manual: `git diff --stat origin/main...HEAD -- runtime.zip src/` prints nothing.
- **AC-13** It is measured how much the same deals help.
  Check: manual: with nothing changed in between and nothing else running, run `python3 play.py decks/red.txt decks/control_lantern.txt --ada local:google/gemma-3-4b --ben ai --games 100 --save` twice, then `python3 bench.py FILE FILE`. Put the output in `specs/README.md`, whatever it says. The number to report is the deals with different winners, divided by the number that unrelated deals would give. At 0.7, a comparison needs about 70% of the games it needs today. Near 1, the same deals do not help, and the README says so. With 100 deals the count of same winners is only good to about 10 either way.

## 6. Context files

- `play.py`: `one_game`, `main` and its `save`.
- `bench.py` and `tests/test_bench.py`: the record, the listing, and the stand-in for `one_game`, which has to accept `seed`.
- `specs/001-benchmark-records.md`: the format this adds to.
- `specs/027-count-the-attack-right.md`: the Java change and the one rebuild.

## 7. Open questions

1. **May 027 carry the change to `Duel.java`?** It is still a draft, on `docs/spec-027`, and this draft did not change it. Suggestion: yes. It is the only way found to rebuild once without leaving `main` with an old archive in between, which nothing would catch. 027 would need: `Duel.java` under `touches`, `seed()` from section 3 under Interfaces, and one criterion with a Java test: no property gives a number, `7` gives 7, and `x` throws. If 027 is built without it, this spec needs its own rebuild.
2. **Is AC-13 worth 200 games?** Suggestion: yes, with help only. The 200 games of the evening of 2026-12-24 took about four and a half hours. 50 deals would halve that, but the count would only be good to about 14 in 100 either way. It has to run before anyone relies on pairs, but does not have to hold up the merge.
3. **Should a draw drop the pair, like a void game?** Suggestion: yes. The win rate already leaves draws out.
