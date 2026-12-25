---
id: "022-approve-in-one-step"
title: "Approve a spec in one step"
version: 1
status: draft
depends_on:
  - "015-approve-and-drop"
produces: []
touches:
  - "tools/finish.py"
  - "tools/speccheck.py"
  - ".claude/skills/build-spec/SKILL.md"
  - ".claude/skills/new-spec/SKILL.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
  - "specs/015-approve-and-drop.md"
---

# Spec 022: Approve a spec in one step

## 1. Purpose

Before `make approve` works, the owner has to pull, merge the draft's branch, replace the open questions with `None`, commit and push. This spec makes `make approve SPEC=NNN` do all of that. It also lets the owner approve a spec whose dependencies are approved but not built yet, so that a chain of specs can be approved in one sitting. It extends spec 015 and serves "Few parts" in `INTENT.md`: no new command and no new file.

## 2. Non-goals

- Changes to `make drop` or `make finish`. `make drop` still needs the spec on `main` and a local `main` that is level with GitHub.
- Answering a question differently from its suggestion. For that, have the draft changed first.
- Solving a merge conflict, or choosing between two branches.
- Looking for newer text of a spec that is already on `main`. The text on `main` counts.
- A status of its own for a spec that waits, or a command that lists them.
- Deleting the `docs/` branch or its worktree afterwards.
- Checking that a draft's text fits its suggestions. The skill promises that. For drafts written before this spec, the owner checks it.

## 3. Interfaces

The command line, the `Makefile` and `approve(root: str, spec: str) -> int` stay as they are. A refusal is still one line that starts with `approve: `, with exit code 1.

**A question** is an item in a numbered list under Open questions: a line that starts with a number, a point and a space, and every line up to the next one. Its **suggestion** is the text after the first `Suggestion:` in it. That word may be in italics, and the text must not be empty.

**What the owner sees**, with each question printed whole, as it is in the file:

    Open questions in specs/022-approve-in-one-step.md:
    1. **First question?** Why it matters. Suggestion: yes.
    2. **Second question?** Why it matters. Suggestion: no.
    Approve with these suggestions? [y/N]

`y` and `yes` mean yes, in capitals or not. Everything else means no, also an empty line and Ctrl-D.

**When the spec has to wait**, the last line of a successful `approve` names every dependency that is not implemented yet, separated by commas:

    022-approve-in-one-step is approved and waits for 013-clearer-questions-in-games (approved)

**When a dependency stops it**, the refusal names each one that does, with its status:

    approve: 022-approve-in-one-step cannot wait for 006-no-wasted-turn (draft)

**`tools/speccheck.py`**: for an approved spec with a dependency that is neither approved nor implemented, the message is `022-approve-in-one-step: is approved, but 006-no-wasted-turn is draft`, with the real names and status. The message for an implemented spec stays as it is.

**`.claude/skills/build-spec/SKILL.md`**, step 1 becomes:

> 1. Open `specs/` and find it. If `status` is not `approved`, stop and say so. Do not approve it yourself. If a spec in its `depends_on` is not `implemented`, stop and name it: the spec has to wait.

**`.claude/skills/new-spec/SKILL.md`**, steps 4 and 6 become:

> 4. Put anything undecided under Open questions, as a numbered list. Give every question a suggestion in the same item: `1. **Question?** Why it matters. Suggestion: what to do.` Write the rest of the spec as if every suggestion were accepted, so that approving only has to replace the questions with `None`. Do not hide a guess in the text: if it was a choice, it is a question. If you cannot suggest an answer, ask the owner before you write.

> 6. Run `make verify`, commit, and show the owner the open questions with their suggestions. If the owner decides one differently, change the whole text to fit and remove the question. Only the owner approves.

**`specs/README.md`**: the list of specs under "Specs" goes away, with the sentence above it. The paragraph below it stays. Step 2 of the loop becomes:

> 2. **Approve or drop.** The owner reads the draft and runs `make approve SPEC=NNN`. It takes the spec from `main`, or merges the `docs/` branch on GitHub that has it. If there are open questions, it asks once whether to accept their suggestions. To decide one differently, the owner has the draft changed first. For a spec that is on `main` and will not be built, the owner runs `make drop SPEC=NNN BECAUSE='...'`. Both commit to `main` and push. An agent never runs them. *Human gate.*

In the same file, the frontmatter table says:

> | `depends_on` | Specs that must be `approved` or `implemented` before this one is approved, and `implemented` before it is built |

"What `make spec` checks" says: "Dependencies exist and have no loops. Those of an approved spec are approved or implemented. Those of an implemented spec are implemented or superseded."

