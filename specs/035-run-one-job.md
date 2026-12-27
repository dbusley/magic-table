---
id: "035-run-one-job"
title: "A queue for the measurements, part 2: run one job and report it"
version: 1
status: draft
depends_on:
  - "021-job-queue"
produces: []
touches:
  - "tools/jobs.py"
  - "tests/test_jobs.py"
  - "docs/ARCHITECTURE.md"
---

# Spec 035: A queue for the measurements, part 2: run one job and report it

## 1. Purpose

Spec 021 says which measurement would run. This spec runs it: on the exact code of the pull request, and with the result as a comment there. It also lets builds and benchmarks take turns, because a build next to a benchmark slows Forge's AI, which plays against a clock. It serves "making small models play better, and measuring every step" in `INTENT.md`.

Nothing runs by itself yet. A round still has to be started by hand, until spec 036 installs the queue. The results it posts are public.

## 2. Non-goals

- Installing, pausing, `stop` and `status`. That is spec 036.
- Any change to which jobs there are, or to what they wait for, other than the points in 4.1.
- An agent, or any call to a model other than the one being measured.
- Merging, approving, reviewing, pushing, committing, or changing a spec or a pull request in any way except by adding a comment.
- Protecting the computer from the code it runs. That code is the owner's and runs with the owner's rights, as when started by hand.
- Loading the model, or starting LM Studio.
- More than one job at a time.
- Stopping the owner from starting a game or a build by hand while a job runs.
- Resuming a job that was cut short.

## 3. Interfaces

**`python3 tools/jobs.py COMMAND`**, new commands:

| Command | What it does | Exit code |
| --- | --- | --- |
| `again PR KIND` | Lets a job that has had its turn run once more. The only way to repeat one. | 0, or 1 if it has no result yet |
| `turn build NNN` | Asks for, or renews, the turn to build spec NNN. Prints `yes`, or `wait: ` and the reason. | 0 for yes, 1 for wait |
| `turn done NNN` | Gives that turn back | 0 |

`wake` now runs the job instead of printing `Would run`, and stays until the job is over. `KIND` is `format-test` or `benchmark`.

**`tools/jobs.py`**, new parts that are tested without GitHub, a model or a clock:

    FORMAT_HOURS = 3         # the longest a format test may take
    BUILD_HOURS = 2          # how long a turn to build lasts without being renewed

    def comment(number: str, kind: str, commit: str, line: str, run: str, verdict: str, body: str) -> str:
        """The text to post. `number` is the spec's, `body` the table or the reason, `run` is like '5-benchmark 20261226-230512', with the pull request first. `verdict` is 'no result' when there is none."""

**The comment with a result**

    <!-- magic-table-job 5-benchmark 20261226-230512 -->
    **Benchmark for spec 013: too close to call**

    (the table of spec 020)

    Commit ea8d519adcf1b5d14953303139c620fab3f1bcdd. Job: `benchmark ada=red ben=control_lantern games=100 hours=5 plain-above=12 help-above=46`
    Run by tools/jobs.py. It does not merge or approve. The owner decides.

Without a result, the first line in bold ends in `no result`, and the reason and `It will not be run again by itself.` stand in place of the table. A format test is called `Format test`.

**New fields of the state.** A state written by spec 021 has none of them, and still works.

| Field | Meaning | At first |
| --- | --- | --- |
| `running` | The job that runs: `pr`, `number`, `kind`, `settings`, `line`, `branch`, `commit`, `run`, and `since` in seconds since 1970 | `null` |
| `done` | The verdict of each job that has had its turn, by `PR-KIND`, such as `5-benchmark` | `{}` |
| `unposted` | Results that are not posted yet, each as pull request and text | `[]` |
| `turns` | When each turn to build was last renewed, by spec number | `{}` |
| `next` | `null`, or `{"ended": ...}` when a benchmark is next (4.6): when that round ended, `null` while it goes on | `null` |

**New files** in `~/.magic-table-jobs/`: `logs/` with one log for each run, `results/` with the saved records and `--out` files, `work/`, the worktree of the running job, and `kept`, only when something could not be saved (4.3).

## 4. Behavior

### 4.1 One round

A round of spec 021 gets these steps before it looks at GitHub:

