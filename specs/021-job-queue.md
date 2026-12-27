---
id: "021-job-queue"
title: "A queue for the measurements, part 1: say what would run"
version: 3
status: draft
depends_on:
  - "010-pull-request-checks"
  - "020-measuring-jobs"
produces:
  - "tools/jobs.py"
  - "tests/test_jobs.py"
touches:
  - "Makefile"
  - "docs/ARCHITECTURE.md"
---

# Spec 021: A queue for the measurements, part 1: say what would run

## 1. Purpose

A measurement takes from half an hour to a whole night, and today the owner has to start each one at the right moment. A plain script on the owner's Mac will do that: it takes the job a spec names (spec 020), runs it on the exact code of the pull request, and posts the table there. It serves "making small models play better, and measuring every step" in `INTENT.md`.

Version 2 of this spec had all of it, and came out at about 550 lines of code (`specs/blocked/021-job-queue.md`). Now it is three specs:

1. **021, this one:** which jobs there are, and what each one waits for. It prints what it would run and starts nothing.
2. **035:** run one job, report it, and take turns with builds.
3. **036:** install, uninstall, pause, stop and status.

It is a tool for the owner of the repository, like `make finish`. Someone who only plays never needs it.

## 2. Non-goals

- Starting a job, or writing anything to GitHub. That is spec 035.
- Remembering which jobs have had their turn, and turns to build. That is spec 035.
- Running by itself, pausing, and `status`. That is spec 036.
- An agent, or any call to a model.
- Code from a fork, or from anyone but the owner.
- More than one computer, or other systems than macOS.

## 3. Interfaces

**`python3 tools/jobs.py wake`** does one round of the queue. The exit code is 0, also when there is nothing to do, GitHub does not answer, or another round is going. It is 1 when the state cannot be read (4.4). Any other command prints the help to stderr and exits 2.

**`tools/jobs.py`**, the parts that are tested without GitHub, a model or a clock:

    HOME = os.path.expanduser('~/.magic-table-jobs')
    NIGHT = (23, 7)          # hours, local time

    def blocked(pr: dict, pushes: list, spec: dict | None, owner: str) -> str:
        """Why this pull request cannot have a job, or ''. `pr` is from gh, `pushes` from GitHub's activity list, newest first, `spec` is the frontmatter on origin/main."""

    def tonight(now: datetime.datetime, hours: int) -> bool:
        """Is it night, and will `hours` more still be night?"""

    def games(ps: str, ours: int | None) -> bool:
        """Does this output of `ps -A -ww -o pid=,pgid=,command=` show a game or a test that asks the model? Skips the process group `ours`, the queue's own job."""

In this spec the queue has no job of its own, so it passes `None` for `ours`.

**The review mark.** A comment on the pull request, by the owner's account, that holds only this, with the full commit:

    Reviewed: ea8d519adcf1b5d14953303139c620fab3f1bcdd

It says that a review of exactly that commit found nothing left to fix. GitHub's own approval cannot be used, because nobody can approve their own pull request. The watcher posts the mark from the owner's account after a clean review, so the script cannot tell the two apart. **That review is enough to start a job.** That is the owner's decision: the builder has already run the same code on this Mac, and only the owner merges.

**What a round prints**, one line for each job of an open pull request:

    benchmark for spec 025 (pull request 9): its checks have not all passed
    Waiting: benchmark for spec 013 (pull request 5): it runs at night, and needs 5 hours before 07:00
    Would run: format test for spec 022 (pull request 8)

The first kind is a pull request that `blocked` refuses, with its reason. There is at most one `Would run` line, and it comes last.

**Files** in `~/.magic-table-jobs/`, outside the repository: `state.json`, and two empty files for the locks. The state is one JSON object:

| Field | Meaning | At first |
| --- | --- | --- |
| `waiting` | The texts after `Waiting: `, in order | `[]` |
| `looked` | When GitHub last answered, in seconds since 1970 | `0` |
| `notified` | The reason of the last notification, `''` when nothing was wrong since | `''` |

A field that is missing has its first value, because 035 and 036 add more.

## 4. Behavior

### 4.1 One round

