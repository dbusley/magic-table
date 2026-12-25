---
id: "020-measuring-jobs"
title: "A spec names its measurement and its pass mark"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "001-benchmark-records"
  - "012-clearer-questions"
produces:
  - "tools/measure.py"
  - "tests/test_measure.py"
touches:
  - "tools/speccheck.py"
  - "Makefile"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 020: A spec names its measurement and its pass mark

## 1. Purpose

Specs that change how the pilot plays end in a measurement, and today the command and the mark are prose that a person has to read. This spec gives them one fixed form, checks it, and turns a finished run into a table and a verdict. It serves "Every claim that the pilots got better comes with saved games to back it up" in `INTENT.md`. Spec 021, the queue that runs these jobs unattended, is built on it.

## 2. Non-goals

- Running anything unattended, or anything on GitHub. That is spec 021.
- Any change to `play.py`, `bench.py` or `tools/formats.py`.
- Loading a model, or starting LM Studio.
- Ollama. It does not say what context a model has before the first call, so the check below is not possible.
- Other models, more than one vote, or Forge's AI in Ada's seat. Those runs are still started by hand.
- Comparing two runs with each other. A mark is a fixed number.
- Adding jobs to specs that are already approved.

## 3. Interfaces

**In a spec.** An optional field in the frontmatter, `jobs`, with at most one job of each kind:

    jobs:
      - "format-test samples=5 format=all row=own_side below=40"
      - "benchmark ada=red ben=control_lantern games=100 hours=5 plain-above=12 help-above=46"

A line is the kind, then settings written `name=value`, separated by single spaces, in any order. Every setting is required, except that a benchmark needs only one of its two marks. Unknown or repeated settings are errors.

| Kind | Setting | Value |
| --- | --- | --- |
| `format-test` | `samples` | 1 to 10 |
| | `format` | lower-case letters, digits, `_` and `-`: a format of `tools/formats.py` in the code being tested |
| | `row` | `own_side`, `theirs`, `strays`, `ended` or `no_answer` |
| | `below` | the mark, a whole percentage from 1 to 99 |
| `benchmark` | `ada`, `ben` | lower-case letters, digits, `_` and `-`: a deck in `decks/`, without `.txt` |
| | `games` | rounds, 1 to 150. Each round is played plain and with help. |
| | `hours` | the longest the run should take, 1 to 7. 100 rounds of `red` against `control_lantern` took 4.5 hours. |
| | `plain-above`, `help-above` | the mark for that arm's win rate, a whole percentage from 1 to 99 |

**`tools/measure.py`**

    MODEL = 'google/gemma-3-4b'
    SERVER = 'http://127.0.0.1:1234'
    CONTEXT = 16384

    @dataclasses.dataclass
    class Job:
        kind: str        # 'format-test' or 'benchmark'
        settings: dict   # name -> int, or str for format, row, ada and ben

    def parse(line: str) -> Job:
        """Read one job. ValueError says what is wrong with it."""

    def ready() -> str:
        """The first thing that is wrong on this computer, or ''."""

    def command(job: Job, out: str) -> list[str]:
        """The command to run in the folder of the code being tested. `out` is a new file for a format test."""

    def saved(folder: str, before: set) -> str:
        """The path of the one file in folder/benchmarks that is not in `before`, a set of names. ValueError('The run saved no result.') if there is not exactly one."""

    def verdict(low: float, high: float, mark: int, above: bool) -> str:
        """'pass', 'fail' or 'too close to call'."""

    def judge(job: Job, path: str) -> tuple[str, str]:
        """The verdict for the whole job, and its table in Markdown. ValueError if the run cannot be judged."""

**By hand**

    python3 tools/measure.py NNN KIND

It runs that job of spec NNN in this folder, then prints the table and the verdict.