1. If a job was cut short, deal with it (4.5).
2. Post results that could not be posted before (4.4).

And two more things can keep a job from starting:

- **It has had its turn.** A job has its turn **once for each pull request**, whatever comes out. A later commit does not start it again, not even the one that adds the benchmark file. If the code changed in a way that matters, the owner runs `again`. That is the owner's decision, because otherwise adding the benchmark file would cost another night. The comment names the commit that was measured. Such a job is not listed as waiting.
- **A spec has the turn to build** (4.6). This stops a benchmark, not a format test.

What each job waits for is in the state before one starts. In the same step the state gets `running`, so that a turn to build cannot come in between.

### 4.2 The run

- The commit is fetched and checked out with `git worktree add --detach` in `work/`. The main folder's files and branch are not touched.
- The command of spec 020 runs there, in a process group of its own, with no input, and its output goes to the log. `caffeinate -i` keeps the Mac awake for that long.
- A benchmark still running at 07:00, or a format test after 3 hours, is ended. The night is 23:00 to 07:00, and ending a benchmark then loses its result but gives the Mac back. That is the owner's decision. `hours` keeps most jobs from getting there: 100 rounds took 4.5 hours, so such a job says `hours=5` and starts by 02:00 or waits for the next night. Time in which the Mac slept counts too.
- To end a job, the script sends it an interrupt, as Ctrl+C does, so that it saves what it has. After 60 seconds it kills the job and everything the job started.
- Also after a normal end, whatever the job left behind is ended the same way. A Java that stays would go on playing.
- If something survives even that, the state goes on saying that the job runs, and the next round tries again. So no second job starts next to it.

### 4.3 Saving

- Afterwards the benchmark record or `--out` file is in `results/`, the games are moved to `games/` in the main folder, where the viewer finds them, and `work/` is removed.
- **Nothing is written over.** A game or a record whose name is taken gets a number added, such as `-2`.
- **Nothing is thrown away unsaved.** If a file cannot be saved, `work/` is moved to `kept`, or `kept-2` and so on, and the log of the round says so. The result is still posted, and the next job can start.
- The script does not commit the benchmark file. The owner or an agent copies it from `results/` to the pull request's branch.

### 4.4 The report

- If the queue ended the job, that is the reason, whatever the exit code: after an interrupt `play.py` exits 0 and `tools/formats.py` exits 1.
- Otherwise, a run that ended without an error is judged by `measure.judge`. Its verdict and table are posted.
- Anything else is `no result`, with one of these reasons, or the text `judge` or `saved` gives:

| Reason |
| --- |
| `The code could not be checked out.` |
| `The program ended with an error.` |
| `It was still running at 07:00.` |
| `It ran longer than 3 hours.` |
| `The computer or the queue stopped while it ran.` |

Spec 036 adds one for `stop`.

- The result is written to the state before it is posted. If posting fails, each later round tries again, and the job is not run again. Before each try it looks for a comment with the same first line, so that no result is posted twice.
- Output of the program is never posted, because it holds paths from this computer. It stays in the log.
- A pull request that was closed or merged meanwhile still gets its comment.

### 4.5 A job that was cut short

After a crash, a restart or `kill`, the state still says that a job runs, but its round is gone. The next round ends what is left of the job, saves its games and files as in 4.3, and reports `no result`. It does not start the job again.

What is left is found by the `work/` folder on its command line, together with a program that `games` knows. It is not found by a saved process id, because another program may have been given that number since. So the script ends nothing that the owner started.

Until spec 036 brings `stop`, this is also how to end a job early by hand: Ctrl+C in the round, then `wake` once more.

### 4.6 Taking turns with builds

- `turn build` and the start of a job take the same short lock, so they cannot both go ahead.
- A turn to build lasts 2 hours and is renewed by asking again. So a session that ends without `turn done` holds up benchmarks for 2 hours at most. Different specs can have a turn at the same time.
- Renewing a turn that has not run out always gives `yes`. A new one gives `wait: ` when a benchmark is running, when a game is running that the queue did not start, or when a benchmark is next. "A game" is what `games` finds.
- **A benchmark is next** when the last round found one that only a turn to build was stopping, and that round is still going or ended less than 15 minutes ago. A round that starts a format test goes on until the test is over, so the benchmark keeps its place meanwhile. So at night the running build is finished first, then the benchmark goes, then the next build. By day, builds never wait for a benchmark that has not started.
- A format test and a build do not wait for each other. A format test counts blunders, not time. Only its seconds may be higher.

