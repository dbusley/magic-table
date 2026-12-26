---
id: "032-faster-checks"
title: "Faster checks"
version: 1
status: draft
depends_on:
  - "016-java-tests"
  - "022-approve-in-one-step"
produces:
  - "tools/run_tests.py"
  - "tests/test_run_tests.py"
touches:
  - "Makefile"
  - "tools/finish.py"
  - "tests/test_finish.py"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "specs/015-approve-and-drop.md"
  - "specs/016-java-tests.md"
  - "specs/022-approve-in-one-step.md"
---

# Spec 032: Faster checks

## 1. Purpose

`make verify` took 71 seconds on the owner's Mac on 2026-12-26, and its own limit is 30. The Python tests were 70 of them, and about 52 of those were `tests/test_finish.py`. `make approve` and `make drop` make the owner wait for all of it, even when only a spec changes. This spec runs the Python tests side by side, and gives a change of text only the checks that read text. No test is dropped or weakened. It serves "measuring every step" in `INTENT.md`: a gate that is quick gets run.

## 2. Non-goals

- Changing, skipping, merging or shortening a test to save time. The fixture of `tests/test_finish.py` gets one more make target, and that is all.
- Choosing tests by what changed, anywhere but in `make approve` and `make drop`. `make verify`, `make finish`, pull requests and GitHub always run everything.
- Running the Java tests, or the steps of `make verify`, at the same time as each other.
- Saved timings, retries of failed tests, or an option for the number of processes.
- Waiting for GitHub, asking it for a result, or undoing a commit there.
- A change to `LIMIT` or to `.github/workflows/verify.yml`.

## 3. Interfaces

**`Makefile`**

    test:
    	@$(PY) tools/run_tests.py

    # Only for a change of text: see _text_only in tools/finish.py.
    verify-text: spec
    	@$(PY) -m unittest tests/test_reviews.py tests/test_speccheck.py

`verify-text` is added to `.PHONY`, and `tools/run_tests.py` to `SOURCES`. `verify` keeps its steps and their order.

**`tools/run_tests.py`** takes no arguments. Its one public name:

    def main() -> int:
        """Run every test in tests/, several at a time. The exit code."""

When all is well it prints one line, and the part about skipped tests only when there are some:

    tests: 289 passed in 11 s, 8 at a time
    tests: 288 passed in 11 s, 8 at a time, 1 skipped

Otherwise it prints a block for each test that failed, in the order of their names, then the names again, and the count last:

    ==== test_play.Menus.test_empty_hand
    (what unittest prints for this test, and whatever the test and its programs printed)

    Failed:
      test_play.Menus.test_empty_hand
    tests: 1 of 289 failed in 11 s, 8 at a time

**`tools/finish.py`** gets no new public name. `_text_only(work, there)` says whether the change from the commit `there` to the files in the temporary worktree is text only. The line before the checks is one of these:

    Running make verify on main as it will be.
    Only text changes, so running make verify-text on main as it will be.

After a text-only run, this line follows `Pushed ...`:

    Only the checks for text ran here. GitHub now runs all of make verify on main: look at the result there.

**`CLAUDE.md`** gets this line under Commands, after `make verify`:

    make verify-text # only the checks that read specs and docs. make approve and make drop use it. It does not replace make verify.

## 4. Behavior

### The Python tests

- The script finds the tests as `python3 -m unittest discover -s tests` does. Every test method is handed out alone, to whichever process is free. Those of `test_finish` go first, because they are the slowest.
- It uses as many processes as the computer has cores, and at most 8. Each is started fresh (`spawn`), on every system, and runs many tests one after the other. `concurrent.futures` in the standard library does this.
- A class with `setUpClass` runs it again for each of its tests. Three classes have one today, and it only reads a file.
- Tests now run beside each other. A test must not write into the repository, or use a fixed port or a fixed path outside its own temporary folder. None does today.
- Output of a test, also from programs it starts, is caught and shown only when the test fails. So two tests never mix their lines.
- A failure does not stop the others. All failures of a run are shown at once.

The exit code is 1, and `make verify` stops there, when:

- a test fails, has an error, or passes although it is marked as an expected failure;
- a test file cannot be imported. The block shows why;
- no test is found;
- a process dies. The last line then says `tests: a test process died`, and names the tests that had no result;
- the number of tests that ran is not the number that was found.

Ctrl-C stops the run with a code that is not 0. It leaves no test process behind.

`python3 -m unittest discover tests`, and one file or one test at a time, still work as before.

### Which changes are text only

A change is text only when **every** file in it is on this list, and is an ordinary file (git mode 100644) before and after, or missing on one side:

| Files | What reads them |
| --- | --- |
| `specs/*.md` and `specs/blocked/*.md` | `make spec`, `test_reviews.py`, `test_speccheck.py` |
| `docs/*.md` and `docs/adr/*.md` | `make spec`, when a spec says that it produces one |
| `README.md` and `INTENT.md` in the top folder | nothing |

`*` does not cross a folder. New, changed and deleted files count alike, and a renamed file counts as both names. Upper and lower case matter.

**Everything else gets the full `make verify`.** That includes text that looks harmless:

- `CLAUDE.md`, `AGENT_PROTOCOL.md`, `AGENTS.md`, `PILOT.md` and `.claude/`: agents and pilots act on them.
- `THIRD-PARTY.md`, `LICENSE` and `licenses/`: they go into `runtime.zip`, and a test reads the first.
- `tests/`, also `tests/prompts/README.md`, and `decks/` and `benchmarks/`: they are test data, or next to it.
- pictures, `.gitattributes`, `.gitignore`, and any file or folder that is new and not on the list.

If git cannot say what changed, the command refuses, as for any other failed git command.

A new test that reads a file on the list belongs in `test_reviews.py` or `test_speccheck.py`. Otherwise the file comes off the list. A comment at `_text_only` says so.

### `make approve` and `make drop`

They compare GitHub's `main`, where they started, with the temporary worktree after the merge and the change of status. `make drop` changes one spec, so it always gets the short run. `make approve` does when the branch it merges brings only text, or when the spec was on `main` already.

`make verify-text` runs in the same temporary worktree, with the same environment and the same rules as `make verify` does today. If it fails, nothing changed, and the last line says `make verify-text failed`. It needs no JDK. All other checks before and after stay as they are.

### When GitHub fails afterwards

GitHub runs all of `make verify` on every push to `main`, on Python 3.9 and 3.13, as today. After a short run this is the first full run of the new `main`. It can fail if `main` was already broken, or if the list above is wrong.

- **Nothing is undone.** The commit stays on `main`, and the spec stays approved or dropped. The command has ended by then and does not report it. GitHub shows a red cross at the commit, and mails the owner if their GitHub settings say so.
- **`main` counts as broken until it is green again.** Pull requests are checked together with `main`, so they fail too. An agent that builds a spec sees `make verify` fail and stops under rule 8.
- **The owner decides the repair:** a commit that fixes the text or the test, or `git revert` of the approval, and of the merge if there was one. The next push runs everything again.
- **If the list was wrong**, the file comes off it. That restores what this spec says, so it needs no new spec, only a test that fails first.

The next `make approve` does not look at whether `main` is green. Today a broken `main` stops it, because it runs everything. With only text to merge, it no longer does.

### The time

Measured on the owner's Mac (12 cores, Python 3.14) on 2026-12-26 at commit 3548049. Other work was going on, with a load of 18 to 26, so a quiet computer should be faster. The new runner is a throwaway trial with the design above, but it did not catch the output of programs. It is not finished code.

| What | Before | With the trial |
| --- | --- | --- |
| `make verify`, Java unchanged | 71 s | 13 s |
| The Python tests, 289 of them | 70 s | 10 to 12 s with 8 processes, 10 to 12 s with 12, 15 s with 6, 19 s with 4 |
| The same, split by class | | 23 s |
| The same, split by file | | 52 s |
| `make spec` and the two text test files | | 2 s |
| Java tests, nothing changed | 0.5 s | the same |
| Java tests, run again | 6 s | the same |
| Java tests, first run in a folder | 10 s | the same |

So `make verify` should take about 19 seconds when the Java tests have to run, and a full run in `make approve` about 23, against about 80. A text-only one takes about 2, plus git and GitHub. The sums were not measured as one run.

All 289 tests passed in each of the eleven trial runs, one of them on Python 3.9, and none was skipped. GitHub's computers were not tried.

**The goal is under 30 seconds** for `make verify` on the owner's Mac, in a folder where it has passed before. The builder measures it again and puts the numbers in the pull request.

## 5. Acceptance criteria

Tests of the runner copy `tools/run_tests.py` into a temporary folder with a small `tests/` of its own.

- **AC-1** Every test runs exactly once, those of one class can run in different processes at the same time, and the exit code is 0. A folder with a skipped test names it in the count.
  Check: tests/test_run_tests.py::Runner.test_all_run_once
- **AC-2** With one failing test among passing ones, the exit code is 1, the others still run, and the last lines name the failed test and the count.
  Check: tests/test_run_tests.py::Runner.test_one_failure