**Commands.** `command` gives exactly these, with the running Python first and `OUT` for `out`:

    tools/formats.py --model google/gemma-3-4b --url http://127.0.0.1:1234 --samples 5 --out OUT
    play.py decks/red.txt decks/control_lantern.txt --ada local:google/gemma-3-4b --ben ai --url http://127.0.0.1:1234 --compare --games 100 --save --no-view

**What `ready` says**, checked in this order:

| Wrong | Text |
| --- | --- |
| `JAVA`, or else `java`, does not run or is older than 21 | `Java 21 or newer was not found.` |
| No good answer from `/api/v0/models` within 5 seconds | `LM Studio does not answer at 127.0.0.1:1234.` |
| The model is not in the list, or its `state` is not `loaded` | `google/gemma-3-4b is not loaded in LM Studio.` |
| `loaded_context_length` is missing or below 16384 | `google/gemma-3-4b is loaded with a context of 4096 tokens. It needs 16384.`, with the real number, or `unknown` for the number |

## 4. Behavior

**`make spec`** checks the field in every spec that has it, whatever its status: each line can be parsed, and no kind comes twice. Specs without the field are as valid as before. It does not check that a deck or a format exists, because the spec's own branch may add it.

**When a mark is set.** The owner approves the spec with its marks in it, so they are fixed before the run.

**The verdict** compares the whole 95% range with the mark, not the middle of it. The range is the one from `bench.interval`, before rounding.

| | Higher is better, `above` | Lower is better, `below` |
| --- | --- | --- |
| `pass` | the whole range is above the mark | the whole range is below the mark |
| `fail` | the whole range is below the mark | the whole range is above the mark |
| `too close to call` | anything else | anything else |

With 100 games and `help-above=46`, 56 wins or more pass, 36 or fewer fail, and 37 to 55 are too close to call. A mark that comes from an earlier run is as uncertain as that run was. So a spec that wants to beat 42 of 100 should not put its mark at 42, where 52 wins would pass, but at 46.

With two marks, the job fails if either arm fails, passes if both pass, and is otherwise too close to call.

**Benchmark.** `judge` reads the saved record. The win rate is that of Ada's seat, without draws and void games. The table has a row for each arm, `Plain` and `With help`:

| | Won-lost | Win rate | 95% range | Draws | Void | Unusable replies | Mark | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| With help | 42-58 | 42% | 33% to 52% | 0 | 0 | 143 of 2519 calls | above 46% | too close to call |

An arm without a mark has `-` in the last two columns.

**Format test.** `judge` reads the lines of the chosen format. `own_side`, `theirs`, `strays` and `ended` are the fields of those lines, and `null` is left out. `no_answer` is true where `picks` is `null`.

Several answers to one decision are not independent, so 85 answers to 17 decisions are not counted as 85. Each decision counts once, with its share of true answers. The shares are added up and go into `bench.interval` with the number of decisions. The formula also works for a number that is not whole.

| Format | Decisions | Answers | Share | 95% range | Mark | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| all | 17 | 7 of 85 | 8% | 2% to 30% | below 40% | pass |

The share is the average over the decisions. The full report of `tools/formats.py` stays in its output.

**No verdict.** `judge` raises `ValueError` with one of these, and never a path:

| Text | When |
| --- | --- |
| `The run did not finish.` | the record says `finished: false` |
| `The code had changes that were not committed.` | the record says `dirty: true` |
| `More than a tenth of the games were void.` | in an arm with a mark |
| `There are no answers for this format.` | no line has that format |
| `The result could not be read.` | the file is missing, broken or lacks a field |

If the format was asked but every flag is `null`, nothing was measured, the range is 0% to 100%, and the verdict is too close to call.

**By hand**, `tools/measure.py` stops before it starts anything when the spec, the job or something from `ready` is wrong, or when `git status --porcelain` prints anything. The `--out` file goes into a new temporary folder, and its path is printed. If the program ends with an error, or `judge` refuses, it prints why and exits 1. A verdict exits 0, also when it is `fail`. It says nothing about the time of day: the person decides.

