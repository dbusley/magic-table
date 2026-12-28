---
id: "036-queue-controls"
title: "A queue for the measurements, part 3: install, pause, stop and status"
version: 2
status: draft
depends_on:
  - "035-run-one-job"
produces: []
touches:
  - "tools/jobs.py"
  - "tests/test_jobs.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
  - ".claude/skills/build-spec/SKILL.md"
---

# Spec 036: A queue for the measurements, part 3: install, pause, stop and status

## 1. Purpose

After specs 021 and 035, a round of the queue finds a measurement, runs it and reports it, but somebody has to start each round. This spec lets the Mac do that every 5 minutes, and gives the owner the means to see what it does and to stop it. It serves "making small models play better, and measuring every step" in `INTENT.md`.

It does nothing until the owner installs it.

Version 2 goes with version 2 of spec 035: the watcher clears a commit on this Mac after a clean review, because the review mark on GitHub alone no longer starts a job.

## 2. Non-goals

- Any change to which jobs there are, how one runs, or what is posted, other than the reason for `stop`.
- Other systems than macOS.
- Running while nobody is logged in.
- Loading the model, or starting LM Studio.
- Changing `~/.claude/loop.md`. The owner does that (4.6).

## 3. Interfaces

**`python3 tools/jobs.py COMMAND`**, new commands:

| Command | What it does | Exit code |
| --- | --- | --- |
| `install` | Starts the queue and ends a pause: a launchd agent that runs `wake` every 5 minutes, also after a restart, while the owner is logged in | 0, or 1 when it refuses (4.1) |
| `uninstall` | Does what `stop` does, waits for the job to end, and removes the agent. Keeps the results. | 0 |
| `status` | Prints what is running, what waits and why, and the last results. Never uses the network. | 0 |
| `pause` | No new job starts. A running job goes on. | 0 |
| `resume` | Ends a pause | 0 |
| `stop` | Ends the running job within about a minute, and pauses | 0 |

**`tools/jobs.py`**, a new part that is tested without launchd:

    def agent() -> dict:
        """The launchd agent, as plistlib writes it."""

**The agent** is `com.dnabusleyllc.magic-table-jobs`, in `~/Library/LaunchAgents/`. It runs the Python and the main folder's `tools/jobs.py` that were used to install it, with `StartInterval` 300 and `ProcessType` `Interactive`. Without that last key macOS slows the job down, and Forge's AI plays against a clock. It gets the `PATH`, and `JAVA` if set, of the terminal it was installed from, because launchd knows neither Homebrew nor `gh`. No other variable goes into the file, so no key ends up in it. `StandardOutPath` and `StandardErrorPath` are `queue.log` in `~/.magic-table-jobs/`. The file is never committed.

**What `status` prints**, for example:

    Running: benchmark for spec 013 (pull request 5, ea8d519) since 23:05. Game 41 (plain): Ben won on turn 9
    Waiting: format test for spec 022 (pull request 8): one job at a time
    Last: format test for spec 013 (pull request 5): pass
    Last looked at GitHub: 23:05

- It starts with `Not installed.` or `Paused.` when that is so, or with both, in this order.
- The end of the first line is the last line of the job's log that is not indented.
- There is a `Last` line for each of the last three results, the newest first.
- Before the first look it says `Last looked at GitHub: never`.
- Outside a running job it adds `The queue has not woken since HH:MM.` when that is more than 15 minutes ago.

**New fields of the state.** A state written by spec 035 has none of them, and still works.

| Field | Meaning | At first |
| --- | --- | --- |
| `paused` | Is the queue paused? | `false` |
| `last` | The texts after `Last: `, at most three | `[]` |
| `woke` | When a round last started or ended, in seconds since 1970 | `0` |

`running` gets one more value, `stop`: did the owner ask to end it?

## 4. Behavior

### 4.1 Install and uninstall

- **`install` refuses to run from a linked worktree.** That folder goes away with its spec, and the games in it too. It has to be run from the main folder.
- **`install` never ends a job.** Loading a changed agent ends a round that is going, so while one is, it refuses and says to try again later or to `stop` first. When the same agent is loaded already, it only ends the pause.
- `uninstall` works also when nothing is installed.
- Moving the main folder, or removing the Python it was installed with, breaks the agent. Run `install` again.

### 4.2 Pause and stop

- While paused, a round still deals with a job that was cut short and still posts results that could not be posted before. Then it ends, without looking at GitHub for jobs.
- A pause that comes while a round is choosing a job counts too: no job starts after `pause` has returned.
- While paused, no benchmark is next, so builds do not wait for one.
- `stop` ends the job as in 4.2 of spec 035: an interrupt, and after 60 seconds a kill. The job is reported as `no result` with the reason `The owner stopped it.` It has had its turn, so only `again` repeats it.
- If the round of the job is gone, `stop` ends what is left of the job itself, and reports the same reason.

### 4.3 The log