**`specs/015-approve-and-drop.md`** gets a higher version and says what is true after this spec: the quoted step 2, the non-goal about drafts that are not on `main`, checks 1, 3, 5, 6 and 7 and the steps for `approve`, and AC-4, AC-5 and AC-6. The line for `make approve` in `CLAUDE.md` and the row in `docs/ARCHITECTURE.md` name the merge and the question. `CLAUDE.md` still says that only the owner runs it.

## 4. Behavior

Everything in spec 015 still holds for `approve`, unless this section says otherwise. All work happens in the temporary worktree, so the local `main` moves only after the push.

1. **Pull.** Fetch `main` and the `docs/` branches from GitHub, and forget the ones that were deleted there. Start the temporary worktree from GitHub's `main`. The local `main` may be behind: it catches up in step 8. If it has commits that GitHub does not, refuse as today. The folder can be on any branch and have unfinished work, as today.
2. **Find the spec.** If it is on `main`, use that. Otherwise look for it on the fetched `docs/` branches. Refuse if none has it, or if more than one does, and name those branches. A branch that is only on this computer does not count, and the refusal says to push it.
3. **Merge that branch**, always with a merge commit, and print the branch and the files that the merge changes. Refuse if:
   - there is a conflict. Name the files, and say to merge `main` into the branch and push it;
   - two specs now have the same number;
   - a spec other than the named one is new and not a draft, or has another status than on `main`. Other drafts on the branch come along and stay drafts.
4. **Check** that the spec is a draft and that everything in `depends_on` is `approved` or `implemented`, both on the merged text. A dependency that is a draft, dropped, superseded or missing stops it.
5. **Settle the questions.** If the section says `None`, go on without asking. Otherwise refuse if there is text before the first question, or if a question has no suggestion, and name that question. Refuse if standard input or output is not a terminal. Then print the questions and ask once. On yes, the section becomes `None`. On no, stop with `approve: you said no. Nothing was changed`.
6. **Verify and commit**, as today: one commit, `Approve spec NNN`, that changes only the spec file. It holds the new status and the settled section. The questions stay readable in the history.
7. **Check again and push**, as today. GitHub's `main` must still be where step 1 found it, and the local `main` must not have moved. The merge and the approval arrive in one push, so never one without the other.
8. **Move the local `main`** to the pushed commit, as today.

In the folder on `main`, the check for uncommitted changes covers every file that differs between the local `main` and what will be pushed, and not only the spec. Untracked files count too. They would stop step 8, when the push can no longer be undone. This check runs before the question and again before the push.

### A spec that waits

It has `status: approved`, like any other approved spec. Nothing in the file says that it waits: that follows from the status of its dependencies. It may wait for a spec that waits itself. Once the last dependency is `implemented`, it can be built, and nobody has to approve it again.

A spec still cannot be implemented before its dependencies. `make spec` fails for an implemented spec with a dependency that is a draft, approved or dropped, so `make finish` refuses it too, because it runs `make verify`. A superseded dependency stays allowed there, because 012 has one.

**If a dependency is dropped or superseded later**, or goes back to draft, the waiting spec still says `approved`, but `make spec` fails and names both. `make drop` cannot cause this, because it only takes drafts. It takes an edit by hand, and the same commit must then set the waiting spec back to `draft` or change its `depends_on`. No command does that, because whether the spec still makes sense is the owner's decision. This is stricter than today for a superseded dependency of an approved spec. No spec is in that position now, and otherwise it would wait forever without a word.

### When something goes wrong

If a step from 1 to 7 fails, or the owner says no or presses Ctrl-C, the local `main`, GitHub's `main` and every folder are as they were, and the last line says why. Only git's own record of what is on GitHub may be newer.

Two cases from spec 015 stay, because a push cannot be taken back: GitHub does not answer after a failed push, or step 8 fails after a good one. The message then says what to look at.

## 5. Acceptance criteria

Tests use the throwaway repositories of spec 015. Questions are answered through a pseudo-terminal from Python's `pty`. "Nothing changed" is as in spec 015.

- **AC-1** With the local `main` behind GitHub, on another branch and with unfinished work in other files, `approve` works, both mains end at the same commit, and the work is as before. With a local commit that is not on GitHub it refuses, and nothing changed.
  Check: tests/test_finish.py::OneStep.test_pulls
- **AC-2** A spec that is only on a `docs/` branch on GitHub is merged and approved in one push. A second draft on that branch arrives on `main` as a draft.
  Check: tests/test_finish.py::OneStep.test_merges_the_branch
