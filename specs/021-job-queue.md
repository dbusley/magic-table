---
id: "021-job-queue"
title: "A queue that runs the measurements unattended"
version: 1
status: draft
depends_on:
  - "010-pull-request-checks"
  - "020-measuring-jobs"
produces:
  - "tools/jobs.py"
  - "tests/test_jobs.py"
touches:
  - "Makefile"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
  - ".claude/skills/build-spec/SKILL.md"
---

# Spec 021: A queue that runs the measurements unattended

## 1. Purpose

A measurement takes from half an hour to a whole night, and today the owner has to start each one at the right moment. This spec adds a plain script that does it on the owner's Mac: it takes the job a spec names (spec 020), runs it on the exact code of the pull request, and posts the table there. It serves "making small models play better, and measuring every step" in `INTENT.md`.

It is a tool for the owner of the repository, like `make finish`. Someone who only plays never needs it, and it does nothing until it is installed. The results it posts are public.

## 2. Non-goals

- An agent, or any call to a model other than the one being measured.
- Merging, approving, reviewing, pushing, committing, or changing a spec or a pull request in any way except by adding a comment.
- Code from a fork, or from anyone but the owner.
- Protecting the computer from the code it runs. That code is the owner's and runs with the owner's rights, as when started by hand.
- Loading the model, or starting LM Studio.
- More than one job at a time, more than one computer, or other systems than macOS.
- Stopping the owner from starting a game or a build by hand while a job runs.
- Resuming a job that was cut short.

## 3. Interfaces

**`python3 tools/jobs.py COMMAND`**

| Command | What it does | Exit code |
| --- | --- | --- |
| `install` | Starts the queue and ends a pause: a launchd agent that runs `wake` every 5 minutes, also after a restart, while the owner is logged in | 0 |
| `uninstall` | Does what `stop` does, waits for the job to end, and removes the agent. Keeps the results. | 0 |
| `status` | Prints what is running, what waits and why, and the last results. Never uses the network. | 0 |
| `pause` | No new job starts. A running job goes on. | 0 |
| `resume` | Ends a pause | 0 |
| `stop` | Ends the running job within about a minute, and pauses | 0 |
| `again PR KIND` | Lets a job that has had its turn run once more. The only way to repeat one. | 0, or 1 if it has no result yet |
| `turn build NNN` | Asks for, or renews, the turn to build spec NNN. Prints `yes`, or `wait: ` and the reason. | 0 for yes, 1 for wait |
| `turn done NNN` | Gives that turn back | 0 |
| `wake` | One round of the queue. launchd runs it. | 0 |

**`tools/jobs.py`**, the parts that are tested without GitHub, a model or a clock:

    HOME = os.path.expanduser('~/.magic-table-jobs')
    NIGHT = (23, 7)          # hours, local time
    FORMAT_HOURS = 3         # the longest a format test may take
    BUILD_HOURS = 2          # how long a turn to build lasts without being renewed

    def blocked(pr: dict, pushes: list, spec: dict | None, owner: str) -> str:
        """Why this pull request cannot have a job, or ''. `pr` is from gh, `pushes` from GitHub's activity list, newest first, `spec` is the frontmatter on origin/main."""

    def tonight(now: datetime.datetime, hours: int) -> bool:
        """Is it night, and will `hours` more still be night?"""

    def games(ps: str, ours: int | None) -> bool:
        """Does this output of `ps -axo pid=,pgid=,command=` show a game or a format test? Skips the process group `ours`, the queue's own job."""

    def comment(number: str, kind: str, commit: str, line: str, run: str, verdict: str, body: str) -> str:
        """The text to post. `number` is the spec's, `body` the table or the reason, `run` is like '5-benchmark 20261226-230512', with the pull request first. `verdict` is 'no result' when there is none."""

    def agent() -> dict:
        """The launchd agent, as plistlib writes it."""