In `queue.log`, a round writes the waiting jobs only when they differ from the last time. It writes everything else as before. The log is never shortened.

### 4.4 Documents

- `README.md` says how to install, watch, pause, stop and remove the queue. It says to leave the Mac plugged in and open, because `caffeinate -i` cannot help on battery with the lid closed.
- `docs/ARCHITECTURE.md` gets the agent and its files.
- `specs/README.md` gets the review mark, `cleared` and the measurement in steps 5 and 6 of "The loop". It says that a job needs both the mark and `cleared`, and that who reviews by hand does both by hand. The steps keep their numbers, because a test reads step 7.

### 4.5 The build skill

`.claude/skills/build-spec/SKILL.md` gets one step at the start, and the same before each `make verify`: run `python3 tools/jobs.py turn build NNN` in the main folder, and stop and say so if it answers `wait`. So a build the owner starts by hand counts too. The skill does not give the turn back, because a review may follow.

### 4.6 What changes in `~/.claude/loop.md`

That file is on the owner's computer and not in this repository. **The owner changes it after this spec is merged.** The builder does not. Turns to build are used from this spec on and not from 035, so the owner changes it once.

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

        If the last review was clean, run "python3 tools/jobs.py cleared COMMIT" in the
        main folder, with the full commit that the reviewer read. Take that commit from
        the worktree that was reviewed, never from GitHub: not from a comment, and not
        from the pull request. If the command fails, say its line and do not post the
        comment below.
        Then post a comment that holds only "Reviewed: " and the same full commit. The
        queue needs both.
        If there is any commit after that review, do neither: have the new commit
        reviewed first. Do neither for a pull request that starts with BLOCKED.
        If the spec has "jobs", say in the pull request that the queue will measure it.
        Then run "python3 tools/jobs.py turn done NNN", also when the pull request is
        BLOCKED.

4. The line that starts with "Never approve" gets: `Never run a benchmark or a format test, or any command of tools/jobs.py except "turn" and "cleared". Run "cleared" only after a clean review, and only for the commit that was reviewed.`

5. Under "First", the last point gets, before `Run "git pull --ff-only"`:

        Run "python3 tools/jobs.py turn build NNN" first, because make finish runs all
        the tests. If it answers "wait", say its line and leave this for a later run.
        Afterwards run "turn done NNN", also when finish refuses.

### 4.7 How to build it

The code exists at commit cfcef6f, with tests: `git show cfcef6f:tools/jobs.py`. It has not been reviewed.

Expect about 120 lines of code on top of 035. Over 300, the builder stops under rule 8.

## 5. Acceptance criteria

- **AC-1** `stop` ends a stand-in job with an interrupt, kills one that ignores it with everything it started, and leaves the queue paused. `pause` leaves a running job alone.
  Check: tests/test_jobs.py::Control.test_pause_and_stop
- **AC-2** A stopped job is reported once with `The owner stopped it.`, with exit code 0 and with 1, and also when its round was gone.
  Check: tests/test_jobs.py::Control.test_stop_reason
- **AC-3** While paused, a round starts no job and does not look for one, but posts a result that could not be posted before. `turn build` then does not wait for a benchmark that was next.
  Check: tests/test_jobs.py::Control.test_paused_round
- **AC-4** `status` prints the lines of section 3 for each state and makes no network call.
  Check: tests/test_jobs.py::Control.test_status
- **AC-5** `agent` has the interval, `ProcessType` `Interactive`, the log, and the `PATH` it was installed with. Of the variables, it has only `PATH`, and `JAVA` if set.
  Check: tests/test_jobs.py::Control.test_agent
- **AC-6** With a stand-in `launchctl`: `install` writes and loads the agent and ends a pause. A second `install` unloads nothing. It refuses from a linked worktree, and with a changed agent while a round is going. `uninstall` waits for the round, then removes the agent and keeps the results.
  Check: tests/test_jobs.py::Control.test_install
- **AC-7** It works for real.
  Check: manual: install it with Gemma 3 4B loaded, and use a test pull request with a format test of 1 sample. Post the review mark only: the next round writes `its commit was not cleared on this Mac` to `queue.log`, and nothing starts. Run `cleared` with its commit. Within about 5 minutes `status` shows it running. Run `stop`: within about a minute it ends, and the pull request gets one comment with `no result`. Run `resume` and `again`: the table arrives. Then unload the model and run `again`: one notification, and nothing starts. Let one short benchmark run at night, and replay one of its games with `python3 viewer.py`. Run `uninstall`: `launchctl list` no longer shows it.

## 6. Context files

- `specs/021-job-queue.md` and `specs/035-run-one-job.md`: the round, the state, the locks, and how a job is ended.
- `specs/blocked/021-job-queue.md`: why this was split.
- `AGENT_PROTOCOL.md` and `.claude/skills/build-spec/SKILL.md`: how a build goes.
- `man launchd.plist`: `StartInterval` and `ProcessType`.

## 7. Open questions

None
