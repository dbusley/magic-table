---
id: "015-approve-and-drop"
title: "Commands to approve or drop a spec"
version: 3
status: implemented
depends_on:
  - "000-baseline"
  - "010-pull-request-checks"
produces: []
touches:
  - "tools/finish.py"
  - "tools/speccheck.py"
  - "Makefile"
  - "AGENT_PROTOCOL.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 015: Commands to approve or drop a spec

## 1. Purpose

The owner approves a spec by editing a line, committing and pushing by hand, often while the main folder is on another branch with unfinished work. A spec that the owner decides not to build has no status of its own, so it stays a draft forever. This spec adds `make approve` and `make drop`, next to `make finish`. It serves "Few parts" in `INTENT.md`: no new tools and no new files.

## 2. Non-goals

- Changes to what `make finish` does.
- Commands for `superseded`, or for taking back an approval or a drop.
- Dropping a spec that is already approved or implemented.
- Approving a draft that is only on this computer. `approve` takes it from `main` or from a `docs/` branch on GitHub (spec 022).
- Detecting who runs the commands. They cannot tell the owner from an agent. The rule in `AGENT_PROTOCOL.md` says who may.
- Changing the status of any existing spec.

## 3. Interfaces

**`Makefile`**

    approve:
    	@$(PY) tools/finish.py approve "$(SPEC)"

    # Exported as typed, so make does not read a $ in the reason.
    override BECAUSE := $(value BECAUSE)
    export BECAUSE

    drop:
    	@$(PY) tools/finish.py drop "$(SPEC)"

`approve` and `drop` join `.PHONY`. `SPEC` is the number (`015`) or the whole ID, as for `make finish`. The reason reaches Python through the environment and not through the command line, so that quotes, `$` and backticks in it are plain text.

**`tools/finish.py`** keeps `finish` and its command line, and gets:

    def approve(root: str, spec: str) -> int:
        """Set a draft to approved on main, commit and push. Only for the owner. The exit code."""

    def drop(root: str, spec: str, because: str) -> int:
        """Set a draft to dropped on main with the reason, commit and push. Only for the owner. The exit code."""

`root` is the folder the command runs in. Both print one line per step. A refusal is one line that starts with `approve: ` or `drop: `, and the exit code is 1. The commit messages are `Approve spec NNN` and `Drop spec NNN`.

**Frontmatter.** `status` can also be `dropped`. A dropped spec has one more line, directly under `status`:

    status: dropped
    dropped_because: "Spec 012 showed that the idea makes play worse."

**`tools/speccheck.py`**: `STATUS` gets `'dropped'`. There is one new message: `dropped_because goes with status dropped, and only with it`.

**`AGENT_PROTOCOL.md`** gets a new rule. The other rules keep their text:

> 11. **Never run `make approve` or `make drop`.** Only the owner runs them, because approving and dropping a spec are the owner's decisions. Do not set `dropped` by hand either.

**`specs/README.md`**, step 2 of the loop becomes:

> 2. **Approve or drop.** The owner reads the draft and runs `make approve SPEC=NNN`. It takes the spec from `main`, or merges the `docs/` branch on GitHub that has it. If there are open questions, it asks once whether to accept their suggestions. To decide one differently, the owner has the draft changed first. For a spec that is on `main` and will not be built, the owner runs `make drop SPEC=NNN BECAUSE='...'`. Both commit to `main` and push. An agent never runs them. *Human gate.*

In the same file, the frontmatter table gets `dropped` as a status and a row for `dropped_because`, and the row for `superseded_by` says that dropped specs are not deleted either. "What `make spec` checks" names the new check. Backlog item 17 says "Superseded" instead of "Dropped", because that is the status of spec 009.

`CLAUDE.md` gets a line for each command under Commands, which says that only the owner runs it. The `tools/finish.py` row in `docs/ARCHITECTURE.md` names the two commands.

## 4. Behavior

In this section, **GitHub** is the remote called `origin`. The **main folder** is the first entry of `git worktree list`. The **folder on `main`** is whichever folder has the branch `main` checked out: the main folder, a worktree, or none at all.

### What both commands check first

They refuse, and change nothing, unless all of this is true:

1. `SPEC` is given and matches exactly one spec. `drop` looks on the local `main`. `approve` first fetches `main` and the `docs/` branches from GitHub, and looks on GitHub's `main`, then on the `docs/` branches, where only one may have it (spec 022). The spec is read from a commit, not from the files in the folder.
2. Its `status` is `draft`. The refusal says what the status is.
3. The spec file has no uncommitted changes in the folder the command runs in, nor in the folder on `main`. The owner may be reading text that is not on `main`. For `approve`, in the folder on `main` this covers every file that differs between the local `main` and what will be pushed, untracked ones too.
4. No merge or cherry-pick is under way in the folder on `main`, and no folder is in the middle of a rebase or bisect of `main`.
5. For `drop`, the local `main` and `main` on GitHub are the same commit. For `approve`, the local `main` may be behind, and has no commit that GitHub does not. They are compared with `git ls-remote`, which changes nothing here. The refusal says to run `git push origin main` when the local `main` is only ahead, and `git pull` on `main` otherwise. When GitHub cannot be reached, it says that.