**The agent** is `com.dnabusleyllc.magic-table-jobs`, in `~/Library/LaunchAgents/`. It runs the Python and the main folder's `tools/jobs.py` that were used to install it, with `StartInterval` 300 and `ProcessType` `Interactive`. Without that last key macOS slows the job down, and Forge's AI plays against a clock. It gets the `PATH`, and `JAVA` if set, of the terminal it was installed from, because launchd knows neither Homebrew nor `gh`. The file is never committed.

**The review mark.** A comment on the pull request, by the owner's account, that holds only this, with the full commit:

    Reviewed: ea8d519adcf1b5d14953303139c620fab3f1bcdd

It says that a review of exactly that commit found nothing left to fix. GitHub's own approval cannot be used, because nobody can approve their own pull request.

**The comment with a result**

    <!-- magic-table-job 5-benchmark 20261226-230512 -->
    **Benchmark for spec 013: too close to call**

    (the table of spec 020)

    Commit ea8d519adcf1b5d14953303139c620fab3f1bcdd. Job: `benchmark ada=red ben=control_lantern games=100 hours=5 plain-above=12 help-above=46`
    Run by tools/jobs.py. It does not merge or approve. The owner decides.

Without a result, the first line in bold ends in `no result`, and the reason and `It will not be run again by itself.` stand in place of the table. A format test is called `Format test`.

**What `status` prints**, for example:

    Running: benchmark for spec 013 (pull request 5, ea8d519) since 23:05. Game 41 (plain): Ben won on turn 9
    Waiting: format test for spec 022 (pull request 8): one job at a time
    Last: format test for spec 013 (pull request 5): pass
    Last looked at GitHub: 23:05

It starts with `Paused.` or `Not installed.` when that is so. Outside a running job it adds `The queue has not woken since HH:MM.` when that is more than 15 minutes ago.

**Files** in `~/.magic-table-jobs/`, outside the repository: the state, one log for each run, `results/` with the saved records and `--out` files, and `work/`, the worktree of the running job.

## 4. Behavior

### 4.1 One round

`wake` does this and ends. It stays until the job it started is over, and launchd starts no second one meanwhile. A second `wake` by hand finds the lock taken and ends at once.

1. If a job was cut short, deal with it (4.6).
2. Post results that could not be posted before (4.5).
3. If paused, end.
4. Read the open pull requests and the specs on `origin/main`. If GitHub does not answer, note it and end.
5. Look at every job, format tests first, then the lowest pull request, and write down what each one waits for. Only then start the first one that nothing stops. If there is none, end.

### 4.2 Which jobs there are

A pull request has a job when all of this is true. Everything about the pull request comes from one answer of GitHub, so its commit, checks and comments belong together.

- It is open, against `main`, and was opened by the owner of the repository. A draft counts, because a pull request may stay a draft only until it is measured.
- Neither its title nor its text starts with `BLOCKED`.
- Its branch is in this repository, not in a fork, and is named `spec/ID`.
- GitHub's activity list says the last change to that branch was by the owner, and left it at this commit. A new branch is listed as `branch_creation`, not `push`, and counts too.
- Spec `ID` is `approved` on `origin/main` and names the job there. **The job and its mark are always read from `origin/main`**, never from the branch, so a branch cannot move its own mark.
- There is at least one check on this commit, and every check has finished with success.
- The owner's account has posted the review mark for this commit.
- This pull request has had no job of this kind yet, or the owner ran `again`.

A job has its turn **once for each pull request**, whatever comes out. A later commit does not start it again, not even the one that adds the benchmark file. If the code changed in a way that matters, the owner runs `again`.

### 4.3 What must be right before it starts

| Check | Format test | Benchmark |
| --- | --- | --- |
| `measure.ready()`: Java, the model server, the model, its context | yes | yes |
| No game or format test is running that the queue did not start | yes | yes |
| It is night, and the job's `hours` fit before 07:00 | no | yes |
| Nobody has the turn to build | no | yes |

If one is wrong, nothing starts, and the next round looks again. `status` and the log give the reason. For `measure.ready()` there is also one macOS notification, and no second one until the reason changes. Nothing is posted on the pull request, because the job has not failed.

