---
id: "035-run-one-job"
title: "A queue for the measurements, part 2: run one job and report it"
version: 2
status: draft
depends_on:
  - "021-job-queue"
produces: []
touches:
  - "tools/jobs.py"
  - "tests/test_jobs.py"
  - "docs/ARCHITECTURE.md"
  - "specs/021-job-queue.md"
---

# Spec 035: A queue for the measurements, part 2: run one job and report it

## 1. Purpose

Spec 021 says which measurement would run. This spec runs it: on the exact code of the pull request, and with the result as a comment there. It also lets builds and benchmarks take turns, because a build next to a benchmark slows Forge's AI, which plays against a clock. It serves "making small models play better, and measuring every step" in `INTENT.md`.

Nothing runs by itself yet. A round still has to be started by hand, until spec 036 installs the queue. The results it posts are public.

Version 2 makes it safer, because from here on the queue runs code. A job also needs a word given on this Mac (4.8), the measured program gets only a few environment variables (4.2), and a round reads the specs of one exact commit (4.9). The first and the last change code of spec 021.

## 2. Non-goals

- Installing, pausing, `stop` and `status`. That is spec 036.
- Any change to which jobs there are, or to what they wait for, other than the points in 4.1, 4.8 and 4.9.
- An agent, or any call to a model other than the one being measured.
- Merging, approving, reviewing, pushing, committing, or changing a spec or a pull request in any way except by adding a comment.
- Protecting the computer from the code it runs. That code is the owner's and runs with the owner's rights, as when started by hand. The short list of variables in 4.2 keeps keys out of its environment, but it can still read the owner's files and change the state of the queue.
- Loading the model, or starting LM Studio.
- More than one job at a time.
- Stopping the owner from starting a game or a build by hand while a job runs.
- Resuming a job that was cut short.

## 3. Interfaces

**`python3 tools/jobs.py COMMAND`**, new commands:

| Command | What it does | Exit code |
| --- | --- | --- |
| `cleared COMMIT` | Says on this Mac that a review of exactly this commit found nothing left to fix (4.8). `COMMIT` is the full 40 characters, in lower case. | 0, also when it was cleared before |
| `again PR KIND` | Lets a job that has had its turn run once more. The only way to repeat one. | 0, or 1 if it has no result yet |
| `turn build NNN` | Asks for, or renews, the turn to build spec NNN. Prints `yes`, or `wait: ` and the reason. | 0 for yes, 1 for wait |
| `turn done NNN` | Gives that turn back | 0 |

`wake` now runs the job instead of printing `Would run`, and stays until the job is over. `KIND` is `format-test` or `benchmark`. A `COMMIT` of any other shape is a wrong command: it prints the help to stderr, exits 2 and changes nothing.

**`tools/jobs.py`**, new parts that are tested without GitHub, a model or a clock:

    FORMAT_HOURS = 3         # the longest a format test may take
    BUILD_HOURS = 2          # how long a turn to build lasts without being renewed

    def blocked(pr: dict, pushes: list, spec: dict | None, owner: str, cleared: list) -> str:
        """Why this pull request cannot have a job, or ''. `pr` is from gh, `pushes` from GitHub's activity list, newest first, `spec` is the frontmatter on GitHub's main, `cleared` the commits that were cleared on this Mac."""

    def comment(number: str, kind: str, commit: str, line: str, run: str, verdict: str, body: str) -> str:
        """The text to post. `number` is the spec's, `body` the table or the reason, `run` is like '5-benchmark 20261226-230512', with the pull request first. `verdict` is 'no result' when there is none."""

`blocked` is the function of spec 021 with one more argument.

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
| `cleared` | The full commits that were cleared on this Mac | `[]` |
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

And three more things can keep a job from starting:

- **Its commit was not cleared on this Mac** (4.8).
- **It has had its turn.** A job has its turn **once for each pull request**, whatever comes out. A later commit does not start it again, not even the one that adds the benchmark file. If the code changed in a way that matters, the owner runs `again`. That is the owner's decision, because otherwise adding the benchmark file would cost another night. The comment names the commit that was measured. Such a job is not listed as waiting.
- **A spec has the turn to build** (4.6). This stops a benchmark, not a format test.

What each job waits for is in the state before one starts. In the same step the state gets `running`, so that a turn to build cannot come in between.

### 4.2 The run

- The commit is fetched and checked out with `git worktree add --detach` in `work/`. It is the commit that was cleared, named by its 40 characters and never by its branch. The main folder's files and branch are not touched.
- The command of spec 020 runs there, in a process group of its own, with no input, and its output goes to the log.
- **It gets only the environment variables it needs:** `PATH`, `HOME`, `JAVA`, `TMPDIR`, `LANG` and every `LC_*`. Each has the value that the queue has, and one that the queue does not have is left out. Nothing else is passed on, such as `GH_TOKEN`, an API key or `SSH_AUTH_SOCK`. The list says what is allowed, not what is taken out, so a new secret is kept back without anyone thinking of it. `JAVA_HOME` is not on it: who needs another Java than the one in `PATH` sets `JAVA`, as `README.md` says.
- `caffeinate -i` keeps the Mac awake for as long as the job runs.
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

Three things in it are older than this version, so do not take them over: it passes the whole environment on and adds two `PYTHON` variables, it reads the specs from `origin/main`, and it knows nothing of `cleared`. The `PYTHON` variables are not needed, because the programs flush the lines that show how far they are. `blocked` and `_look` on `main` are also newer than the ones there.