`make approve` also checks:

6. Open questions is `None`, by the same rule as `make spec`, or is a numbered list in which every question has a suggestion. For a list, standard input and output are a terminal. `approve` prints the questions and asks once whether to accept the suggestions. On yes the section becomes `None`, and on anything else nothing changes.
7. Every spec in `depends_on` is `approved` or `implemented`. The refusal names each one that is neither, with its status: `approve: 022-approve-in-one-step cannot wait for 006-no-wasted-turn (draft)`. Several are separated by commas. A dropped or superseded spec stops it too: change `depends_on` first. When one is only approved, the last line says that the spec waits for it. `make spec` accepts an implemented spec that depends on a superseded one, because 012 does.

`make drop` also checks:

8. `BECAUSE` has text in it. Line breaks and repeated spaces become one space. A reason with a double quote or a backslash is refused, and the message says so, because the frontmatter has no escapes for them.

`make drop` does not look at open questions or at `depends_on`.

### What they do then

1. Make a temporary worktree outside the repository, at the commit of `main` and on no branch. For `approve` that is GitHub's `main`, and a `docs/` branch that has the spec is merged there, always with a merge commit. Spec 022 says what stops the merge. Checks 2, 6 and 7 look at the merged text.
2. Change the status line in the frontmatter there. `make drop` adds the `dropped_because` line. `make approve` also replaces the open questions with `None`, after a yes. Nothing else in the file changes.
3. Run `make verify` there and show its output, or only `make verify-text` when the change is text only (spec 032). It tests `main` as it will be, without anybody's uncommitted work. `BECAUSE` and the outer make's flags are not passed on to it. After a text-only run, the command says that GitHub now runs all of `make verify`.
4. Commit the spec file alone, still in the temporary worktree.
5. Repeat checks 3, 4 and 5 of the list above (uncommitted changes, operations under way, level with GitHub), because the checks take a while. For `approve`, GitHub's `main` must still be where it was fetched, and the local `main` must not have moved.
6. Push that commit to `main` on GitHub, without force. A merge and the approval arrive in one push.
7. Move the local `main` to that commit. If there is a folder on `main`, this is a fast-forward there, which also updates the spec file on disk. Otherwise only the branch moves.
8. Remove the temporary worktree, also after a failure, and say what was pushed.

The commands never switch a branch, stash or reset. In every folder, uncommitted, staged and untracked work stays as it was. On another branch, the folder's own copy of the spec keeps its old status until `main` is merged into that branch.

The commands are part of the branch that is checked out. A branch made before this spec is built does not have them until `main` is merged into it.

### When something goes wrong

- **Steps 1 to 5 fail, the owner says no, or Ctrl-C is pressed during them:** the local `main`, GitHub and every folder are as they were. Only git's record of what is on GitHub may be newer. Exit code 1.
- **The push fails or is stopped with Ctrl-C:** the command asks GitHub which commit `main` has now. If it is the new commit, the push arrived and the command goes on with step 7. If it is not, this command has changed nothing, and the exit code is 1. If GitHub does not answer, the command says that the push may have arrived and to look at `main` on GitHub before trying again, and the exit code is 1.
- **Step 7 fails:** the change is on GitHub and stays there. The command says so, and says to run `git pull` on `main`. Exit code 1. Ctrl-C is ignored during steps 7 and 8.
- **The temporary worktree cannot be removed:** the command names its path. This does not change the exit code.

### What `dropped` means

- `make spec` fails if a dropped spec has no `dropped_because`, if that line is empty or only spaces, or if a spec with another status has one.
- A dropped spec stays in `specs/` and in the table. Its number is not used again.
- It may keep its open questions, and its checks may name tests that do not exist.
- Files it lists in `produces` may be produced by another spec.
- A draft may still name it in `depends_on`, but cannot be approved. `make spec` fails for an approved or implemented spec that depends on a dropped one.
- Nothing builds it: `/build-spec` already stops for any status but `approved`, and `make finish` already refuses it.

## 5. Acceptance criteria

Tests in `tests/test_finish.py` build a small repository in a temporary folder, with a second one on disk in the place of GitHub. They never touch this repository or the network. "Nothing changed" means: the local `main`, `main` on GitHub, the checked-out branch, `git status` and the files are as before, and no temporary worktree is left.

