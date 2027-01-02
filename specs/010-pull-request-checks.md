---
id: "010-pull-request-checks"
title: "Checks and reviews on pull requests"
version: 4
status: implemented
depends_on:
  - "000-baseline"
produces:
  - ".github/workflows/verify.yml"
  - ".claude/skills/review-spec/SKILL.md"
  - "tools/finish.py"
  - "tests/test_finish.py"
  - "tests/test_reviews.py"
touches:
  - "Makefile"
  - "AGENT_PROTOCOL.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 010: Checks and reviews on pull requests

## 1. Purpose

Today the gate runs only when somebody remembers to run it, on one computer with one Python version. Nobody but the builder checks a branch against its spec, and the steps after a merge are done by hand. This spec runs `make verify` on GitHub, adds a review by an agent that did not build the branch, and puts the steps after a merge in one command. It serves "Few parts" in `INTENT.md`: no new tools to install, and playing needs none of it.

## 2. Non-goals

- `make smoke` or a real game on GitHub.
- Tests on macOS or Windows runners. `bash -n` on Linux does not prove a script runs on bash 3.2.
- Python versions between 3.9 and 3.13.
- An agent that runs on GitHub, posts comments, approves or merges. The review is shown to the owner in the session.
- A review that fixes what it finds.
- Changing GitHub settings. The owner does that by hand: under Settings, General, Pull Requests, allow merge commits and turn off squash and rebase, because `make finish` cannot recognise those.
- `make finish` pulling, pushing, or deleting the branch on GitHub.
- Changes to `/build-spec` and `/new-spec`.

## 3. Interfaces