1. Take the lock of a round. If another round has it, end at once.
2. Read the open pull requests and the specs on `origin/main`. If GitHub does not answer, say so in one line and end. The state keeps what it had.
3. Look at every job, format tests first, then the lowest pull request, and write down what each one waits for. The first one that nothing stops is the one that would run. The others that nothing stops wait for `one job at a time`.
4. Only when that is in the state, print `Would run: ` and the job. Spec 035 starts it at this point.

A job that has to wait does not hold up the next one.

### 4.2 Which jobs there are

A pull request has a job when all of this is true. Everything about the pull request comes from one answer of GitHub, so its commit, checks and comments belong together.

- It is open, against `main`, and was opened by the owner of the repository. A draft counts, because a pull request may stay a draft only until it is measured.
- Neither its title nor its text starts with `BLOCKED`.
- Its branch is in this repository, not in a fork, and is named `spec/ID`.
- GitHub's activity list says the last change to that branch was by the owner, and left it at this commit. A new branch is listed as `branch_creation`, not `push`, and counts too.
- Spec `ID` is `approved` on `origin/main` and names the job there. **The job and its mark are always read from `origin/main`**, never from the branch, so a branch cannot move its own mark.
- There is at least one check on this commit, and every check has finished with success.
- The owner's account has posted the review mark for this commit.

### 4.3 What must be right before it starts

| Check | Format test | Benchmark |
| --- | --- | --- |
| `measure.ready()`: Java, the model server, the model, its context | yes | yes |
| No game or test that asks the model is running that the queue did not start | yes | yes |
| It is night, and the job's `hours` fit before 07:00 | no | yes |

The first one that is wrong is what the job waits for. The night is 23:00 to 07:00, and `hours` counts real hours, also in a night when the clocks change.

For `measure.ready()` there is also one macOS notification, and no second one until the reason changes. If it was right in between, the same reason is news again. When there is no job, `measure.ready()` is not asked, and there is no notification. Nothing is posted on the pull request, because the job has not failed.

`games` looks at the program and its first arguments. It finds:

- a Python running `play.py`, or one of the tools that ask the model: `formats.py`, `several.py`, `advice.py`, `attacks.py` and `steps.py` (spec 034);
- a Java running `com.dnabusleyllc.magictable.Duel`. This also finds games started from the browser menu or `table.py`;
- a Java whose main class is `com.dnabusleyllc.magictable.app.Engine$Guard`, with `com.dnabusleyllc.magictable.Duel` as its first argument (spec 031).

A shell, an editor or a search whose command only mentions those names does not count. `pgrep -f` gets that wrong.

`ps` is called with `-ww`, because the name comes at the end of a very long command line, which `ps` may otherwise cut.

### 4.4 The state and the locks

- There are two locks. A round holds the first until it ends. Everything that changes the state holds the second, for a moment only. Both go away with their process, so a crash leaves no lock behind.
- The state is written to a second file, which then takes the place of the first. A crash leaves the old state or the new one, never half of one.
- **A state that cannot be read stops the queue**, with a message that says to move `state.json` away. The file is not changed and GitHub is not asked. To start afresh would, from spec 035 on, run and post every job again.
- `gh` and `ps` get 60 seconds and `git` gets 300, and none of them may ask for a password. One that hangs would otherwise stop every later round.

### 4.5 Known limits

A check that GitHub has not listed yet is not seen. A review mark after the first 100 comments may not be seen, and then the job does not start.

### 4.6 How to build it

The code exists on the branch `spec/021-job-queue`, at commit cfcef6f, with the tests. It has not been reviewed. Carry on there: merge `main`, and take out what belongs to 035 and 036. Pull request 26 gets a new title and text without `BLOCKED`. The later specs take their parts from that commit, with `git show cfcef6f:tools/jobs.py`.

Expect about 215 lines of code. Over 300, the builder stops under rule 8. `Makefile` gets the new file in `SOURCES`. `docs/ARCHITECTURE.md` gets the script, its files, and that it starts nothing yet.

## 5. Acceptance criteria

- **AC-1** `blocked` gives `''` for a pull request that meets every point of 4.2, draft or not.
  Check: tests/test_jobs.py::Blocked.test_good