`games` looks at the program and its first arguments: a Python running `play.py` or `formats.py`, or a Java running `com.dnabusleyllc.magictable.Duel`. The last one also finds games started from the browser menu or `table.py`. A shell whose command only mentions those names does not count. `pgrep -f` gets that wrong.

### 4.4 The run

- The commit is fetched and checked out with `git worktree add --detach` in `work/`. The main folder's files and branch are not touched.
- The command of spec 020 runs there, with no input, and its output goes to the log. `caffeinate -i` keeps the Mac awake for that long. It cannot help on battery with the lid closed, and `README.md` says to leave the Mac plugged in and open.
- A benchmark still running at 07:00, or a format test after 3 hours, is ended.
- To end a job, the script sends it an interrupt, as Ctrl+C does, so that it saves what it has. After 60 seconds it kills the job and everything the job started.
- Afterwards the benchmark record or `--out` file is copied to `results/`, the games are moved to `games/` in the main folder, where the viewer finds them, and `work/` is removed.

The script does not commit the benchmark file. The owner or an agent copies it from `results/` to the pull request's branch.

### 4.5 The report

- If the queue ended the job, that is the reason, whatever the exit code: after an interrupt `play.py` exits 0 and `tools/formats.py` exits 1.
- Otherwise, a run that ended without an error is judged by `measure.judge`. Its verdict and table are posted.
- Anything else is `no result`, with one of these reasons, or the text `judge` or `saved` gives:

| Reason |
| --- |
| `The code could not be checked out.` |
| `The program ended with an error.` |
| `It was still running at 07:00.` |
| `It ran longer than 3 hours.` |
| `The owner stopped it.` |
| `The computer or the queue stopped while it ran.` |

- The result is written to the state before it is posted. If posting fails, each later round tries again, also when paused, and the job is not run again. Before each try it looks for a comment with the same first line, so that no result is posted twice.
- Output of the program is never posted, because it holds paths from this computer. It stays in the log.
- A pull request that was closed or merged meanwhile still gets its comment.

### 4.6 A job that was cut short

After a crash, a restart or `kill`, the state still says that a job runs, but its `wake` is gone. The next round ends what is left of the job, saves its games and files as in 4.4, and reports `no result`. It does not start the job again.

### 4.7 Taking turns with builds

- `turn build` and the start of a job take the same short lock, so they cannot both go ahead.
- A turn to build lasts 2 hours and is renewed by asking again. So a session that ends without `turn done` holds up benchmarks for 2 hours at most. Different specs can have a turn at the same time.
- Renewing a turn that has not run out always gives `yes`. A new one gives `wait: ` when a benchmark is running, when a game is running that the queue did not start, or when a benchmark is next.
- **A benchmark is next** when the last round found one that only a turn to build was stopping, and that round is still going or ended less than 15 minutes ago. A round that starts a format test goes on until the test is over, so the benchmark keeps its place meanwhile. So at night the running build is finished first, then the benchmark goes, then the next build. By day, builds never wait for a benchmark that has not started.
- A format test and a build do not wait for each other. A format test counts blunders, not time. Only its seconds may be higher.

`.claude/skills/build-spec/SKILL.md` gets one step at the start, and the same before each `make verify`: run `python3 tools/jobs.py turn build NNN` in the main folder, and stop and say so if it answers `wait`. So a build the owner starts by hand counts too. The skill does not give the turn back, because a review may follow.

### 4.8 What changes in `~/.claude/loop.md`

That file is on the owner's computer and not in this repository. **The owner changes it after this spec is merged**, because the command does not exist before. The builder does not.

1. Under "Pick", the last point, with `pgrep`, becomes:

        - If there is none, say so in one line and stop.
        - Otherwise run "python3 tools/jobs.py turn build NNN" in the main folder. If it
          answers "wait", say its line and stop.

