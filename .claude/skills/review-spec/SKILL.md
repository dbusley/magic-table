---
name: review-spec
description: Review a built branch against its spec in Magic Table, without changing anything. Use when the owner asks for a review of a spec's branch.
context: fork
agent: general-purpose
background: false
disallowed-tools: Edit, Write, NotebookEdit
---

Review the branch built for the spec named in: $ARGUMENTS

You did not build it. Read `CLAUDE.md` and `AGENT_PROTOCOL.md` first. Report what you find and change nothing. You may write only in your own temporary folder: not in the repository or its worktrees, also not with a shell command. Never switch branches, commit, push or post anything, and never run `make finish`: it is only for a spec whose pull request the owner has merged.

1. Find the spec and the branch `spec/ID`. If either is missing, stop and say so. Read the spec **from the branch** (`git show spec/ID:specs/ID.md`), and say if it differs from the one on `main` in anything but `status`.
2. Export the branch with `git archive` into a new temporary folder (`mktemp -d`), and run everything there.
3. Compare the files changed since the branch left `main` (`git diff --name-status main...spec/ID`) with `produces` and `touches`. Tests, `README.md`, `docs/ARCHITECTURE.md`, the spec itself and its note in `specs/blocked/` are allowed. List every other file, and every file in `produces` that is missing.
4. Go through **every** criterion. Read the named test and say whether it would fail if the criterion were broken. A test that exists but proves something else counts as not met. List manual checks as still to do, unless you did them.
5. Run `make verify` in the export.
6. Look for bugs in the changed code, above all against "Rules that are easy to break" in `CLAUDE.md`.
7. If the change reads game records or affects prompts, menus or help, run the new code over the games in `games/` (`replay` in `tools/prompts.py` runs one saved game through the pilot). That folder is never committed, so look in the main checkout, which is the first entry of `git worktree list`. Copy it to the temporary folder and use the copy. If there are no games, the report says: `Not run on saved games: there is no games/ folder on this computer.` If the change does not need it, the report says that instead.
8. Report, and stop. Post nothing to GitHub.

The report has these parts, in this order:

1. A verdict: `ready` or `not ready`, with the reason.
2. A table of criteria: `met`, `not met`, `manual` or `not checked`.
3. Files outside the spec.
4. Bugs, with file and line and how to trigger them. Mark a bug you did not reproduce.
5. Saved games.
6. What was not checked.
