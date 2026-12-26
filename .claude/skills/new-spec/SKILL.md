---
name: new-spec
description: Draft a new spec in specs/ for a change to Magic Table. Use when the owner wants a feature, a change in behaviour, or a backlog item turned into a spec.
---

Draft a spec. Do not write any product code.

1. Read `INTENT.md`, `specs/README.md`, `specs/TEMPLATE.md` and the parts of the code the idea touches. If the idea goes against `INTENT.md`, say so before writing.
2. Ask the owner only what you cannot find out and what would change the design. Three questions at most.
3. Claim a number before you write anything, so that no other session takes it. Run `git fetch --prune origin`. Take the next number that no spec on `origin/main` and no `docs/` or `spec/` branch on GitHub uses, by the branch's name or by the files in `specs/` on it. Push an empty branch for it right away: `git push --porcelain --force-with-lease=refs/heads/docs/spec-NNN: origin origin/main:refs/heads/docs/spec-NNN`. The number is yours only if the output says `[new branch]`. `[up to date]` or a rejection because the branch exists means that another session has it, even if git exits with 0: take the next number and try again. If the push fails for another reason, stop and tell the owner. For two specs, claim a number for each this way, and write both on the first branch. Then work on the branch `docs/spec-NNN` that you claimed. Never draft on `spec/ID`: that name is only for building, and the watcher skips a spec that already has such a branch. Write `specs/NNN-name.md` there with `status: draft`. Interfaces are exact. Each acceptance criterion can be tested alone and has a `Check:` line. Say what happens when things go wrong.
4. Put anything undecided under Open questions, as a numbered list. Give every question a suggestion in the same item: `1. **Question?** Why it matters. Suggestion: what to do.` Write the rest of the spec as if every suggestion were accepted, so that approving only has to replace the questions with `None`. Do not hide a guess in the text: if it was a choice, it is a question. If you cannot suggest an answer, ask the owner before you write.
5. If it is over about 300 lines of code or five code files (docs and tests do not count), split it.
6. Run `make verify`, commit, and show the owner the open questions with their suggestions. If the owner decides one differently, change the whole text to fit and remove the question. Only the owner approves.