2. At the end of "Build it with subagents":

        Run the same "turn build NNN" before every builder and every reviewer, and on
        every run where one is still working or where you carry on with an unfinished
        branch. If it answers "wait", start no builder or reviewer, say its line and
        stop. The next run carries on.

3. After the paragraph that opens the pull request:

        If the last review was clean, post a comment that holds only "Reviewed: " and
        the full commit that the reviewer read. If there is any commit after that
        review, do not post it: have the new commit reviewed first. Never post it on a
        pull request that starts with BLOCKED.
        If the spec has "jobs", say in the pull request that the queue will measure it.
        Then run "python3 tools/jobs.py turn done NNN", also when the pull request is
        BLOCKED.

4. The line that starts with "Never approve" gets: `Never run a benchmark or a format test, or any command of tools/jobs.py except "turn".`

5. Under "First", the last point gets, before `Run "git pull --ff-only"`:

        Run "python3 tools/jobs.py turn build NNN" first, because make finish runs all
        the tests. If it answers "wait", say its line and leave this for a later run.
        Afterwards run "turn done NNN", also when finish refuses.

Expect about 290 lines of code. That is close to the limit, so the builder stops under rule 8 rather than go over it. `Makefile` gets the new file in `SOURCES`. `README.md` says how to install, watch, pause, stop and remove the queue. `docs/ARCHITECTURE.md` gets the script and its files. `specs/README.md` gets the review mark and the measurement in steps 5 and 6 of "The loop". The steps keep their numbers, because a test reads step 7.

## 5. Acceptance criteria

- **AC-1** `blocked` gives `''` for a pull request that meets every point of 4.2 that it can see, draft or not.
  Check: tests/test_jobs.py::Blocked.test_good
- **AC-2** `blocked` gives a reason when any single point is wrong: closed, another base, another author, `BLOCKED`, a fork, a branch name that is no spec, a last push by someone else or to another commit, a spec that is missing, not approved or without jobs, no checks, a check that failed or is still running, and no review mark.
  Check: tests/test_jobs.py::Blocked.test_each_reason
- **AC-3** A review mark counts only from the owner, for the full current commit, and alone in its comment.
  Check: tests/test_jobs.py::Blocked.test_review_mark
- **AC-4** The job comes from `origin/main`, also when the branch's own spec has another mark.
  Check: tests/test_jobs.py::Round.test_mark_from_main
- **AC-5** Format tests come before benchmarks, then the lowest pull request, one that has to wait does not hold up the next, and what each waits for is written down before one starts.
  Check: tests/test_jobs.py::Round.test_order
- **AC-6** With no job, a round starts nothing, posts nothing and exits 0. The same when GitHub does not answer.
  Check: tests/test_jobs.py::Round.test_nothing_to_do
- **AC-7** When `measure.ready()` finds something, nothing starts, nothing is posted, and there is one notification until the reason changes.
  Check: tests/test_jobs.py::Round.test_not_ready
- **AC-8** `tonight` is right at 22:59, 23:00, 03:00 and 03:01 for 4 hours, across midnight, and by day.
  Check: tests/test_jobs.py::Night.test_edges
- **AC-9** A benchmark does not start by day or while a spec has the turn to build. A format test does.
  Check: tests/test_jobs.py::Round.test_benchmark_waits
- **AC-10** `games` finds the framework Python of Homebrew running `play.py` or `formats.py`, and Java running `Duel`. It does not find the queue's own job, or a shell or an editor whose command mentions them.
  Check: tests/test_jobs.py::Games.test_processes
- **AC-11** A job runs in a worktree at the exact commit, and the main folder keeps its branch and files.
  Check: tests/test_jobs.py::Run.test_worktree
- **AC-12** Afterwards the record is in `results/`, the games are in the main folder's `games/`, and the worktree is gone, also after an error.
  Check: tests/test_jobs.py::Run.test_cleans_up
- **AC-13** A job that has had its turn is not started again, after a verdict, after no result, and after a new commit with a new review mark. `again` allows one more.
  Check: tests/test_jobs.py::Run.test_once