- **AC-1** With the main folder on another branch, with staged, unstaged and untracked work, `approve` changes only the status line, in one commit that holds only the spec file. The local `main` and GitHub both have it. The folder's branch, files and `git status` are as before.
  Check: tests/test_finish.py::Decide.test_approve_from_another_branch
- **AC-2** With `main` checked out and the same kinds of work in other files, `approve` does the same, the spec file on disk says `approved`, and the other work is as before.
  Check: tests/test_finish.py::Decide.test_approve_on_main
- **AC-3** Both commands refuse, and nothing changed, for: no `SPEC`, an unknown spec, each status but `draft`, a spec file with uncommitted changes, a merge under way in the folder on `main`, and a rebase of `main` under way.
  Check: tests/test_finish.py::Decide.test_refuses
- **AC-4** `approve` refuses a draft with an open question that has no suggestion, and nothing changed. `drop` accepts it.
  Check: tests/test_finish.py::Decide.test_open_question
- **AC-5** `approve` refuses when dependencies are a draft, superseded or dropped, names every one of them with its status, and nothing changed. It accepts approved and implemented ones.
  Check: tests/test_finish.py::Decide.test_waiting_for
- **AC-6** Both refuse, and nothing changed, when the local `main` is ahead of GitHub or has diverged from it, and when GitHub cannot be reached. `drop` also refuses when it is only behind. The message says which command to run, or that GitHub cannot be reached.
  Check: tests/test_finish.py::Decide.test_not_level
- **AC-7** Nothing changed after a failed `make verify` or `make verify-text`, a failed commit, a rejected push, or Ctrl-C while the checks run.
  Check: tests/test_finish.py::Decide.test_failure_changes_nothing
- **AC-8** A push that arrived but reported a failure counts as pushed, and the local `main` moves too. When GitHub does not answer after a failed push, the message says that the push may have arrived.
  Check: tests/test_finish.py::Decide.test_push_in_doubt
- **AC-9** If the local `main` cannot be moved after the push, the message says that the change is on GitHub and to run `git pull`, and the exit code is 1.
  Check: tests/test_finish.py::Decide.test_local_main_stuck
- **AC-10** `drop` changes the status line and adds the reason under it, in one commit that holds only the spec file, on the local `main` and on GitHub.
  Check: tests/test_finish.py::Decide.test_drop
- **AC-11** Through this repository's `Makefile`, `make approve` works, and a reason with an apostrophe, `$5`, a backtick and `#` arrives unchanged. A line break becomes a space. No reason, a blank one, and one with a double quote or a backslash are refused, and nothing changed.
  Check: tests/test_finish.py::Decide.test_make
- **AC-12** `make spec` fails for a dropped spec without `dropped_because`, with an empty one or with only spaces in it, and for a draft that has one. It passes for a dropped spec with a reason, an open question and a check that names a missing test.
  Check: tests/test_speccheck.py::Checker.test_dropped
- **AC-13** `make spec` fails for an approved spec that depends on a dropped one, and passes for a draft that does. A file produced by a dropped spec may be produced by another spec.
  Check: tests/test_speccheck.py::Checker.test_dropped_and_others
- **AC-14** `AGENT_PROTOCOL.md` has rule 11 and `specs/README.md` has step 2 as quoted in section 3. The two lines in `CLAUDE.md` say that only the owner runs the commands.
  Check: tests/test_reviews.py::Rules.test_who_may_approve

## 6. Context files

- `tools/finish.py`: `_git`, `_out`, `_say`, `_Refusal`, `_worktree` and `_under_way` can be shared. `_find` and `_mark` work on the files in the folder, so they fit only in part. `_mark` shows how to run `make verify` without the outer make's flags.
- `tools/speccheck.py`: `frontmatter` reads one line per value and has no escapes.
- `tests/test_finish.py`: `Finish` has the helpers for a throwaway repository, a git that misbehaves and Ctrl-C.
- `tests/test_reviews.py`: `Rules` holds rules 2 and 10 to the text in spec 010, so they must not change here.
- `specs/010-pull-request-checks.md`: the rules for `make finish`.

The code changes are in two Python files, plus a few lines in `Makefile`. One Python file is not enough: `speccheck.py` has to know the new status, and the commands belong next to `make finish`.

Tried on 2026-12-25 with git 2.39.5 and GNU Make 3.81 on macOS: a fast-forward with staged, unstaged and untracked work in other files leaves that work alone, and it is refused when the spec file itself was edited. An exported reason also reaches a `make` that runs inside `make drop`, unless it is taken out of the environment. Without the `override` line, make turns `$5` in a reason into nothing.

This spec has to be approved by hand, because the command does not exist yet.

## 7. Open questions

None