The first run for real is AC-7 of spec 036, because it needs `install`, `stop` and `uninstall`. That is the owner's decision. Until then the tests use stand-ins for `gh` and for the measured program, and the pull request has to say so. What that run finds is fixed in 036.

Expect about 240 lines of code on top of 021. Over 300, the builder stops under rule 8. `docs/ARCHITECTURE.md` gets the new files and what a round does, and its paragraph on pull requests under "Trust boundaries" gets 4.2, 4.8 and 4.9.

### 4.8 Cleared on this Mac

A job starts only if both are there, for the exact commit of the pull request:

1. the review mark on GitHub, as in spec 021;
2. the same commit in `cleared`, in the state on this Mac.

**The mark alone is not enough.** Whoever gets hold of the owner's GitHub account, or of a token for it, can push code and post the mark. They cannot write to `~/.magic-table-jobs/`. This replaces the sentence "That review is enough to start a job" of spec 021.

- `cleared` changes the state under its short lock, like everything else that does. It does not ask GitHub or git, and does not check that the commit exists. A commit that is there already is not added again, and none is ever taken out.
- It works while a round is going and while a job runs. It starts nothing: the next round does.
- When the state cannot be read, it exits 1 as in 4.4 of spec 021, and nothing is cleared. After `state.json` was moved away, every commit has to be cleared again.
- A new commit on the pull request has to be reviewed, marked and cleared anew. `again` does not replace that.
- Nothing that comes from GitHub ever adds to `cleared`, and no round does.

Until spec 036, the owner runs it by hand after a review. From then on the watcher does.

### 4.9 What changes in the code of spec 021

Spec 021 is implemented. In `tools/jobs.py` this changes, and nothing else that it does:

| Where | Today | From now on |
| --- | --- | --- |
| `blocked` | Four arguments. The review mark is the last thing it checks. | A fifth argument, `cleared`. After the review mark it checks that the commit is in it. The reason is `its commit was not cleared on this Mac`. |
| `_look`, before the fetch | Asks `git ls-remote origin refs/heads/main` only to see that `main` exists | Takes the commit from the line of that answer that names exactly `refs/heads/main`. No such line, or no 40 characters, counts as `origin has no main`. |
| `_look`, the fetch | Fetches `refs/heads/main` into `refs/magic-table/main` | Fetches that commit, by its 40 characters, into the same ref. The other options stay. |
| `_spec` | Reads `refs/magic-table/main:specs/ID.md` | Reads `COMMIT:specs/ID.md`, with the commit of this round |
| `_EMPTY`, `_main` and the help | | The new field and the new commands |

- **All specs of a round come from the one commit that GitHub named for `main`.** A name can be moved between the fetch and the reading, by another program or another git. A commit cannot change. `refs/magic-table/main` stays only so that git keeps what was fetched, and nothing reads it.
- If `main` moves on after GitHub named the commit, the round goes on with that commit, and the next round sees the new one. If the commit cannot be fetched, the round says that GitHub does not answer, and ends.
- The tests of spec 021 stay. Those that call `blocked` or expect `Would run` also clear the commit.
- `specs/021-job-queue.md` goes to version 4 in the same pull request, still `implemented`: the signature of `blocked`, the review mark in section 3, and 4.1 and 4.2 say what is true now and name this spec.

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
- **AC-6** A job that has had its turn is not started again, after a verdict, after no result, and after a new commit that has a new review mark and was cleared. `again` allows one more.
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
- **AC-14** With a review mark but a commit that was not cleared, no job starts and the round says `its commit was not cleared on this Mac`. The same when only another commit was cleared, such as the one before the last push. With the commit cleared but no mark, no job starts either. With both, it does.
  Check: tests/test_jobs.py::Clear.test_both_are_needed
- **AC-15** `cleared` writes the commit to the state once, also when it is run twice, keeps every other field, and calls neither `gh` nor `git`. A short commit, capital letters, a branch name, no commit or two commits exit 2 and change nothing.
  Check: tests/test_jobs.py::Clear.test_command
- **AC-16** The measured program is given `PATH`, `HOME`, `JAVA`, `TMPDIR`, `LANG` and `LC_*` as the queue has them, and nothing else, with `GH_TOKEN`, `SSH_AUTH_SOCK` and a variable with a made-up name set for the queue. One of these that is not set is left out.
  Check: tests/test_jobs.py::Run.test_environment
- **AC-17** A round reads the specs of the commit that GitHub named for `main`: also when `refs/magic-table/main` is moved to a commit with another job right after the fetch, and when `main` moves on at GitHub between the question and the fetch.
  Check: tests/test_jobs.py::Round.test_main_by_commit

## 6. Context files

- `specs/021-job-queue.md` and `tools/jobs.py`: the round, the state and the locks that this builds on, and the code that 4.9 changes.
- `specs/036-queue-controls.md`: what comes after. Do not build it here.
- `specs/blocked/021-job-queue.md`: why this was split.
- `specs/020-measuring-jobs.md`: `command`, `saved` and `judge`.
- `tools/finish.py`: what it does with worktrees. It looks for the worktree of a branch, so a detached one is not in its way.
- `play.py`: `main` and `one_game`, for what an interrupt does and what is saved.
- `tools/formats.py`: `main`, for the same.
- `runtime.py`: `ready` unpacks `runtime.zip` in a new worktree. That takes up to a minute, and uses the archive of the commit being tested.

## 7. Open questions

None