- **AC-3** An error, an unexpected success, a file that cannot be imported, a failing `setUpClass`, an empty `tests/` and a process that dies each give exit code 1 and say what happened.
  Check: tests/test_run_tests.py::Runner.test_other_failures
- **AC-4** Two tests that print at the same time, also from a program they start, show nothing when they pass. When they fail, each block has only its own lines.
  Check: tests/test_run_tests.py::Runner.test_output_is_not_mixed
- **AC-5** After Ctrl-C the exit code is not 0, and no test process is left.
  Check: tests/test_run_tests.py::Runner.test_interrupt
- **AC-6** `make verify` still runs all its steps in the old order, `test` runs the new script, and `verify-text` runs the spec check and the two test files. Each fails when one of its steps fails.
  Check: tests/test_run_tests.py::Make.test_targets
- **AC-7** `_text_only` says yes for each kind of file on the list, when it is new, changed and deleted. It says no for each kind named under "Everything else", for a text file together with one of those, for a rename from or to a file not on the list, for a link, for an executable file, and for `specs/new/x.md`.
  Check: tests/test_finish.py::Decide.test_text_only
- **AC-8** `approve` of a spec on `main`, `approve` of a branch with only text, and `drop` run only `make verify-text`, and say so before the run and after the push. `approve` of a branch that also changes `code.py` runs only `make verify`.
  Check: tests/test_finish.py::OneStep.test_which_checks
- **AC-9** When `make verify-text` fails, nothing changed, the exit code is 1, and the last line names it.
  Check: tests/test_finish.py::OneStep.test_text_checks_fail
- **AC-10** `make finish` runs the full `make verify`.
  Check: tests/test_finish.py::Finish.test_after_a_merge
- **AC-11** No test was lost or weakened.
  Check: manual: list the tests with unittest on main and on the branch, and see that every old name is still there. Read the diff of tests/ and see that no assertion was removed or loosened.
- **AC-12** `make verify` takes under 30 seconds on the owner's Mac.
  Check: manual: run it four times in a folder where it has passed, with no benchmark running, add an empty test to CombatMathTest.java before the last, and read the last line of each. Remove the empty test.
- **AC-13** Only the text tests need the files on the list.
  Check: manual: in an export of the branch, delete every file on the list, run tools/run_tests.py and see that only tests in test_reviews.py and test_speccheck.py fail.

## 6. Context files

- `tools/finish.py`: `_commit` runs the gate for `approve` and `drop`. `_mark` does for `finish` and stays as it is. `_merge` shows how to list files with `-z` and `--no-renames`. `git diff --raw` also gives the modes, and compared with `there` it covers both the merge and the new status.
- `tests/test_finish.py`: the `Makefile` in `GitHub.setUp` has only `verify`. It needs `verify-text` with the same recipe, so that the tests of failures, Ctrl-C and changes during the run keep testing what they test. `test_waits` reads the last line of `approve`, which stays the last one.
- `tests/test_java_tests.py`: `Gate` runs `make verify` with a stand-in for Python, and `tests/test_gradle.py` reads `make -n verify`. Both must pass unchanged.
- `Makefile`, `tests/test_reviews.py`, `tests/test_speccheck.py`.
- Specs 015 (step 3 of "What they do then", and AC-7), 016 (`make approve` and `make drop` need a JDK 21 only for a full run) and 022 (step 6). Each gets a higher version and says what is true after this spec.

Expect about 130 lines of code: 90 in `tools/run_tests.py` and 40 in `tools/finish.py`.

Tried on 2026-12-26: in an export without `specs/`, `docs/*.md`, `docs/adr/`, `.claude/` and every `.md` file in the top folder except `THIRD-PARTY.md`, only three tests failed, all in `test_reviews.py`. The Java tests were not part of that. Neither Gradle file nor a Java test names a file on the list.

Specs 020, 021 and 025 also add a script to `SOURCES`. The one that is built later merges `main` first.

## 7. Open questions

1. **How many tests at a time?** With 8 processes the tests took as long as with 12, and other sessions and games keep some cores. Suggestion: one per core, at most 8.
2. **Should `CLAUDE.md`, `AGENT_PROTOCOL.md` and `.claude/` count as text only?** The short run has every test that reads them, so it would be safe today. But agents act on them, and drafts seldom change them. Suggestion: no, they get the full run.
3. **Should `make approve` stop when GitHub's last run on `main` failed?** With only text to merge, it no longer notices a broken `main` by itself. Asking GitHub needs `gh` or the network, and an approval right after another would have to wait about two minutes for a result. Suggestion: no. The command says to look at GitHub, and the owner decides.