- **AC-2** `blocked` gives a reason when any single point is wrong: closed, another base, another author, `BLOCKED`, a fork, a branch name that is no spec, a last push by someone else or to another commit, a spec that is missing, not approved or without jobs, no checks, a check that failed or is still running, and no review mark.
  Check: tests/test_jobs.py::Blocked.test_each_reason
- **AC-3** A review mark counts only from the owner, for the full current commit, and alone in its comment.
  Check: tests/test_jobs.py::Blocked.test_review_mark
- **AC-4** The job comes from `origin/main`, also when the branch's own spec has another mark.
  Check: tests/test_jobs.py::Round.test_mark_from_main
- **AC-5** Format tests come before benchmarks, then the lowest pull request. One that has to wait, such as a benchmark by day, does not hold up the next. What each waits for is in the state before the round names the one it would run.
  Check: tests/test_jobs.py::Round.test_order
- **AC-6** With no job, a round names nothing to run, posts nothing and exits 0. The same when GitHub does not answer.
  Check: tests/test_jobs.py::Round.test_nothing_to_do
- **AC-7** When `measure.ready()` finds something, nothing would run, nothing is posted, and there is one notification until the reason changes.
  Check: tests/test_jobs.py::Round.test_not_ready
- **AC-8** `tonight` is right at 22:59, 23:00, 03:00 and 03:01 for 4 hours, across midnight, and by day.
  Check: tests/test_jobs.py::Night.test_edges
- **AC-9** `games` finds the framework Python of Homebrew running each script of 4.3, and Java running `Duel`, also behind `Engine$Guard`. It does not find the queue's own job, or a shell or an editor whose command mentions them.
  Check: tests/test_jobs.py::Games.test_processes
- **AC-10** With a job that nothing stops, a round prints `Would run` for it and starts no program of the pull request. With stand-ins for `gh` and `git`, all it asks of them is to read and to fetch.
  Check: tests/test_jobs.py::Round.test_starts_nothing
- **AC-11** A `state.json` that is empty, cut off or not an object stops `wake` with exit code 1 and a message without a path from this computer. The file stays as it was, and `gh` is not called.
  Check: tests/test_jobs.py::State.test_broken
- **AC-12** While one round is going, a second one ends at once with exit code 0 and does not ask GitHub.
  Check: tests/test_jobs.py::State.test_one_round
- **AC-13** A command that does not exist exits 2.
  Check: tests/test_jobs.py::State.test_wrong_command
- **AC-14** It reads the real GitHub.
  Check: manual: with an open pull request for an approved spec that names a job, run `python3 tools/jobs.py wake`. It says that the review mark is missing. Post the mark and run it again: it now says `Would run`, or what the job waits for. Nothing starts and nothing is posted.

## 6. Context files

- `specs/blocked/021-job-queue.md`: why this was split, and which criterion went where.
- `specs/035-run-one-job.md` and `specs/036-queue-controls.md`: what is built on this. Do not build it here.
- `specs/020-measuring-jobs.md` and `tools/measure.py`: the job lines and `ready`.
- `tools/finish.py`: how this repository calls `git`.
- `tools/speccheck.py`: `frontmatter`.

## 7. Open questions

1. **Should `games` also find the other tests that ask the model?** Version 2 named only `play.py` and `formats.py`. Since then `several.py`, `advice.py` and `attacks.py` were added, and `steps.py` comes with spec 034. Next to one of those, a benchmark would share the model and play slower. Suggestion: yes, all of them, as written in 4.3. The next tool of that kind has to be added to the list.
2. **Should a wrong command exit 2?** The code does it and version 2 did not say. Suggestion: yes, as most programs do. It sets it apart from 1.
3. **Is it all right to carry on with the branch and pull request 26?** The watcher skips a spec that already has a branch, so it will not pick up 021 by itself. Suggestion: yes. Tell the watcher to carry on with it once 021 is approved.
4. **Are the two limits in 4.5 acceptable?** The mark comes after a review, so by then the checks have long been listed. Suggestion: yes, and the script stays shorter.