**`.github/workflows/verify.yml`**

    name: verify
    on:
      pull_request:
      push:
        branches: [main]
    permissions:
      contents: read
    jobs:
      python:
        runs-on: ubuntu-24.04
        timeout-minutes: 15
        strategy:
          fail-fast: false
          matrix:
            python: ['3.9', '3.13']
        steps:
          - uses: actions/checkout@v7
            with:
              persist-credentials: false
          - uses: actions/setup-python@v7
            with:
              python-version: ${{ matrix.python }}
          - uses: actions/setup-node@v7
            with:
              node-version: lts/*
          - run: node --version
          - run: make verify-python
          - run: test ! -e runtime
      java:
        runs-on: ubuntu-24.04
        timeout-minutes: 15
        steps:
          - uses: actions/checkout@v7
            with:
              persist-credentials: false
          - uses: actions/setup-python@v7
            with:
              python-version: '3.9'
          - uses: actions/setup-java@v6
            with:
              distribution: temurin
              java-version: '21'
              cache: gradle
          - run: ./gradlew testClasses
          - run: make java-test
          - run: test ! -e runtime

These four actions are GitHub's own, and they run only on GitHub. The versions are quoted because YAML reads a bare `3.10` as `3.1`.

**`make finish SPEC=NNN`**

    finish:
    	@$(PY) tools/finish.py "$(SPEC)"

`SPEC` is the number (`010`) or the whole ID (`010-pull-request-checks`). `finish` joins `.PHONY`, and `tools/finish.py` joins `SOURCES`.

**`tools/finish.py`**

    def finish(root: str, spec: str) -> int:
        """Mark a merged spec implemented, then delete its branch and worktree. The exit code."""

It prints one line per step. A refusal is one line that starts with `finish: `, and the exit code is 1. The commit message is `Mark spec NNN implemented`.

**`.claude/skills/review-spec/SKILL.md`**, used as `/review-spec NNN`. Its frontmatter:

    name: review-spec
    description: Review a built branch against its spec in Magic Table, without changing anything. Use when the owner asks for a review of a spec's branch.
    context: fork
    agent: general-purpose
    background: false
    disallowed-tools: Edit, Write, NotebookEdit

`context: fork` starts a new agent that sees none of the conversation, so the builder's reasoning cannot sway it. That is fresh enough: the owner can start the review from any session, the builder's included.

**`AGENT_PROTOCOL.md`**, two rules get a new text:

> 2. **Never approve your own spec.** Only the owner changes `status` to `approved`. A spec is implemented when the owner merges its pull request: that is the owner's decision. After that, an agent may run `make finish` for that spec, which sets `implemented`. Check on GitHub first that the owner merged the pull request. Never run it for one that the owner has not merged.

> 10. **Work on a branch** named `spec/SPEC-ID`. When the owner asks, push that branch and open a pull request against `main`. Name the spec in it, and give each criterion with how it was checked. After `make finish`, you may push the one status commit it made to `main`, and nothing else with it. Do not merge, push anything else to `main`, or change the public repository in any other way unless the owner asks.

**`specs/README.md`**, steps 4 and 5 of the loop become:

> 4. **Open a pull request**, when the owner asks for one. GitHub runs all of `make verify`: the Python tests on Python 3.9 and 3.13, and the Java tests with Java 21. Any manual checks are done.
> 5. **Review.** `/review-spec ID` compares the branch with the spec and reports. It fixes nothing.
> 6. **Merge.** The owner reads the diff and the report, and merges with a merge commit, not a squash or a rebase. Merging is the decision that the spec is implemented. *Human gate.*
> 7. **Finish.** The owner, or an agent once the owner has merged the pull request, runs `git pull`, `make finish SPEC=NNN` and `git push origin main`. It sets `status: implemented` and deletes the local branch and its worktree. An agent first checks that `git log origin/main..main` shows only the status commit, and pushes nothing else.

`CLAUDE.md` gets a line for `make finish` under Commands, which says it is only for a spec whose pull request the owner has merged. `docs/ARCHITECTURE.md` names the new files where it lists the others.

## 4. Behavior

### The workflow

It runs for every pull request, from a fork too, and for every push to `main`. It uses no secrets and its token can only read. Since spec 109 the gate runs in two jobs that do not wait for each other: `python`, once for each Python version, runs `make verify-python`, and `java` runs `make java-test`. `node --version` makes a `python` job fail if Node is missing. Without it, the viewer tests would be skipped and the job would still pass. In the `java` job, `./gradlew testClasses` compiles before the tests, so a failure there is easy to tell from a failed test (spec 016). The last step of each job fails it if anything has made a `runtime/` folder.

### `make finish`

It first checks everything below, and changes nothing if one fails:

1. `SPEC` is given and matches exactly one file in `specs/`.
2. The checkout it runs in is on `main`.
3. The spec's `status` is `approved`, or `implemented` when an earlier run stopped halfway.
4. The spec file has no uncommitted changes.
5. The branch `spec/ID` exists on this computer and is merged: a merge commit in `main` has the tip of the branch as a parent other than its first. A branch that was only just created is therefore not merged. The message for a branch that is not merged says to run `git pull` first, and that a squash or a rebase cannot be recognised.
6. If the branch has a worktree, it is not locked and has no changed or untracked files. It has no ignored files either, except `__pycache__`, `.DS_Store`, `.gradle`, `.ruff_cache`, `build` and `runtime`, which can be made again. Git would delete ignored files without a word, and `games/` is one of them. The message lists what is in the way.

Then, in this order:

1. Change `status: approved` to `status: implemented` in the frontmatter, and nothing else in the file.
2. Run `make verify` and show its output. If other files have uncommitted changes, say first that the result includes them.
3. Commit the spec file alone. Whatever else is staged stays staged and is not in the commit.
4. Remove the worktree, without `--force`.
5. Delete the local branch.
6. Print the two commands that are left: `git push origin main`, and `git push origin --delete spec/ID` if the branch is still on GitHub. An agent may run the first. The second is the owner's, unless the owner asks.

If step 1, 2 or 3 fails or is stopped with Ctrl-C, the spec file goes back to what it was, nothing is deleted, and the exit code is 1.

If step 4 or 5 fails, the commit stays. The command says what is left. Running it again skips steps 1 to 3 and finishes the rest. If the spec is `implemented` and its branch is gone, it says there is nothing to do and exits with 0.

The owner's merge of the pull request is the decision that the spec is implemented. The command cannot see who merged, so an agent checks that on GitHub before it runs the command. The status commit goes straight to `main`, and the owner or that agent pushes it. It is not part of the pull request, because the spec would then say `implemented` before the merge. If `main` is protected later, whoever pushes must be able to bypass the rule, or that push is refused.

### `/review-spec`

The skill tells the reviewer to:

1. Find the spec and the branch `spec/ID`. If either is missing, stop and say so. Read the spec **from the branch**, and say if it differs from the one on `main` in anything but `status`.
2. Export the branch with `git archive` into a new temporary folder, and run everything there. Never switch branches, commit, or write inside the repository or its worktrees, and never run `make finish`: the branch is not merged yet.
3. Compare the files changed since the branch left `main` with `produces` and `touches`. Tests, `README.md`, `docs/ARCHITECTURE.md`, the spec itself and its note in `specs/blocked/` are allowed. List every other file, and every file in `produces` that is missing.
4. Go through **every** criterion. Read the named test and say whether it would fail if the criterion were broken. A test that exists but proves something else counts as not met. List manual checks as still to do, unless the reviewer did them.
5. Run `make verify` in the export.
6. Look for bugs in the changed code, above all against "Rules that are easy to break" in `CLAUDE.md`.
7. If the change reads game records or affects prompts, menus or help, run the new code over the games in `games/`. That folder is never committed, so look in the main checkout, which is the first entry of `git worktree list`. Copy it to the temporary folder and use the copy. If there are no games, the report says: `Not run on saved games: there is no games/ folder on this computer.` If the change does not need it, the report says that instead.
8. Report, and stop. Post nothing to GitHub.

The report has these parts, in this order: a verdict (`ready` or `not ready`, with the reason), a table of criteria (`met`, `not met`, `manual` or `not checked`), files outside the spec, bugs with file and line and how to trigger them, saved games, and what was not checked. A bug the reviewer did not reproduce is marked as such.

The denied tools stop ordinary edits, but a shell command can still write. For that, the skill relies on its instructions.

## 5. Acceptance criteria

`tests/test_finish.py` builds a small repository in a temporary folder, with its own `Makefile`, and never touches this one.

- **AC-1** The workflow runs on pull requests and on pushes to `main` only, runs `node --version` and `make verify-python` on Python 3.9 and 3.13, runs `./gradlew testClasses` and `make java-test` with Java 21, and ends each job with `test ! -e runtime`.
  Check: tests/test_reviews.py::Workflow.test_when_and_what
- **AC-2** The workflow's only permission is `contents: read`. It names no secret, does not use `pull_request_target`, and uses only the four actions above.
  Check: tests/test_reviews.py::Workflow.test_read_only
- **AC-3** On GitHub, all three jobs pass. The only tests that are skipped are those that need a headless browser, which GitHub does not have: the layout tests and the one that makes the sounds.
  Check: manual: open the pull request for this spec and read the log of the three jobs. Each `python` job must end without a failure, and skip no more tests than the last run on `main`, unless the pull request adds tests of that kind.
- **AC-4** After a merge, `finish` changes only the status line, commits, and removes the branch and its worktree. It works without a worktree too.
  Check: tests/test_finish.py::Finish.test_after_a_merge
- **AC-5** Another file that was staged before is still staged after, and is not in the commit.
  Check: tests/test_finish.py::Finish.test_staged_files_stay
- **AC-6** When `make verify` or the commit fails, the spec file is as it was, there is no new commit, and the branch and worktree are still there.
  Check: tests/test_finish.py::Finish.test_failure_changes_nothing
- **AC-7** It refuses, and changes nothing, for: no `SPEC`, an unknown spec, a draft, a checkout that is not on `main`, and a spec file with uncommitted changes.
  Check: tests/test_finish.py::Finish.test_refuses
- **AC-8** It refuses a branch that is missing, new with no commits, not merged, or squashed.
  Check: tests/test_finish.py::Finish.test_not_merged
- **AC-9** It refuses when the worktree has a changed file, an untracked file or a `games/` folder, and names it. A `runtime/` folder does not stop it.
  Check: tests/test_finish.py::Finish.test_worktree_with_work_in_it
- **AC-10** When the cleanup failed after the commit, a second run finishes it without a second commit. A third says there is nothing to do and exits with 0.
  Check: tests/test_finish.py::Finish.test_run_again
- **AC-11** The skill's frontmatter is the one in section 3.
  Check: tests/test_reviews.py::Skill.test_frontmatter
- **AC-12** The review finds planted faults and changes nothing.
  Check: manual: on a throwaway branch with an approved spec, change a file outside the spec, empty one named test, and add a bug. Run /review-spec. It must report all three, and "git status", "git branch" and "git worktree list" must print the same as before.
- **AC-13** The review says so when there are no saved games.
  Check: manual: in a fresh clone without games/, review a branch that changes play.py. The report must have the sentence from section 4.
- **AC-14** The rules let an agent run `make finish` and push its status commit only after the owner has merged the pull request, and the reviewer never runs it.
  Check: tests/test_reviews.py::Rules.test_who_may_finish

## 6. Context files

- `AGENT_PROTOCOL.md`, `specs/README.md`: the loop this changes.
- `Makefile`, `tools/speccheck.py`: the gate, and what `implemented` requires.
- `.claude/skills/build-spec/SKILL.md`: the skill whose work is reviewed.
- `tests/test_viewer.py`: skipped without Node.
- `tests/test_gradle.py`: how a test calls `make` without the outer run's flags.
- `tools/prompts.py`: `replay` runs one saved game through the pilot.

Tried on 2026-12-24 on macOS: `make verify` passes on Python 3.9 and 3.13, in a `git archive` export with no `.git` and no `games/`. Not tried on Linux.

## 7. Open questions

None