- **AC-14** Each reason in 4.5 is reported once as `no result`. A job the queue ended has that reason with exit code 0 and with 1.
  Check: tests/test_jobs.py::Report.test_no_result
- **AC-15** When posting fails, the next round posts the result without running the job, and a comment that did arrive is not posted twice.
  Check: tests/test_jobs.py::Report.test_post_again
- **AC-16** `comment` gives the text of section 3, and neither it nor a reason holds a path from this computer.
  Check: tests/test_jobs.py::Report.test_text
- **AC-17** `stop` ends a stand-in job with an interrupt, kills one that ignores it with everything it started, and leaves the queue paused. `pause` leaves a running job alone.
  Check: tests/test_jobs.py::Control.test_pause_and_stop
- **AC-18** After a `wake` that was killed, the next round ends the leftover job and reports it once.
  Check: tests/test_jobs.py::Run.test_cut_short
- **AC-19** `turn build` gives each answer of 4.7, a turn runs out after 2 hours, and `turn done` ends it. A benchmark that is next stays next while a format test runs.
  Check: tests/test_jobs.py::Turns.test_answers
- **AC-20** When `turn build` and the start of a benchmark come at the same moment, exactly one goes ahead.
  Check: tests/test_jobs.py::Turns.test_same_moment
- **AC-21** `status` prints the lines of section 3 for each state and makes no network call.
  Check: tests/test_jobs.py::Control.test_status
- **AC-22** The only things the script writes to GitHub are comments: across a whole round with a stand-in `gh` and `git`, there is no push, merge, review, edit or label.
  Check: tests/test_jobs.py::Round.test_only_comments
- **AC-23** `agent` has the interval, `ProcessType` `Interactive`, and the `PATH` it was installed with.
  Check: tests/test_jobs.py::Control.test_agent
- **AC-24** It works for real.
  Check: manual: install it with Gemma 3 4B loaded, and use a test pull request with a format test of 1 sample. Within about 5 minutes `status` shows it running. Run `stop`: within about a minute it ends, and the pull request gets one comment with `no result`. Run `resume` and `again`: the table arrives. Then unload the model and run `again`: one notification, and nothing starts. Let one short benchmark run at night, and replay one of its games with `python3 viewer.py`. Run `uninstall`: `launchctl list` no longer shows it.

## 6. Context files

- `specs/020-measuring-jobs.md`: the job lines, `ready`, `command` and `judge`.
- `tools/finish.py`: how this repository calls `git` and `gh`, and what it does with worktrees. It looks for the worktree of a branch, so a detached one is not in its way.
- `play.py`: `main` and `one_game`, for what an interrupt does and what is saved.
- `tools/formats.py`: `main`, for the same.
- `runtime.py`: `ready` unpacks `runtime.zip` in a new worktree. That takes up to a minute, and uses the archive of the commit being tested.
- `AGENT_PROTOCOL.md` and `.claude/skills/build-spec/SKILL.md`: how a build goes.
- `man launchd.plist`: `StartInterval` and `ProcessType`.

## 7. Open questions

1. **Is a clean review by the watcher's reviewer enough to run the code, or do you want to look first?** The watcher posts the review mark from your account, so the script cannot tell you and the watcher apart. *Suggestion: the watcher's review is enough. The builder has already run the same code on this Mac, and only you merge. If you would rather decide yourself, leave point 3 of 4.8 out of `loop.md` and post the mark by hand.*
2. **Is 23:00 to 07:00 your night, and should a benchmark that is not done by 07:00 be ended?** Ending it loses up to a night's work, but the Mac is yours again. `hours` keeps most jobs from getting there: the last run of 100 rounds took 4.5 hours, so the examples say `hours=5`, and such a job starts by 02:00 or waits for the next night. *Suggestion: yes to both.*
3. **Should a new commit after a measurement start it again?** As written it does not, or adding the benchmark file would cost another night. The price is that you must run `again` after a real fix. *Suggestion: keep it as written. The comment names the commit it measured.*