Expect about 180 lines of code. `Makefile` gets the new file in `SOURCES`. `specs/README.md` gets `jobs` in its frontmatter table and how to choose a mark. `README.md` and `docs/ARCHITECTURE.md` get a line on the new tool.

## 5. Acceptance criteria

- **AC-1** `parse` reads both example lines, with settings in any order.
  Check: tests/test_measure.py::Parse.test_examples
- **AC-2** `parse` refuses an unknown kind, an unknown, repeated or missing setting, a number out of range, a deck or format with `/` or `.` in it, and a benchmark without a mark.
  Check: tests/test_measure.py::Parse.test_refuses
- **AC-3** `make spec` reports a job that cannot be parsed and a kind that comes twice, in a draft too, and accepts a spec without jobs.
  Check: tests/test_speccheck.py::Checker.test_jobs
- **AC-4** `command` gives exactly the two commands of section 3.
  Check: tests/test_measure.py::Commands.test_commands
- **AC-5** `ready` gives each text of section 3 for its case, in that order, and `''` when all is well. A stand-in server and a stand-in Java are used.
  Check: tests/test_measure.py::Ready.test_each_case
- **AC-6** `verdict` gives all three answers in both directions, and a range that touches the mark is too close to call.
  Check: tests/test_measure.py::Verdict.test_both_directions
- **AC-7** With 100 games and a mark of 46, 56 wins pass, 55 and 37 are too close to call, and 36 fail.
  Check: tests/test_measure.py::Verdict.test_hundred_games
- **AC-8** With two marks the job's verdict follows the rule in section 4 for every pair of verdicts.
  Check: tests/test_measure.py::Benchmark.test_two_marks
- **AC-9** The benchmark table matches the example row for a record with those numbers, and an arm without a mark has `-`.
  Check: tests/test_measure.py::Benchmark.test_table
- **AC-10** A format test counts each decision once: 7 of 85 answers over 17 decisions with 5 answers each gives 2% to 30%, and `null` is left out.
  Check: tests/test_measure.py::FormatTest.test_counts_decisions
- **AC-11** Each case under "No verdict" raises its text, and no text holds a path.
  Check: tests/test_measure.py::Refuse.test_each_case
- **AC-12** `saved` finds the one new file, and refuses none and two with its fixed text.
  Check: tests/test_measure.py::Benchmark.test_saved
- **AC-13** By hand, nothing starts when `ready` finds something or the folder has uncommitted changes, and the exit code is 1.
  Check: tests/test_measure.py::ByHand.test_starts_nothing
- **AC-14** It works with the real model.
  Check: manual: in a clean folder, commit a throwaway spec with `format-test samples=1 format=today row=own_side below=60` and run `python3 tools/measure.py` for it with Gemma 3 4B loaded. It takes about 7 minutes. Compare the counts with the report above the table. Load the model with 4,096 tokens and run it again: it says so and starts nothing.

## 6. Context files

- `bench.py`: `interval`, `record`, and the format of a saved run. Its `won` is an `int` for whole games.
- `tools/formats.py`: `run`, for the fields of a line, and `main`, for the exit code.
- `play.py`: `main` and its `save`. It exits 0 also when the model server stopped answering, so only `finished` tells. `fetch` calls a local server without a proxy.
- `tools/speccheck.py`: `frontmatter` and `check`.
- `tools/mac-launch.sh`: `java_ok`, for reading the version.
- `specs/013-clearer-questions-in-games.md`: a measurement in prose, and where 42 and 56 come from.

## 7. Open questions

1. **Is counting each decision once right for a format test?** It is strict: with 17 damage decisions, 8% has a range of 2% to 30%, so small gains never pass. Counting all 85 answers would give 4% to 16%, which claims more than the test knows. *Suggestion: count decisions, as written, and accept that a format test only settles large differences.*