- **AC-3** It refuses, and nothing changed, when no branch has the spec, when only a local branch does, when two do, when the branch was deleted on GitHub, when two specs would share a number, and when the branch approves another spec.
  Check: tests/test_finish.py::OneStep.test_refuses_the_branch
- **AC-4** With two open questions it prints both and asks once. After `y` the section is `None`, the status is `approved`, and the approval commit changes only the spec file.
  Check: tests/test_finish.py::OneStep.test_yes
- **AC-5** After `n`, an empty line, Ctrl-D or Ctrl-C at the question, nothing changed, the exit code is 1 and the last line says why.
  Check: tests/test_finish.py::OneStep.test_no
- **AC-6** A question without a suggestion, an empty suggestion, and text before the first question are refused without asking, and nothing changed.
  Check: tests/test_finish.py::OneStep.test_no_suggestion
- **AC-7** With open questions and `y` piped in, it refuses, and nothing changed. Without questions it approves with no terminal and does not ask.
  Check: tests/test_finish.py::OneStep.test_no_terminal
- **AC-8** After a merge conflict, a failed `make verify` and a rejected push, each with a spec from a `docs/` branch, nothing changed, and the last line says why. For the conflict it names the file.
  Check: tests/test_finish.py::OneStep.test_failure_changes_nothing
- **AC-9** An uncommitted or untracked file in the folder on `main` that the merge would change is refused before the question, and nothing changed.
  Check: tests/test_finish.py::OneStep.test_file_in_the_way
- **AC-10** With one dependency approved and one implemented, `approve` works, and its last line names only the approved one. With all implemented, it does not speak of waiting.
  Check: tests/test_finish.py::OneStep.test_waits
- **AC-11** `approve` refuses when dependencies are a draft, dropped or superseded, names each of them with its status and not the approved one, and nothing changed.
  Check: tests/test_finish.py::Decide.test_waiting_for
- **AC-12** `make spec` passes for an approved spec that depends on an approved or implemented one. It fails, with the message in section 3, when that one is a draft, dropped or superseded.
  Check: tests/test_speccheck.py::Checker.test_approved_may_wait
- **AC-13** `make spec` fails for an implemented spec that depends on a draft, approved or dropped one, and passes for an implemented or superseded one.
  Check: tests/test_speccheck.py::Checker.test_implemented_after_its_dependencies
- **AC-14** `make finish` refuses a merged spec with a dependency that is only approved, and its status stays `approved`.
  Check: tests/test_finish.py::OneStep.test_finish_waits
- **AC-15** Step 1 of the build skill, steps 4 and 6 of the new-spec skill and step 2 of the loop are as quoted in section 3, spec 015 quotes the same step 2, and `specs/README.md` has no list of specs.
  Check: tests/test_reviews.py::Rules.test_who_may_approve

## 6. Context files

- `tools/finish.py`: `_decide` is shared with `drop`, which must not change. `_check_folders` checks one file and wants both mains level. `_move_main` gets the old commit of the local `main`, which is no longer always the commit the work started from.
- `tools/speccheck.py`: `_open_questions` decides what counts as `None`. The loop over `depends_on` in `check` has the rule for dependencies.
- `tests/test_finish.py`: `Decide` has the helpers. Its `test_not_level` expects `approve` to refuse when the local `main` is behind. That part changes, and `drop` keeps it.
- `tests/test_speccheck.py`: `test_dropped_and_others` expects the old message for an approved spec.
- `tests/test_reviews.py`: `test_who_may_approve` compares step 2 with spec 015.

Expect about 130 lines of code, nearly all in `tools/finish.py`. Spec 016 also changes `tools/speccheck.py`. Neither needs the other, and the second one to be built merges `main` first.

The owner's watcher, which is not in this repository, already builds a spec only when everything in its `depends_on` is implemented. Checked on 2026-12-25.

Tried on 2026-12-25: merging `docs/spec-019` into `main` conflicts in the list of specs in `specs/README.md`, because both added a row in the same place.

## 7. Open questions

1. **May the list of specs in `specs/README.md` go?** Every draft adds a row at the end of it, so after one draft is approved, the next branch conflicts, and `make approve` stops. The list has only names, which the folder shows too. Branches that already added a row still conflict once. Suggestion: yes, remove it.
2. **Does "a clean main" mean that your folder must be clean too?** Spec 015 promises that `make approve` works from any branch with unfinished work. Suggestion: no, keep that promise. The work starts from a fresh copy of GitHub's `main`, and only files that the merge would change must be clean.
3. **Should it also stop without a terminal when there are no questions?** Then no script or agent could approve anything by accident, but you could not run it from a script either. Suggestion: no. There is nothing to answer, and rule 11 already forbids agents to run it.
