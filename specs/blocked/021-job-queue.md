# 021: the queue does not fit the size limit

**Settled on 2026-12-27.** The owner chose to split the spec in three, along other lines than option 2 below: 021, version 3, says what would run and starts nothing. 035 runs one job, reports it and takes turns with builds. 036 has install, uninstall, pause, stop and status. Counted by function, the 551 lines on the branch divide into about 215, 220 and 120.

Every criterion of version 2 is in one of the three:

| Version 2 | Now |
| --- | --- |
| AC-1 to AC-8 | 021, AC-1 to AC-8 |
| AC-9 | 035, AC-1 |
| AC-10 | 021, AC-9 |
| AC-11, AC-12 | 035, AC-3 and AC-4 |
| AC-13 | 035, AC-6 |
| AC-14, AC-15, AC-16 | 035, AC-9, AC-10 and AC-11. The reason `The owner stopped it.` is in 036, AC-2, because `stop` is there. |
| AC-17 | 036, AC-1 |
| AC-18 | 035, AC-7 |
| AC-19, AC-20 | 035, AC-12 and AC-13 |
| AC-21 | 036, AC-4 |
| AC-22 | 035, AC-2 |
| AC-23, AC-24 | 036, AC-5 and AC-7 |

The points under "Where the code goes beyond the spec's words" that make the queue safer are accepted, each in the spec it belongs to. The log of the agent, what `status` prints and the exit code 2 were open questions there, and the owner accepted them too. The rest of this note is as it was when the question was open.

The problem is this sentence in section 4:

> Expect about 290 lines of code. That is close to the limit, so the builder stops under rule 8 rather than go over it.

The limit in `specs/README.md` is "at most about 300 lines of code without tests". `tools/jobs.py` as built has about 550, without blank lines, comments and docstrings (708 lines in the file, formatted as `CLAUDE.md` says). That is almost twice the limit. It was written compactly, and no way was found to get near 300 without leaving out safety or writing code that nobody can review.

## Where the lines go

| Part | About |
| --- | --- |
| The state, the two locks, calling `git`, `gh` and `ps` | 80 |
| Which jobs there are, what each waits for, one round | 160 |
| The run, ending it, saving, reporting, posting, a job cut short | 150 |
| `install`, `uninstall`, `pause`, `stop`, `status`, `agent` | 100 |
| Turns to build | 40 |
| Imports, constants, `main` | 40 |

## What I need from the owner

One of these:

1. **Accept about 550 lines in one file** for this spec (recommended). A new version of the spec with that number. It is one script with one state, and the parts lean on each other.
2. **Split it into three specs:** a round that runs and reports (about 390 lines, still over), the controls (about 100), the turns (about 40). Splitting the file alone does not help, because the limit is for a spec.
3. **Leave parts out.** Turns to build and `status` are about 60 lines together, so this does not get there.

## What is changed on the branch

- `tools/jobs.py` and `tests/test_jobs.py`: built as the spec says. 27 tests, which pass.
- `Makefile`: the new file in `SOURCES`.
- This note.

Not done: `README.md`, `docs/ARCHITECTURE.md`, `specs/README.md`, `.claude/skills/build-spec/SKILL.md`, the test names in the spec (they are the ones the spec already has), a review, and the manual check of AC-24. Nothing was installed or run for real.

## Where the code goes beyond the spec's words

A new version of the spec should accept or refuse these.

- `ps` is called as `ps -A -ww -o pid=,pgid=,command=`, not `-axo`. It is the same list, never cut short, and the same on Linux.
- What is left of a job that was cut short is found by the `work/` folder on its command line, not by a saved process id.
- `install` refuses to run from a linked worktree.
- A `state.json` that cannot be read stops the queue with a message. Starting afresh would run and post every job again.
- If saving the games or records fails, `work/` is moved to `kept` in `~/.magic-table-jobs/` and not removed.
- A game or record whose name is taken gets a number added. Nothing is written over.
- The agent also has `StandardOutPath` and `StandardErrorPath`, to `queue.log`.
- `status` prints the last three results, and `Last looked at GitHub: never` before the first look.
- A wrong command exits 2.