Nobody has to ask for a turn yet. Spec 036 changes the build skill and says what changes in `~/.claude/loop.md`.

### 4.7 How to build it

The code exists at commit cfcef6f, with tests: `git show cfcef6f:tools/jobs.py`. It has not been reviewed. Take the parts this spec names and leave the rest for 036.

Expect about 220 lines of code on top of 021. Over 300, the builder stops under rule 8. `docs/ARCHITECTURE.md` gets the new files and what a round does.

## 5. Acceptance criteria

- **AC-1** A benchmark does not start by day or while a spec has the turn to build. A format test does.
  Check: tests/test_jobs.py::Round.test_benchmark_waits
- **AC-2** The only things the script writes to GitHub are comments: across a whole round with a stand-in `gh` and `git`, there is no push, merge, review, edit or label.
  Check: tests/test_jobs.py::Round.test_only_comments
- **AC-3** A job runs in a worktree at the exact commit, and the main folder keeps its branch and files.
  Check: tests/test_jobs.py::Run.test_worktree
- **AC-4** Afterwards the record is in `results/`, the games are in the main folder's `games/`, and the worktree is gone, also after an error.
  Check: tests/test_jobs.py::Run.test_cleans_up
- **AC-5** A game or a record whose name is taken gets a number, and the older one stays as it was. When the games cannot be moved, `work/` is kept with the games in it, the result is posted, and the next job runs.
  Check: tests/test_jobs.py::Run.test_loses_nothing
- **AC-6** A job that has had its turn is not started again, after a verdict, after no result, and after a new commit with a new review mark. `again` allows one more.
  Check: tests/test_jobs.py::Run.test_once
- **AC-7** After a `wake` that was killed, the next round ends the leftover job and reports it once.
  Check: tests/test_jobs.py::Run.test_cut_short
- **AC-8** What is ended as a leftover is only a program that `games` knows with `work/` on its command line: not the owner's own game, not an editor with a file of `work/` open, and never the script's own process group.
  Check: tests/test_jobs.py::Run.test_only_its_own
- **AC-9** Each reason in 4.4 is reported once as `no result`. A job the queue ended has that reason with exit code 0 and with 1.
  Check: tests/test_jobs.py::Report.test_no_result
- **AC-10** When posting fails, the next round posts the result without running the job, and a comment that did arrive is not posted twice.
  Check: tests/test_jobs.py::Report.test_post_again
- **AC-11** `comment` gives the text of section 3, and neither it nor a reason holds a path from this computer.
  Check: tests/test_jobs.py::Report.test_text
- **AC-12** `turn build` gives each answer of 4.6, a turn runs out after 2 hours, and `turn done` ends it. A benchmark that is next stays next while a format test runs.
  Check: tests/test_jobs.py::Turns.test_answers
- **AC-13** When `turn build` and the start of a benchmark come at the same moment, exactly one goes ahead.
  Check: tests/test_jobs.py::Turns.test_same_moment

## 6. Context files

- `specs/021-job-queue.md`: the round, the state and the locks that this builds on.
- `specs/036-queue-controls.md`: what comes after. Do not build it here.
- `specs/blocked/021-job-queue.md`: why this was split.
- `specs/020-measuring-jobs.md`: `command`, `saved` and `judge`.
- `tools/finish.py`: what it does with worktrees. It looks for the worktree of a branch, so a detached one is not in its way.
- `play.py`: `main` and `one_game`, for what an interrupt does and what is saved.
- `tools/formats.py`: `main`, for the same.
- `runtime.py`: `ready` unpacks `runtime.zip` in a new worktree. That takes up to a minute, and uses the archive of the commit being tested.

## 7. Open questions

1. **Can the first run for real wait for spec 036?** Until then the tests use stand-ins for `gh` and for the measured program, and the pull request has to say so. The check by hand of version 2 needs `install`, `stop` and `uninstall`, so it is a criterion of 036. Suggestion: yes. Nothing starts by itself before that. What the check finds is fixed in 036, which changes the same file.
